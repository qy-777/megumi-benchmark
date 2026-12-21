"""CUDA execution stages for SDK WorldKit sessions."""
from dataclasses import replace

import numpy as np
from megumi import kernel as k
from megumi.worldkit import Forest

_OP = ("", "leave", "dismiss", "apply", "accept", "reject", "appoint", "revoke")

# One independent ledger per lane. Within each lane preserve both SDK tie breaks
# (seat order for removals, applicant order for moves).
_STEP = r"""
extern "C" __global__ void step(int count, int n, int span, int *data) {
    int b=blockIdx.x*blockDim.x+threadIdx.x;
    if (b>=count) return;
    int *p=data+b*n*6, *pending=p+n, *staff=pending+n,
        *op=staff+n, *peer=op+n, *old=peer+n;
    for(int i=0;i<n;i++){
        int j=peer[i];
        if(op[i]==1) {p[i]=-1; staff[i]=0;}
        if(op[i]==2 && p[j]==i) {p[j]=-1; staff[j]=0;}
    }
    for(int j=0;j<n;j++){
        int i=pending[j];
        pending[j]=op[j]==3?peer[j]:-1;
        if(i<0 || op[i]!=4 || peer[i]!=j || op[j]==1 || op[j]==3 || p[j]==i) continue;
        int load=0;
        for(int x=0;x<n;x++) load+=p[x]==i;
        if(load>=span) continue;
        int a=i;
        while(a>=0 && a!=j) a=p[a];
        if(a==j) continue;
        p[j]=i;
        staff[j]=0;
    }
    for(int i=0;i<n;i++){
        int j=peer[i];
        if((op[i]==6 || op[i]==7) && old[j]==i && p[j]==i) staff[j]=op[i]==6;
    }
}
"""


def transition(rows):
    """Advance (Forest, commands) rows of equal shape and span."""
    import cupy as cp
    n, span = len(rows[0][0].parent), rows[0][0].span
    if len(rows)*n*6 >= 2**31:
        raise ValueError("batch too large")
    data = np.zeros((len(rows), 6, n), np.int32)
    for (state, plans), a in zip(rows, data):
        if len(state.parent) != n or state.span != span:
            raise ValueError("mixed shapes")
        a[0] = a[5] = state.parent
        a[1] = state.pending
        a[2, list(state.officers)] = 1
        for i, (op, j) in plans.items():
            if (type(i) is not int or not 0 <= i < n or type(j) is not int
                    or not op or (j != -1 if op == "leave" else not 0 <= j < n or j == i)):
                raise ValueError("invalid command")
            a[3, i], a[4, i] = _OP.index(op), j
    gpu = cp.asarray(data)
    cp.RawKernel(_STEP, "step")(((len(rows)+127)//128,), (128,),
                               (np.int32(len(rows)), np.int32(n), np.int32(min(n, span)), gpu))
    return [Forest(tuple(p), span, tuple(wait), frozenset(i for i, x in enumerate(staff) if x))
            for p, wait, staff, *_ in gpu.get().tolist()]


def _commands(forest, names, menu, record, bindings):
    plans = {}
    for i, events in record.events.items():
        for ev in events:
            key = ev.action_id
            if key in bindings:
                if i in plans:
                    raise ValueError("multiple commands for one seat")
                op = bindings[key]
                plans[i] = op, -1 if op == "leave" else names.index(menu[names[i]][key]["peer"])
    return forest, plans


async def settle(*args):
    return transition([_commands(*args)])[0]


def transform(world):
    """Install per-event discovery on an unmodified WorldKit world."""
    import cupy as cp
    b = world.bindings
    d = b.discovery
    if type(d) is not k.default.MarginalDiscovery or d.copula != "independent":
        raise ValueError("requires independent marginal discovery")
    tables = {}
    for i in b.actors:
        pairs = [p for p in d.p if p[0] == i]
        tables[i] = pairs, cp.clip(cp.asarray([d.p[p] for p in pairs], dtype=float), 0., 1.)

    def discover(history, actions, shock, i, rng):
        pairs, rate = tables[i]
        draws = cp.asarray([rng.uniform(len(history), 4, i, j) for _, j in pairs])
        return k.DiscoveryVector(p=dict(zip(pairs, (draws < rate).get().astype(float).tolist())))

    if type(b.visibility) is not k.default.ScopeVisibility:
        raise ValueError("requires native scope visibility")
    return replace(world, bindings=replace(b, discovery=discover, visibility=route))


def route(events, ctx):
    """Resolve the actual event x actor matrix after all scheduled effects."""
    import cupy as cp
    b = ctx.bindings
    model = k.action_model(b) or k.ActionModel()
    actors = b.actors
    positions = {j: h for h, j in enumerate(actors)}
    targets = np.zeros((len(events), len(actors)), np.int32)
    members = np.ones_like(targets, dtype=bool)
    for row, ev in enumerate(events):
        for j in ev.targets:
            if j in positions:
                targets[row, positions[j]] += 1
        if ev.scope == "group":
            groups = str(ev.payload_dict.get("group", "")).split(",")
            members[row] = [any(j in model.group_members(g.strip()) for g in groups) for j in actors]
        elif ev.scope not in ("private", "broadcast", "ambient"):
            raise ValueError("unknown scope")
    others = cp.asarray([ev.actor for ev in events])[:, None] != cp.asarray(actors)
    explicit = cp.asarray(targets) * others
    private = cp.asarray([ev.scope == "private" for ev in events], dtype=bool)[:, None]
    selected = cp.where(private | explicit.any(axis=1, keepdims=True), explicit, others)
    counts = cp.where(cp.asarray(members), selected, 0).get()
    receivers = {}
    for ev, row in zip(events, counts):
        for j, count in zip(actors, row):
            if count:
                key = ev.actor, j
                receivers[key] = receivers.get(key, ()) + (ev.event_idx,)*(1 if ev.scope == "group" else int(count))
    receipts = frozenset((i, j, e) for (i, j), ids in receivers.items() for e in ids
                         if model.receipt_visible)
    return replace(k.default.ScopeVisibility()((), ctx), receivers=receivers, receipts=receipts)



async def run_seeds(document, seeds, *, widths=None):
    """Coalesce ready organization transitions without blocking failed peers."""
    import asyncio
    from megumi.worldkit import run_network

    if document["world"].get("slots", 1) != 1:
        raise ValueError("network controller requires one slot")
    loop = asyncio.get_running_loop()
    pending = []

    def flush():
        batch = pending.copy()
        pending.clear()
        if widths is not None:
            widths.append(len(batch))
        try:
            states = transition([row for row, _ in batch])
        except Exception as exc:
            for _, f in batch:
                if not f.done():
                    f.set_exception(exc)
            return
        for state, (_, f) in zip(states, batch):
            if not f.done():
                f.set_result(state)

    async def collect(*args):
        row = _commands(*args)
        future = loop.create_future()
        if not pending:
            loop.call_soon(flush)
        pending.append((row, future))
        return await future

    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(run_network(dict(document, seed=s), transform=transform,
                                               settle=collect)) for s in seeds]
    return [t.result() for t in tasks]
