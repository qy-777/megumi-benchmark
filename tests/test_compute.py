import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from megumi_benchmark.compute import Worker, cpu, reference, run, r10


def scalar(i):
    return str(i * i).encode()


def test_resume(tmp_path):
    batch = Worker("vector", "square", 3, lambda ids: [scalar(i) for i in ids])
    hashes = reference("square", 7, scalar, [batch])
    expected = tuple(map(scalar, range(7)))
    assert run(tmp_path, "square", hashes, [batch]) == expected
    (tmp_path / "2.bin").write_bytes(b"bad")
    (tmp_path / "4.bin").unlink()
    seen = []

    def repair(i):
        seen.append(i)
        return scalar(i)

    assert run(tmp_path, "square", hashes, [cpu("square", repair)]) == expected
    assert seen == [2, 4]
    with pytest.raises(ValueError, match="different plan"):
        run(tmp_path, "square", hashes[:-1], [batch])


def test_failure(tmp_path):
    def offline(i):
        raise TimeoutError()

    hashes = reference("a", 12, scalar)
    with pytest.raises(RuntimeError):
        run(tmp_path, "a", hashes, [cpu("a", offline)])
    assert run(tmp_path, "a", hashes, [cpu("a", offline), cpu("a", scalar)])[11] == b"121"
    with pytest.raises(ValueError, match="unsupported"):
        run(tmp_path, "a", hashes, [cpu("b", scalar)])
    with pytest.raises(ValueError, match="mismatch"):
        reference("a", 3, scalar, [cpu("a", lambda i: b"0")])
    with pytest.raises(ValueError, match="length"):
        reference("a", 3, scalar, [Worker("short", "a", 3, lambda ids: [])])


def test_fleet(tmp_path):
    script = Path(__file__).resolve().parents[1] / "research/r10/fleet/run.py"
    fleet = SimpleNamespace(**runpy.run_path(str(script)))
    config = tmp_path / "devices.json"
    config.write_text('[{"card":0},{"host":"node","card":1}]')
    with r10(fleet, tmp_path, "roles2", config) as (name, hashes, workers):
        assert len(hashes) == 4608
        assert [w.name for w in workers] == ["cuda", "ssh-cuda"]
        assert workers[0].batch == 8
        cleaned = []
        fleet.build = lambda *args: ("dummy", None)
        fleet.cmd = lambda *args, **kwargs: cleaned.append(True)
        fleet.execute = lambda *args: b"wrong\n1 1\n"
        with pytest.raises(ValueError, match="reference mismatch"):
            workers[0].execute((0,))
    assert cleaned == [True]


def test_orphan_shards(tmp_path):
    hashes = reference("a", 2, scalar)
    run(tmp_path, "a", hashes, [cpu("a", scalar)])
    manifest = tmp_path / "plan.json"
    manifest.unlink()
    with pytest.raises(ValueError, match="missing plan"):
        run(tmp_path, "b", hashes[:1], [cpu("b", scalar)])
    assert not manifest.exists()
    assert (tmp_path / "1.bin").read_bytes() == scalar(1)


def test_extra_shard(tmp_path):
    hashes = reference("a", 1, scalar)
    run(tmp_path, "a", hashes, [cpu("a", scalar)])
    (tmp_path / "1.bin").write_bytes(scalar(1))
    with pytest.raises(ValueError, match="outside plan"):
        run(tmp_path, "a", hashes, [cpu("a", scalar)])
