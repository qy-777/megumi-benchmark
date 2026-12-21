"""Offline statistics after all five production queues pass the shard audit."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def main(root, volume):
    here = Path(__file__).resolve().parents[1]
    report = json.loads((root / "fleet-audit.json").read_bytes())
    if report["smoke"] or not report["final"] or report["ordered_sha256"] != json.loads(
            (here / "fleet/expected.json").read_bytes()):
        raise ValueError("production audit required")
    size, sha = json.loads((here / "volumes.json").read_bytes())["r10-cpu.zip"]
    with volume.open("rb") as f:
        if volume.stat().st_size != size or hashlib.file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError("CPU volume mismatch")
        with zipfile.ZipFile(f) as z:
            z.extractall(root)
    work = Path(tempfile.mkdtemp(prefix="analysis-", dir=root))
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUTF8="1")
    subprocess.run([sys.executable, "-I", str(here/"org/audit.py"), str(work/"org"),
                    "--statistics", "--raw", str(root), "--aux", str(root/"cpu")],
                   cwd=work, check=True)
    subprocess.run([sys.executable, "-E", "-s", "-X", "utf8", str(here/"ai/handoff.py"),
                    "--statistics", "--raw", str(root/"results"), "--out", str(work/"ai")],
                   cwd=work, check=True)
    print("Verified statistics:", work.name)


if __name__ == "__main__":
    main(*(Path(a).resolve() for a in sys.argv[1:]))
