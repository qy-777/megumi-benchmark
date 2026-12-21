"""Benchmark two deterministic policies on the shared network document."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import cupy as cp
from megumi.worldkit import run_network
from megumi_benchmark.identity import engine_identity
from megumi_benchmark.network_gpu import transform, settle


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


async def compare(document, reject):
    async def choose(view, legal):
        return "no8_r1_r0" if reject and "no8_r1_r0" in legal else None

    opts = {"serial": {}, "cuda": dict(transform=transform, settle=settle)}
    samples = {k: [] for k in opts}
    baseline = None
    for i in range(6):
        for label in list(opts)[::1 if i % 2 else -1]:
            start = perf_counter()
            result = await run_network(document, choose=choose, role="r1", **opts[label])
            if label == "cuda":
                cp.cuda.get_current_stream().synchronize()
            elapsed = perf_counter()-start
            if i:
                samples[label].append(elapsed)
            if baseline is not None and result != baseline:
                raise ValueError("session mismatch")
            baseline = result
    steps = [dict(turn=i+1, action=s["plans"]["r1"], view=digest(s["views"]["r1"]),
                  physical=s["fingerprint"], plans=s["plans"], parent=s["parent"], officers=s["officers"])
             for i, s in enumerate(result["steps"])]
    return dict(seconds=samples, steps=steps, session_sha256=digest(result))


async def main():
    doc = json.loads(Path("examples/network.json").read_bytes())
    data = dict(engine=engine_identity(), document=digest(doc), cupy=cp.__version__,
                device=cp.cuda.runtime.getDeviceProperties(0)["name"].decode(),
                driver=cp.cuda.runtime.driverGetVersion())
    for label in ("approve", "reject"):
        data[label] = await compare(doc, label == "reject")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
