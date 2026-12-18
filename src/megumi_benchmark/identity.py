"""Verify installed SDK payload against the pinned release, independent of Git."""
from hashlib import sha256
from importlib.metadata import distribution
import json
from pathlib import Path

import megumi
import megumi_run_tools


def engine_identity():
    lock = json.loads(Path(__file__).with_name("engine.lock.json").read_bytes())
    dist = distribution(lock["package"])
    if dist.version != lock["version"]:
        raise ValueError("engine version differs from lock")
    origin = json.loads(dist.read_text("direct_url.json") or "{}")
    artifact = origin.get("archive_info", {}).get("hashes", {}).get("sha256")
    if artifact != lock["wheel_sha256"]:
        raise ValueError("engine artifact not verified, install the pinned S1 wheel")
    actual = {}
    for package in (megumi, megumi_run_tools):
        root = Path(package.__file__).resolve().parent
        if root != Path(dist.locate_file(package.__name__)).resolve():
            raise ValueError("engine package shadowed")
        for p in root.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                actual[p.relative_to(root.parent).as_posix()] = sha256(p.read_bytes()).hexdigest()
    if actual != lock["files"]:
        raise ValueError("installed engine payload differs from pinned wheel")
    return dict(package=lock["package"], version=dist.version, wheel_sha256=artifact,
                payload_sha256=sha256(json.dumps(actual, sort_keys=True).encode()).hexdigest())


def benchmark_sources():
    root = Path(__file__).resolve().parent
    return {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*.py")}
