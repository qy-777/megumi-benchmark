import secrets

import pytest
from megumi import World
from megumi_benchmark import make
from megumi_benchmark.trace import Claim, Trace, audit, expression_frames, forest_frames, record

KEY = secrets.token_bytes(32)
ORG = Claim(theory="delegation", mechanism="consent", declaration="Forest span=1",
            decision="assumption", rationale="scripted application, acceptance, departure",
            trigger="new downward permission", limitation="no endogenous coalition", turns=3)
RUN = dict(key=KEY, scenario={"parents": [-1, -1], "script": "join-leave-v1"})
FRAMES = [(i, {"private": "secret", "permit": i == 1}, i == 1) for i in range(3)]


def test_fail_closed():
    base = record(ORG, "scalar", FRAMES, **RUN)
    assert "secret" not in base.model_dump_json()
    assert not audit(ORG, base, **RUN)["passed"]
    for status, frames in [("unsupported", []), ("fixture", FRAMES)]:
        other = record(ORG, "other", frames, status=status, **RUN)
        assert not audit(ORG, base, other, **RUN)["passed"]
    changed = record(ORG, "other", [FRAMES[0], (1, {"permit": False}, False), FRAMES[2]], **RUN)
    report = audit(ORG, base, changed, **RUN)
    assert not report["passed"] and report["backends"]["other"]["first_difference"] == 1
    for frames in ([], FRAMES[:-1], reversed(FRAMES)):
        with pytest.raises(ValueError):
            record(ORG, "other", frames, **RUN)
    with pytest.raises(ValueError):
        audit(ORG, base.model_copy(update={"steps": base.steps[::-1][1:]}), **RUN)
    with pytest.raises(ValueError):
        audit(ORG, base, key=KEY, scenario={"parents": [-1, 0]})


def test_organization():
    import megumi.worldkit as kit
    moves = [{1: ("apply", 0)}, {0: ("accept", 1)}, {1: ("leave", -1)}]
    frames = list(forest_frames(kit.Forest((-1, -1), 1), moves, 0, 1))
    assert [x["permission"] for _, x, _ in frames] == [False, True, False]
    row = record(ORG, "forest", frames, **RUN)
    reference = record(ORG, "two-seat", two_seat_reference(moves), **RUN)
    report = audit(ORG, reference, row, **RUN)
    assert report["passed"] and report["backends"]["forest"]["hits"] == 1


def two_seat_reference(script):
    """Single applicant, one command per turn, no competing supervisors."""
    pending = joined = False
    for t, moves in enumerate(script):
        (actor, (op, target)), = moves.items()
        before = joined
        accepted = pending and (actor, op, target) == (0, "accept", 1)
        pending = (actor, op, target) == (1, "apply", 0)
        leaves = joined and (actor, op, target) == (1, "leave", -1)
        joined = accepted or (joined and not leaves)
        events = [(op, actor, target)] if pending or accepted or leaves else []
        yield t, dict(moves=sorted(moves.items()), events=events, permission=joined,
                      parents=[-1, 0 if joined else -1]), joined and not before


def test_upward_officer_dispatch_is_not_downward():
    from megumi.worldkit import Forest
    frames = list(forest_frames(Forest((1, -1), 1), [{1: ("appoint", 0)}], 0, 1))
    assert not frames[0][1]["permission"] and not frames[0][2]


@pytest.mark.parametrize("shared", [True, False])
def test_expression(tmp_path, shared):
    path = tmp_path / "expression.yaml"
    path.write_text("""rounds: 2
actors:
  a: {budget: {slot: 2}, actions: [send, idle]}
  b: {budget: 0, actions: [idle]}
  c: {budget: 0, actions: [idle]}
actions:
  - {id: send, signal: 1, cost: {slot: 1}}
  - {id: idle, idle: true, cost: {slot: 0}}
edges:
  - {source: a, target: b, detection: 1}
  - {source: a, target: c, detection: 1}
noise: [0.7, 0.8, 0.9]
""" + ("runtime: {systems: {shared_expression: [a]}}" if shared else ""))
    w = World.load(path)
    claim = Claim(theory="correlated exposure", mechanism="common out coordinate",
                  declaration=f"shared_expression={shared}", decision="assumption",
                  rationale="fixed send twice", trigger="same shared send reaches both paths",
                  limitation="base and in remain separate", turns=2)
    run = dict(key=KEY, scenario=[w.config_hash, 42, ["send", "send"]])
    env = make(path, "a")
    try:
        env.reset(42)
        env.step("send")
        env.step("send")
        history = env.game.line.history
        from megumi.replay.bundle import import_bundle, replay_bundle
        replay = replay_bundle(import_bundle(env.replay()), w.bindings,
                               config_hash=w.config_hash, interventions=w.interventions)
        traces = [
            record(claim, name, expression_frames(w, h, 0, 1, 2), **run)
            for name, h in [("session", history), ("replay", replay)]
        ]
        report = audit(claim, *(Trace.model_validate_json(t.model_dump_json()) for t in traces), **run)
        assert report["passed"] is shared
        assert report["backends"]["session"]["hits"] == 2 * shared
        assert report["backends"]["replay"]["first_difference"] is None
    finally:
        env.close()

def test_forest_gates_on_shared_gpu_world():
    np = pytest.importorskip("numpy")
    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("CUDA required")
    from megumi.worldkit import Forest
    from megumi_benchmark.gpu import core_frames, run_batch
    from megumi_benchmark.identity import engine_identity

    w = World.load("examples/gpu.yaml")
    moves = [{1: ("apply", 0)}, {0: ("accept", 1)}, {}, {}, {1: ("leave", -1)}, {}]
    grants = [state["permission"] for _, state, _ in
              forest_frames(Forest((-1, -1, -1), 1), moves, 0, 1)]
    gates = np.ones((6, 4, 3), bool)
    gates[:, :, 0] = np.asarray([False] + grants[:-1])[:, None]
    assert gates[:, 0, 0].tolist() == [False, False, True, True, True, False]
    result = run_batch(w, 5, 4, gates=gates)
    claim = Claim(theory="dispatch", mechanism="previous downward permission",
                  declaration="shared_expression=[a]", decision="assumption",
                  rationale="scripted sender gate", trigger="any delivery",
                  limitation="fixed schedule, no feedback", turns=6)
    for i in range(4):
        run = dict(key=KEY, scenario=[engine_identity(), w.config_hash, 5, i,
                                     gates[:, i].tolist(), "first non-idle"])
        ref = record(claim, "core", core_frames(w, 5, i, gates=gates[:, i]), **run)
        gpu = record(claim, "cuda", result.frames(i), **run)
        assert audit(claim, ref, gpu, **run)["passed"]

class Dispatch:
    """Host schedules commands after all actors decide. Each episode is isolated."""

    def __init__(self, approve=True):
        from collections import defaultdict
        from megumi.worldkit import Forest
        self.org = defaultdict(lambda: Forest((-1, -1, -1), 1))
        self.moves = defaultdict(dict)
        self.rows = defaultdict(list)
        self.approve = approve

    def __call__(self, episode, turn, actor, inbox):
        org = self.org[episode]
        moves = self.moves[episode]
        allowed = org.permits(0, 1)
        if actor == "b" and turn == 1 and any(peer == "a" for peer, _ in inbox):
            moves[1] = ("apply", 0)
        if (actor == "a" and turn == 2 and self.approve and org.pending[1] == 0
                and any(peer == "b" for peer, _ in inbox)):
            moves[0] = ("accept", 1)
        if actor == "c":
            new, events = org.step(moves)
            self.org[episode] = new
            self.rows[episode].append(dict(turn=turn, permission=allowed,
                                           events=events, parents=new.parent, pending=new.pending))
            moves.clear()
        return actor != "a" or turn < 2 or allowed

    def frames(self, episode, history):
        for (t, state, _), org in zip(history, self.rows[episode], strict=True):
            assert org["turn"] == t
            yield t, dict(state=state, organization=org), (
                org["permission"] and state["actions"][0] == "send")


def test_feedback_dispatch():
    from pathlib import Path
    from megumi_benchmark.gpu import core_batch, run_batch
    from megumi_benchmark.identity import engine_identity

    source = Path("examples/gpu.yaml").read_text()
    w = World.from_yaml(source.replace("source: b, target: c", "source: b, target: a")
                        .replace("detection: 0.9", "detection: 1"))
    assert tuple(w.rules.actors) == ("a", "b", "c")
    reference, candidate = Dispatch(), Dispatch()
    cpu = core_batch(w, 5, 4, feedback=reference)
    refused = core_batch(w, 5, 4, feedback=Dispatch(False))
    assert cpu[0][3][1]["actions"][0] == "send"
    assert refused[0][3][1]["actions"][0] == "idle"
    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("CUDA required")
    gpu = run_batch(w, 5, 4, feedback=candidate)
    claim = Claim(theory="dispatch", mechanism="receipt-conditioned affiliation",
                  declaration="Forest and shared_expression=[a]", decision="assumption",
                  rationale="apply and accept after reciprocal delivery", trigger="authorized send",
                  limitation="host scripts and fixed network", turns=6)
    for i in range(4):
        run = dict(key=KEY, scenario=[engine_identity(), w.config_hash, 5, i, "dispatch-v1"])
        ref = record(claim, "core", reference.frames(i, cpu[i]), **run)
        other = record(claim, "cuda", candidate.frames(i, gpu.frames(i)), **run)
        report = audit(claim, ref, other, **run)
        assert report["backends"]["cuda"]["first_difference"] is None
        assert report["passed"] == bool(report["backends"]["core"]["hits"])
        if i == 0:
            assert report["passed"]
