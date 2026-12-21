import asyncio
import json
from pathlib import Path
from time import perf_counter
from statistics import median
import sys

import cupy as cp
from megumi.worldkit import run_network
from megumi_benchmark.network_gpu import run_seeds, settle, transform
from megumi_benchmark.identity import engine_identity


async def main():
    doc = json.loads(Path("examples/network.json").read_bytes())
    if "--noisy" in sys.argv:
        doc["world"]["detection"] = 75
    seeds = list(range(42, 58))
    samples = dict(serial=[], hybrid_loop=[], hybrid_batch=[])
    baseline = None
    batches = []
    for i in range(4):
        for key in list(samples)[::1 if i % 2 else -1]:
            widths = []
            start = perf_counter()
            if key == "hybrid_batch":
                rows = await run_seeds(doc, seeds, widths=widths)
            else:
                opts = {} if key == "serial" else dict(transform=transform, settle=settle)
                rows = [await run_network(dict(doc, seed=s), **opts) for s in seeds]
            if key != "serial":
                cp.cuda.get_current_stream().synchronize()
            elapsed = perf_counter()-start
            if i:
                samples[key].append(elapsed)
                if widths:
                    batches.append(widths)
            if baseline is not None and rows != baseline:
                raise ValueError("batch mismatch")
            baseline = rows
    print({k: median(v) for k,v in samples.items()}, batches, file=sys.stderr)
    print(json.dumps(dict(engine=engine_identity(), detection=doc["world"].get("detection",100), seeds=seeds, seconds=samples, widths=batches,
                          fingerprints=[r["steps"][-1]["fingerprint"] for r in rows]), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
