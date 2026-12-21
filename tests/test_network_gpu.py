import pytest
from megumi.worldkit import Forest
from megumi_benchmark.network_gpu import transition


def test_cuda_forest():
    import random
    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("requires CUDA")
    rng = random.Random(74)
    states = [Forest((-1, 0, 0, 1, -1, -1), 2, (2, 4, 1, -1, 1, 2),
                     frozenset([1])) for _ in range(256)]
    for t in range(30):
        rows = []
        for f in states:
            plans = {}
            for i in range(6):
                j = (i+rng.randint(1, 5)) % 6
                op = rng.choice(["leave", "apply", "accept", "reject", "dismiss", "appoint", "revoke"])
                plans[i] = op, -1 if op == "leave" else j
            rows.append((f, plans))
        states = transition(rows)
        assert states == [f.step(p)[0] for f, p in rows]
    with pytest.raises(ValueError):
        transition([(states[0], {0: ("dismiss", 10)})])


def test_bundles():
    from dataclasses import replace
    from pathlib import Path
    from megumi import World, kernel as k
    from megumi_benchmark.network_gpu import transform

    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("requires CUDA")
    source = Path("examples/gpu.yaml").read_text().split("runtime:")[0]
    w = World.from_yaml(source.replace("send, idle", "send, copy, idle").replace(
        "  - {id: idle", "  - {id: copy, signal: 0, cost: {slot: 1}}\n  - {id: idle"))

    def policy(info, mask, ctx):
        return {next((x for x in ctx.legal_bundles if len(x) == 2), ("idle",)): 1.}

    b = w.bindings
    model = replace(k.action_model(b), bundle_policy=policy, receipt_visible=True)
    w = replace(w, bindings=b.replace_meta(action_model=model))
    h = k.run(w.bindings, seed=3)
    assert any(len(row) > 1 for r in h for row in r.events.values())
    assert k.run(transform(w).bindings, seed=3) == h


@pytest.mark.parametrize("reject", [False, True])
def test_shared(reject):
    import asyncio
    import json
    from pathlib import Path
    from megumi.worldkit import run_network
    from megumi_benchmark.network_gpu import transform, settle, run_seeds

    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("requires CUDA")
    doc = json.loads(Path("examples/network.json").read_bytes())

    async def choose(view, legal):
        return "no8_r1_r0" if reject and "no8_r1_r0" in legal else None

    opts = dict(role="r1", choose=choose)
    result = asyncio.run(run_network(doc, **opts))
    assert result == asyncio.run(run_network(doc, transform=transform, settle=settle, **opts))
    if not reject:
        widths = []
        assert asyncio.run(run_seeds(doc, [42, 43], widths=widths)) == [
            result, asyncio.run(run_network(dict(doc, seed=43)))]
        assert widths == [2]*doc["world"]["rounds"]


def test_network_slots():
    import asyncio
    import json
    from pathlib import Path
    from megumi.worldkit import run_network
    from megumi_benchmark.network_gpu import transform, settle, run_seeds

    doc = json.loads(Path("examples/network.json").read_bytes())
    doc["world"]["slots"] = 2
    with pytest.raises(ValueError, match="slot"):
        asyncio.run(run_seeds(doc, [42]))
    with pytest.raises(ValueError, match="slot"):
        asyncio.run(run_network(doc, transform=transform, settle=settle))
