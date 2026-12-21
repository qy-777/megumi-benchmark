import pytest
import numpy as np
from megumi import World
from megumi_benchmark.gpu import run_batch, core_frames


def test_reject():
    with pytest.raises(ValueError, match="gate"):
        run_batch(World.load("examples/gpu.yaml"), 1, 4, gates=[0])


@pytest.mark.parametrize("mode", ["common", "independent"])
def test_gpu(mode):
    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("CUDA required")
    from pathlib import Path
    w = World.from_yaml(Path("examples/gpu.yaml").read_text().replace("common", mode))
    gates = np.ones((6, 12, 3), bool)
    gates[2, ::2, 0] = False
    r = run_batch(w, 5, 12, gates=gates, require_signal=["b"])
    for i in range(12):
        assert list(r.frames(i)) == list(core_frames(w, 5, i, gates=gates[:, i], require_signal=["b"]))


def test_refuse_policy_and_joint():
    from dataclasses import replace
    w = World.load("examples/gpu.yaml")
    r = w.rules
    actors = dict(r.actors)
    actors["a"] = actors["a"].model_copy(update={"persona": "external"})
    with pytest.raises(ValueError, match="policy"):
        run_batch(replace(w, rules=r.model_copy(update={"actors": actors})), 1, 1)
    runtime = r.runtime.model_copy(update={"joint": object()})
    with pytest.raises(ValueError, match="joint"):
        run_batch(replace(w, rules=r.model_copy(update={"runtime": runtime})), 1, 1)
    with pytest.raises(ValueError, match="action"):
        run_batch(w, 1, 1, choices={"c": "send"})
    with pytest.raises(ValueError):
        run_batch(w, 1, 1, require_signal=["missing"])


def test_batch_partition():
    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("CUDA required")
    w = World.load("examples/gpu.yaml")
    all_rows = run_batch(w, 77, 15)
    part = run_batch(w, 77, 5, start=10)
    for i in range(5):
        assert list(all_rows.frames(i+10)) == list(part.frames(i))


def test_reject_required_and_action_limits():
    from pathlib import Path
    source = Path("examples/gpu.yaml").read_text()
    for text in [source.replace("a: {budget:", "a: {require_action: true, budget:"),
                 source.replace("signal: 1", "signal: 1, max_per_step: 1")]:
        world = World.from_yaml(text)
        with pytest.raises(ValueError):
            run_batch(world, 1, 3)


def test_signal_iterator():
    from megumi_benchmark.gpu import core_batch
    world = World.load("examples/gpu.yaml")
    assert core_batch(world, 1, 3, require_signal=iter(["b"])) == core_batch(
        world, 1, 3, require_signal=["b"])


def test_private_feedback():
    cp = pytest.importorskip("cupy")
    if not cp.is_available():
        pytest.skip("CUDA required")
    from megumi_benchmark.gpu import core_batch
    from megumi.kernel import ABSENT

    world = World.load("examples/gpu.yaml")
    gates = np.ones((6, 7, 3), bool)
    gates[2, :, 0] = False
    args = dict(start=9, gates=gates, require_signal=["b"])

    def make_callback(log):
        def permit(episode, turn, actor, inbox):
            rows = log.setdefault(episode, [])
            assert (turn, actor) == (len(rows)//3, "abc"[len(rows)%3])
            assert all(sender < actor and value != ABSENT for sender, value in inbox)
            if not turn or actor == "a":
                assert not inbox
            rows.append(inbox)
            return actor != "b" or ("a", 1) in inbox
        return permit

    reference, observed = {}, {}
    expected = core_batch(world, 42, 7, feedback=make_callback(reference), **args)
    result = run_batch(world, 42, 7, feedback=make_callback(observed), **args)
    assert set(observed) == set(range(9, 16))
    assert all(len(rows) == 18 for rows in observed.values())
    assert observed == reference
    assert [list(result.frames(i)) for i in range(7)] == expected
    with pytest.raises(TypeError, match="feedback"):
        run_batch(world, 1, 1, feedback=lambda *args: 1)
