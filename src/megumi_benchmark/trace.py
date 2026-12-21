"""Mechanism checks for a fixed scenario. Keep keys and audit results local."""
import hmac
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


class Claim(Contract):
    theory: Label
    mechanism: Label
    declaration: Label
    decision: Literal["assumption", "solver"]
    rationale: Label
    trigger: Label
    limitation: Label
    turns: int = Field(gt=0)


class Trace(Contract):
    backend: Label
    status: Literal["executed", "fixture", "unsupported"]
    scenario: str
    steps: tuple[tuple[str, str], ...]
    seal: str


def _tag(key, *items):
    if type(key) is not bytes or len(key) < 32:
        raise ValueError("use a random 32-byte audit key")
    try:
        data = json.dumps(items, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise ValueError("expected JSON evidence") from None
    return hmac.digest(key, data.encode(), "sha256").hex()


def record(claim: Claim, backend, frames, *, key, scenario, status="executed"):
    """Frames are contiguous (zero-based turn, JSON evidence, trigger observed)."""
    if not scenario:
        raise ValueError("missing scenario")
    run = _tag(key, "trace-v1", claim.model_dump(), scenario)
    steps = []
    for i, (turn, evidence, hit) in enumerate(frames):
        if type(turn) is not int or turn != i or type(hit) is not bool:
            raise ValueError(f"invalid frame at {i}")
        if not isinstance(evidence, dict) or not evidence:
            raise ValueError(f"missing evidence at {i}")
        steps.append((_tag(key, run, i, evidence), _tag(key, run, i, hit)))
    if len(steps) != (0 if status == "unsupported" else claim.turns):
        raise ValueError("incomplete or excess frames")
    backend = backend.strip()
    return Trace(backend=backend, status=status, scenario=run, steps=tuple(steps),
                 seal=_tag(key, run, backend, status, steps))


def audit(claim: Claim, reference: Trace, *others: Trace, key, scenario):
    """Compare to an executed baseline. Only local auditors see trigger counts."""
    if reference.status != "executed":
        raise ValueError("need executed reference")
    run = _tag(key, "trace-v1", claim.model_dump(), scenario)
    rows = {}
    for t in (reference, *others):
        if t.backend in rows:
            raise ValueError("duplicate backend")
        expected = _tag(key, run, t.backend, t.status, t.steps)
        if t.scenario != run or not hmac.compare_digest(t.seal, expected):
            raise ValueError("scenario mismatch or invalid seal")
        if t.status == "unsupported":
            rows[t.backend] = {"status": t.status}
            continue
        if len(t.steps) != claim.turns:
            raise ValueError("missing steps")
        hits = sum(tag == _tag(key, run, i, True) for i, (_, tag) in enumerate(t.steps))
        diff = next((i for i, step in enumerate(t.steps) if step != reference.steps[i]), None)
        rows[t.backend] = dict(status=t.status, hits=hits, first_difference=diff)
    passed = len(rows) >= 2 and all(
        r["status"] == "executed" and r["hits"] and r["first_difference"] is None
        for r in rows.values()
    )
    return dict(claim=claim.model_dump(), backends=rows, passed=passed)

def expression_frames(world, history, sender, left, right):
    """Authorized history only. Test exposure to a shared out draw by SDK contract."""
    shared = sender in world.bindings.meta.get("shared_expression", ())
    if left == right or sender in (left, right) or world.bindings.meta.get("joint"):
        raise ValueError("requires two distinct recipients and standard channels")
    for step in history:
        paths = sorted(step.channel_trace.items())
        events = {e for (s, j, e), path in paths
                  if s == sender and j == left and type(path[0]) is int}
        common = [e for e in events if (sender, right, e) in step.channel_trace]
        evidence = dict(actions=sorted(step.actions.items()), paths=paths, shared=shared)
        yield step.t, evidence, shared and bool(common)


def forest_frames(forest, actions, supervisor, member):
    """Check a newly granted downward permission, without exporting views."""
    for i, moves in enumerate(actions):
        before = forest.permits(supervisor, member) and forest.parent[member] == supervisor
        forest, events = forest.step(moves)
        after = forest.permits(supervisor, member) and forest.parent[member] == supervisor
        yield i, dict(moves=sorted(moves.items()), events=events, permission=after,
                      parents=forest.parent), after and not before

