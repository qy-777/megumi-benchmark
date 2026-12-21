"""Batched SDK static-network worlds with a deterministic single-event policy."""
from dataclasses import dataclass, replace

import numpy as np
from megumi import kernel as k

# Adapted actor_cupy/actors.cu (4711833): flat lanes and separate launches
# for actor and receiver phases. Each edge owns a unique output lane.
_CHANNEL = r"""
extern "C" __global__ void deliver(int m,int n,int symbols,const int *src,
    const bool *active,const double *draw,const double *rate,const int *signal,
    const double *cdf,int *trace){
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=m)return;
    int e=i%n,b=i/n;
    int row=e*2+active[b*src[n]+src[e]];
    double const *u=draw+(b*n*2+row)*4;
    int v=u[0]<rate[e]?signal[row]:-1;
    trace[4*i]=v;
    for(int l=0;l<3;l++){
        if(v>=0){
            const double *p=cdf+((row*3+l)*symbols+v)*symbols;
            v=0;
            while(v+1<symbols && u[l+1]>=p[v])++v;
        }
        trace[4*i+l+1]=v;
    }
}
"""


@dataclass
class Result:
    pairs: tuple
    actions: np.ndarray
    ids: np.ndarray
    costs: np.ndarray
    budgets: np.ndarray
    traces: np.ndarray
    symbols: tuple

    def frames(self, index):
        for t, rows in enumerate(self.traces[:, index]):
            events = []
            for (i, j), row in zip(self.pairs, rows):
                path = [] if row[0] < 0 else [self.symbols[v] for v in row]
                events.append([i, j, int(self.ids[t, index, i]), path])
            yield t, dict(actions=self.actions[t, index].tolist(),
                          costs=self.costs[t, index].tolist(),
                          budgets=self.budgets[t, index].tolist(), events=events), any(
                              p and p[-1] != k.ABSENT for *_, p in events)


def _compile(world, choices):
    b, rules = world.bindings, world.rules
    model = k.action_model(b)
    if (not model or not model.simultaneous or model.bundle_policy is not None
            or any(a.require_action or a.policy or a.persona or a.hidden_objectives or a.anticipate or a.worry
                   or a.recheck or a.react_contact or a.contact_only for a in rules.actors.values())):
        raise ValueError("unsupported policy or action model")
    if rules.runtime is None or rules.runtime.joint is not None:
        raise ValueError("requires native runtime without joint decoding")
    opts = rules.runtime.model_dump(exclude_defaults=True)
    systems = opts.pop("systems", {}) or {}
    mode = systems.pop("discovery", "independent")
    systems.pop("shared_expression", None)
    if (world.interventions or world.capabilities()["overrides"] or opts or systems
            or mode not in ("common", "independent") or not b.pairs
            or any(a.distortion or a.verify_scale != 1 or a.reactions or a.variable_noise
                   for a in rules.actors.values()) or any(a.verify or a.max_per_step is not None for a in rules.actions)):
        raise ValueError("requires static network, native channel and independent/common discovery")
    idle_ids = [a.id for a in rules.actions if a.idle]
    if len(idle_ids) != 1:
        raise ValueError("expected one idle action")
    idle = idle_ids[0]
    actions, ids, costs = [], [], []
    choices = dict(choices or {})
    for i, name in enumerate(rules.actors):
        menu = b.meta["menu_ids"][i]
        action = choices.pop(name, next((x for x in menu if x != idle), idle))
        if idle not in menu or action not in menu:
            raise ValueError("expected legal action and idle per actor")
        actions.append((idle, action))
        events = [k.normalize_events((a,), i, t=0, b=b, H_t=(), model=k.action_model(b),
                                     default_targets=tuple(j for x, j in b.pairs if x == i))[0]
                  for a in actions[-1]]
        ids.append([ev.event_idx for ev in events])
        if any(events[0].cost.values):
            raise ValueError("idle must be free")
        costs.append(events[1].cost.values)
    initial = k.initial_budgets(b)
    budgets = [initial[i].values for i in b.actors]
    if choices or any(abs(x) > 2**52 or int(x) != x for row in budgets+costs for x in row):
        raise ValueError("unknown actor or non-integral resource")
    return mode, np.array(actions), np.array(ids), np.array(costs), np.array(budgets)


def _permission(feedback, episode, turn, name, inbox):
    allowed = feedback(episode, turn, name, inbox)
    if type(allowed) is not bool:
        raise TypeError("feedback must return bool")
    return allowed


def run_batch(world, seed, size, *, start=0, gates=None, choices=None, require_signal=(), feedback=None):
    """gates[turn, episode, actor] grants policy permission. A required signal
    is any non-absent observation received by this actor on the previous turn.
    Optional feedback(episode, turn, name, inbox) grants additional permission.
    inbox contains only this actor's prior-turn (sender name, observed symbol) pairs.
    """
    mode, actions, ids, costs, budgets = _compile(world, choices)
    b = world.bindings
    n, edges = len(b.actors), len(b.pairs)
    shape = (b.rounds, size, n)
    gates = np.ones(shape, bool) if gates is None else np.asarray(gates)
    if gates.shape != shape or gates.dtype != bool or size < 1 or size*edges >= 2**29:
        raise ValueError("invalid batch or gate shape/type")
    rng = k.CoordinateRNG(seed, start, b.meta["stable_ids"])
    symbols = (*range(world.rules.signal_count), k.CONTACT, k.ABSENT)
    s = len(symbols)
    if edges*6*s*s >= 2**27:
        raise ValueError("channel table too large")
    cdf = np.zeros((edges, 2, 3, s, s))
    signal = np.empty((edges, 2), np.int32)
    rates = b.discovery.p if mode == "independent" else b.discovery.rates
    rate = np.array([rates[p] for p in b.pairs], np.float64)
    for e, (i, j) in enumerate(b.pairs):
        for a, action in enumerate(actions[i]):
            mapping = {i: str(action)}
            signal[e, a] = symbols.index(b.value((), mapping, i, j, 0))
            for l, layer in enumerate(("out", "base", "in")):
                for u, symbol in enumerate(symbols):
                    dist = b.channel(symbol, (), mapping, None, i, j, layer, rng)
                    row = np.cumsum([dist.get(x, 0.) for x in symbols])
                    cdf[e, a, l, u] = row / row[-1]
    require_signal = tuple(require_signal)
    required = np.zeros(n, bool)
    for name in require_signal:
        required[tuple(world.rules.actors).index(name)] = True

    import cupy as cp
    deliver = cp.RawKernel(_CHANNEL, "deliver")
    src = cp.asarray([i for i, _ in b.pairs]+[n], dtype=cp.int32)
    rate, signal, cdf, gates, required = map(cp.asarray, (rate, signal, cdf, gates, required))
    cost, balance = cp.asarray(costs, dtype=float), cp.asarray(budgets, dtype=float)
    active = cp.empty(shape, bool)
    ledger = cp.empty((*shape, costs.shape[1]), float)
    paths = cp.empty((b.rounds, size, edges, 4), cp.int32)
    received = cp.zeros((size, n), bool)
    draws = np.empty((size, edges, 2, 4))
    names = tuple(world.rules.actors)
    if feedback is not None:
        incoming = [[(e, names[i]) for e, (i, j) in enumerate(b.pairs) if j == actor]
                    for actor in b.actors]
        allowed = np.empty((size, n), bool)
    for t in range(b.rounds):
        cache = {}
        for e, (i, j) in enumerate(b.pairs):
            for a, event in enumerate(ids[i]):
                for layer in range(4):
                    shared = (layer == 0 and mode == "common") or (
                        layer == 1 and i in b.meta.get("shared_expression", ()))
                    key = (t, layer+4, i, -1 if shared else j, int(event))
                    if key not in cache:
                        cache[key] = rng.uniform_batch(size, *key)
                    draws[:, e, a, layer] = cache[key]
        permit = gates[t]
        if feedback is not None:
            # Only copy the final observation. Coalesce failed discovery and
            # silence on device so the scheduler cannot distinguish them.
            if t:
                previous = paths[t-1, :, :, -1]
                observed = cp.where(previous < 0, s-1, previous).get()
            for offset in range(size):
                for actor, name in enumerate(names):
                    inbox = tuple((sender, symbols[observed[offset, e]])
                                  for e, sender in incoming[actor]
                                  if t and observed[offset, e] != s-1)
                    allowed[offset, actor] = _permission(feedback, start+offset, t, name, inbox)
            permit = permit & cp.asarray(allowed)
        active[t] = permit & (~required | received) & (balance >= cost).all(axis=-1)
        balance = balance - active[t, :, :, None]*cost
        ledger[t] = balance
        m = size*edges
        deliver(((m+255)//256,), (256,), (np.int32(m), np.int32(edges), np.int32(s),
                src, active[t], cp.asarray(draws), rate, signal, cdf, paths[t]))
        if require_signal:
            received.fill(False)
            for e, (_, j) in enumerate(b.pairs):
                v = paths[t, :, e, -1]
                received[:, j] |= (v >= 0) & (v != s-1)
    on = active.get()
    pick = np.arange(n), on.astype(int)
    return Result(b.pairs, actions[pick], ids[pick], on[..., None]*costs,
                  ledger.get(), paths.get(), symbols)

def _policy(world, *, gates=None, choices=None, require_signal=(), feedback=None):
    """Execute the same policy independently via SDK legal menus and private info."""
    _, actions, _, _, _ = _compile(world, choices)
    names = tuple(world.rules.actors)
    require_signal = tuple(require_signal)
    if set(require_signal).difference(names):
        raise ValueError("unknown signal gate")
    if gates is not None:
        gates = np.asarray(gates)
        if gates.shape != (world.bindings.rounds, len(names)) or gates.dtype != bool:
            raise ValueError("invalid gates")

    def policy(info, mask, ctx):
        i = info.actor
        ok = gates is None or gates[info.t, i]
        if feedback is not None:
            inbox = tuple((names[src], y) for t, src, y in info.observations
                          if t == info.t-1 and y != k.ABSENT)
            ok = _permission(feedback, ctx.rng.episode_id, info.t, names[i], inbox) and ok
        if names[i] in require_signal:
            ok = ok and any(t == info.t-1 and y != k.ABSENT for t, _, y in info.observations)
        action = (str(actions[i, 1]),)
        return {action if ok and action in ctx.legal_bundles else (str(actions[i, 0]),): 1.}

    b = world.bindings
    model = replace(k.action_model(b), bundle_policy=policy)
    b = replace(b, meta={**b.meta, "action_model": model})
    return b


def core_frames(world, seed, episode, **kwargs):
    return _frames(_policy(world, **kwargs), seed, episode)


def core_batch(world, seed, size, *, start=0, **kwargs):
    kwargs["require_signal"] = tuple(kwargs.get("require_signal", ()))
    gates = kwargs.pop("gates", None)
    if gates is not None:
        gates = np.asarray(gates)
        if gates.shape != (world.bindings.rounds, size, len(world.rules.actors)):
            raise ValueError("invalid gates")
        return [list(core_frames(world, seed, start+i, gates=gates[:, i], **kwargs))
                for i in range(size)]
    b = _policy(world, **kwargs)
    return [list(_frames(b, seed, start+i)) for i in range(size)]


def _frames(b, seed, episode):
    for r in k.run(b, seed=seed, episode_id=episode):
        events = [[i, j, e, list(r.channel_trace.get((i, j, e), ()))]
                  for i, j, e in r.event_observations]
        yield r.t, dict(actions=[r.actions[i] for i in b.actors],
                         costs=[list(r.costs[i].values) for i in b.actors],
                         budgets=[list(r.budgets[i].values) for i in b.actors],
                         events=events), any(y != k.ABSENT for y in r.event_observations.values())
