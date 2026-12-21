"""Exploratory matched-family distribution, with a declared numerical tie tolerance."""
from pathlib import Path
import argparse
import json
import numpy as np


def distribution(panel, threshold):
    # Exclude all withheld families from the four model-development shards.
    delta = panel["adaptive"][256:, 1] - panel["fixed"][256:, 1]
    if delta.shape != (50944,) or not np.isfinite(delta).all():
        raise ValueError("unexpected family panel")
    gain = int(np.sum(delta > threshold))
    loss = int(np.sum(delta < -threshold))
    return dict(n=len(delta), threshold=threshold, gain=gain, loss=loss,
                within=len(delta)-gain-loss, mean=float(delta.mean()),
                quantiles_10_50_90=np.quantile(delta, [.1, .5, .9]).tolist())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threshold", type=float, default=.001)
    args = parser.parse_args()
    if not np.isfinite(args.threshold) or args.threshold < 0:
        parser.error("choose a nonnegative finite threshold")
    with np.load(Path(__file__).parent / "ai/twins-results.npz") as panel:
        print(json.dumps(distribution(panel, args.threshold), indent=2))
