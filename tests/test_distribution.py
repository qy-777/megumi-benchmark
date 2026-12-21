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
    lock = json.loads(Path(identity.__file__).with_name("engine.lock.json").read_bytes())
    wheel = ROOT / "vendor" / lock["wheel"]
    from megumi import parse_interventions
    assert parse_interventions([dict(op="clamp_budget", actor=0, amount=1)]).ops[0].active(0)
    assert lock["version"] == "2.0.0"
    assert (ROOT / "requirements-sdk.txt").read_text().strip() == (
        f"./vendor/{wheel.name} --hash=sha256:{lock['wheel_sha256']}"
    )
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


def _private_sdk_access(source):
    """Inspect imports and their local aliases without importing the inspected code."""
    nodes = list(ast.walk(ast.parse(source)))
    aliases = set()
    loaders = {"__import__", "importlib.import_module"}
    for node in nodes:
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or getattr(node, "level", 0):
            continue
        for item in node.names:
            name = f"{node.module}.{item.name}" if isinstance(node, ast.ImportFrom) else item.name
            if name == "importlib.import_module":
                loaders.add(item.asname or item.name)
            elif name == "importlib" and item.asname:
                loaders.add(item.asname + ".import_module")
            if name.split(".")[0] not in {"megumi", "megumi_run_tools"}:
                continue
            if any(part.startswith("_") or part == "*" for part in name.split(".")):
                yield node.lineno, name
            aliases.add(item.asname or item.name.split(".")[0])

    for node in nodes:
        if isinstance(node, ast.Attribute):
            base, member = node.value, node.attr
        elif isinstance(node, ast.Call) and node.args:
            name = ast.unparse(node.func)
            if name in loaders:
                target = getattr(node.args[0], "value", None)
                if isinstance(target, str) and target.split(".")[0] in {"megumi", "megumi_run_tools"}:
                    yield node.lineno, target  # SDK imports must be statically reviewable.
                continue
            if name != "getattr" or len(node.args) < 2:
                continue
            base, member = node.args[0], getattr(node.args[1], "value", None)
        else:
            continue
        if not isinstance(member, str) or not member.startswith("_") or member in {"__file__", "__name__"}:
            continue
        while isinstance(base, ast.Attribute):
            base = base.value
        if isinstance(base, ast.Name) and base.id in aliases:
            yield node.lineno, member


@pytest.mark.parametrize("source", [
    "from megumi.runtime.adapter import _private as public",
    "import megumi.runtime._private as public",
    "from megumi.runtime import adapter as sdk\nsdk._private()",
    "import megumi as sdk\nsdk.runtime.adapter._private()",
    "import megumi_run_tools as tools\ngetattr(tools, '_private')",
    "from megumi import *",
    "from importlib import import_module as load\nload('megumi._internal')",
])
def test_private_sdk_access_is_detected(source):
    assert list(_private_sdk_access(source))
    assert not list(_private_sdk_access("from megumi import parse_interventions as parse\nparse([])"))


def test_public_sdk_boundary():
    files = [ROOT / "bootstrap.py"]
    for folder in ("src", "suites", "tests"):
        files.extend((ROOT / folder).rglob("*.py"))
    for file in files:
        assert not list(_private_sdk_access(file.read_text("utf8"))), file
