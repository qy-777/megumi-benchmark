"""Rebuild locked QA scores without credentials or external sources."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from megumi_benchmark.identity import engine_identity

ROOT = Path(__file__).resolve().parent


def historical():
    expected = json.loads((ROOT / "checksums.json").read_bytes())
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, checksum in expected.items():
            target = folder / name
            if not target.resolve().is_relative_to(folder.resolve()):
                raise ValueError("invalid archive path")
            source = ROOT / name
            if name.endswith(".py"):
                original = Path(str(source) + ".source.gz")
                data = gzip.decompress(original.read_bytes()) if original.exists() else Path(str(source) + ".snapshot").read_bytes()
            else:
                data = source.read_bytes()
            if sha256(data).hexdigest() != checksum:
                raise ValueError(f"QA input altered: {name}")
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(data)
        (folder / "checksums.json").write_bytes((ROOT / "checksums.json").read_bytes())
        # Only run the locked offline scorers. No collector is called.
        entry = (ROOT / "reproduce.py.snapshot").read_text("utf8")
        (folder / "score_archive.py").write_text(entry.replace("    import scoring", "    from wheels import scoring"), "utf8")
        run = subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", "score_archive.py"],
                             cwd=folder, capture_output=True, text=True, encoding="utf8")
        if run.returncode or run.stdout.splitlines() != (ROOT / "verification.log").read_text("utf8").splitlines():
            raise ValueError("historical comparison mismatch: " + run.stderr)
    print("PASS historical checksums and paired comparisons", len(expected), flush=True)


def engine_checks():
    if not __debug__:
        raise RuntimeError("verification requires assertions enabled")
    print("Engine", engine_identity(), flush=True)
    for name in ["atomic.run_offline", "factors.score", "factors.check_conditional", "factors.transfer"]:
        subprocess.run([sys.executable, "-m", "suites.handoff_qa." + name, "--engine"], check=True)
    print("PASS handoff_qa")


if __name__ == "__main__":
    historical()
    engine_checks()
