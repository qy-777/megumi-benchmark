import ast
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import pytest
from megumi_benchmark import identity
from megumi_benchmark.runner import compile_plan, run

ROOT = Path(__file__).resolve().parents[1]


def test_installed_engine_matches_release():
    wheel, = (ROOT / "vendor").glob("*.whl")
    lock = json.loads(Path(identity.__file__).with_name("engine.lock.json").read_bytes())
    assert lock["wheel_sha256"] == sha256(wheel.read_bytes()).hexdigest()
    with ZipFile(wheel) as z:
        assert lock["files"] == {p: sha256(z.read(p)).hexdigest() for p in z.namelist()
                                 if p.startswith(("megumi/", "megumi_run_tools/"))}
    assert any(p.endswith("/kernel/kernel.py") for p in lock["files"])
    _, manifest = compile_plan("examples/smoke.yaml")
    assert manifest["engine"] == identity.engine_identity()
    assert manifest["engine"]["wheel_sha256"] == lock["wheel_sha256"]
    assert {"runner.py", "metrics.py", "environment.py"} <= set(manifest["sources"])
    assert "file:///" not in json.dumps(manifest)


def test_reject_modified_installation(tmp_path, monkeypatch):
    import shutil
    import megumi
    dist = identity.distribution("megumi-engine")
    for module in (megumi, identity.megumi_run_tools):
        base = tmp_path / module.__name__
        shutil.copytree(Path(module.__file__).parent, base)
        monkeypatch.setattr(module, "__file__", str(base / "__init__.py"))
    monkeypatch.setattr(dist, "locate_file", lambda p: tmp_path / p)
    monkeypatch.setattr(identity, "distribution", lambda name: dist)
    identity.engine_identity()
    (tmp_path / "megumi/kernel/kernel.py").write_text("# mismatched installation")
    with pytest.raises(ValueError, match="payload differs"):
        compile_plan("examples/smoke.yaml")


def test_no_path_injection_or_product_imports():
    for folder in ("src", "suites"):
        for p in (ROOT / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(p.read_text("utf8"))):
                if isinstance(node, ast.Attribute):
                    assert ast.unparse(node) != "sys.path", p
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                for name in names:
                    assert name.partition(".")[0] not in {
                        "studio", "megumi_studio", "megumi_lab", "apps", "tracks", "fastapi", "lab", "agent4cuda"
                    }, (p, name)


def test_verify_read_only(tmp_path):
    plan = "examples/smoke.yaml"
    path = tmp_path / "run"
    assert run(plan, path) == 16

    def contents():
        return {p.name: (p.stat().st_mtime_ns, sha256(p.read_bytes()).hexdigest())
                for p in path.iterdir()}

    before = contents()
    assert run(plan, path, mode="verify") == 16
    assert contents() == before


def test_release_inputs_are_not_vendored():
    import subprocess
    root = Path(__file__).resolve().parents[1]
    tracked = subprocess.check_output(
        ["git", "ls-files", "--", *['vendor', 'examples/probe.yaml']], cwd=root, text=True
    )
    assert tracked.splitlines() == []
