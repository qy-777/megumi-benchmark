"""Offline R10 statistics verification. Never runs CUDA or SDK witnesses."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
    raise RuntimeError("Assertions must be enabled")
os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUTF8="1")
here = Path(__file__).resolve().parent
import numpy as np


def verify_sources():
    for name, expected in json.loads((here / "evidence.json").read_bytes()).items():
        path = here / name
        data = path.read_bytes()
        if path.suffix not in (".npz", ".zip"):
            data = data.replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Modified evidence: " + name)


def unpack(folder, out):
    volumes = json.loads((here / "volumes.json").read_bytes())
    for name, (size, digest) in volumes.items():
        path = folder / name
        with path.open("rb") as f:
            if path.stat().st_size != size or hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(name)
        with zipfile.ZipFile(path) as archive:
            archive.extractall(out)
        print(name, "OK", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--volumes", type=Path)
    args = parser.parse_args()
    verify_sources()
    out = args.out.resolve()
    out.mkdir(parents=True)
    folder = args.volumes.resolve() if args.volumes else None
    os.chdir(out)
    org = [sys.executable, "-I", str(here / "org/audit.py"), str(out / "org"), "--statistics"]
    if folder:
        unpack(folder, out)
        org.extend(["--raw", str(out), "--aux", str(out / "cpu")])
    subprocess.run(org, check=True)
    inputs = here / "cross/calibration"
    for file in inputs.glob("org*.npz"):
        with np.load(file) as ref, np.load(out / "org/transfer" / file.name) as actual:
            for key in ref.files:
                np.testing.assert_array_equal(ref[key], actual[key])
    ai = [sys.executable, "-E", "-s", "-X", "utf8", str(here / "ai/handoff.py"), "--statistics"]
    if folder:
        ai.extend(["--raw", str(out / "results"), "--out", str(out / "ai")])
    subprocess.run(ai, check=True)
    with np.load(here / "ai/twins-results.npz") as panel:
        d = (panel["adaptive"] - panel["fixed"])[256:, 1]
        print(f"Adaptive minus fixed realized utility, {len(d)} fresh families, mean +/- 95% half-width: {d.mean():.9f} +/- {1.96*d.std(ddof=1)/len(d)**.5:.9f}")
    print("Statistics verified from", "30292 shards and CPU totals" if folder else "archived panels")


if __name__ == "__main__":
    main()
