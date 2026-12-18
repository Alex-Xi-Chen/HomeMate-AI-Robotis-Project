"""Paired resets of the same parked worktop in ROS 2, MoveIt and MuJoCo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ..rgbd.benchmark import setup, trial
from .protocol import MODES, RUNS, WEIGHTS
from .scene import fixtures


def physical(out=RUNS, weights=WEIGHTS, shard=0, shards=1):
    import torch

    from ..cross.features import Encoders
    from ..manipulation.planner import Planner
    from .perception import AlignedDetector

    if not 0 <= shard < shards:
        raise ValueError("Invalid shard")
    torch.set_num_threads(1)
    encoders = Encoders()
    detectors = {m: AlignedDetector(m, weights, encoders=encoders) for m in MODES}
    for m in MODES:
        (out / m).mkdir(exist_ok=True, parents=True)
    planner = Planner()
    try:
        for i, (name, case) in enumerate(fixtures().items()):
            if i % shards != shard:
                continue
            # Counterbalance order. Every call builds a new twin, controller and ROS nodes.
            for mode in MODES if i % 2 == 0 else reversed(MODES):
                trace = []
                row = trial(detectors[mode], planner, case, name, out, trace=trace)
                (out / mode / f"{name}.json").write_text(
                    json.dumps(row, allow_nan=False) + "\n"
                )
                np.savez_compressed(out / mode / f"{name}.npz", qpos=np.array(trace))
                print("trial", mode, name, row["outcome"], row["segments"], flush=True)
    finally:
        planner.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=RUNS)
    p.add_argument("--weights", type=Path, default=WEIGHTS)
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    a = p.parse_args()
    setup(a.out)
    physical(a.out, a.weights, a.shard, a.shards)
