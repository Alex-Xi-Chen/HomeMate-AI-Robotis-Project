"""Repeat the same physical benchmark with old and new perception, then time offline."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ..autonomy.scene import STATIONS, Scenario
from ..rgbd.benchmark import fixtures, setup, trial
from ..rgbd.perception import Detector
from .protocol import ALL, COLORS, MODES, SIZES, VIEWS

OUT = Path("runs/cross/bench")


def cases():
    from dataclasses import replace

    old = fixtures()
    # Positive names, dimensions and labels are used only by the simulator and scorer.
    scale = (0.76, 0.90, 1.08, 1.22)
    for j, size in enumerate(SIZES):
        for i, (yaw, dx, clutter) in enumerate(VIEWS):
            old[f"mug-new-{size}-{i}"] = Scenario(
                "side",
                diameter_mm=size,
                yaw_deg=yaw,
                offset=dx,
                handle_scale=scale[(i + j) % 4],
                clutter=clutter,
                decoy=False,
            )
    for j, color in enumerate(COLORS):
        for i in range(2):
            sample = old[f"mug-new-{SIZES[j]}-{(j + i) % 4}"]
            old[f"{color}-new-{i}"] = replace(sample, color=color)
    for j, size in enumerate(SIZES):
        old[f"can-new-{size}"] = replace(old[f"mug-new-{size}-{j}"], kind="can")
    for name, diameter, dx in [
        ("small", 78, -0.017),
        ("large", 106, 0.014),
        ("pair", 94, -0.022),
    ]:
        old[f"apple-{name}"] = Scenario(
            "side",
            kind="apple",
            color="red",
            diameter_mm=diameter,
            offset=dx,
            clutter=name == "pair",
            decoy=False,
        )
    # No mug in the apartment. The standard apple decoy sits on the side table.
    old["empty-extra"] = Scenario(None, decoy=True)
    if set(old) != set(ALL):
        raise ValueError("Invalid trial list")
    return {k: old[k] for k in ALL}


def detector(mode, weights):
    if mode == "fusion":
        return Detector("fusion")
    from .perception import CrossDetector

    return CrossDetector(weights)


def physical(out, modes, weights):
    from ..manipulation.planner import Planner

    planner = Planner()
    try:
        for mode in modes:
            model = detector(mode, weights)
            path = out / mode
            path.mkdir(parents=True, exist_ok=True)
            for name, case in cases().items():
                row = trial(model, planner, case, name, out)
                (path / f"{name}.json").write_text(
                    json.dumps(row, allow_nan=False) + "\n"
                )
                print(mode, name, row["outcome"], row["segments"], flush=True)
    finally:
        planner.close()


class CachedText:
    """Control timing for the original classifier with its constant prompts encoded once."""

    def __init__(self, clip, vision):
        import onnx

        from ..embodied.fetch import DEFAULT_DIR

        # The text and image towers have no shared pre-similarity activations.
        dummy = np.zeros((1, 3, 224, 224), dtype=np.float32)
        self.text = clip.session.run(
            ["text_embeds"], {**clip.text, "pixel_values": dummy}
        )[0]
        graph = onnx.load(DEFAULT_DIR / "model_quantized.onnx")
        self.scale = np.exp(
            onnx.numpy_helper.to_array(
                next(x for x in graph.graph.initializer if x.name == "logit_scale")
            )
        )
        self.vision = vision

    def __call__(self, rgb):
        from ..embodied.vision import decide, preprocess

        (image,) = self.vision.run(["image_embeds"], {"pixel_values": preprocess(rgb)})
        return decide(self.scale * (self.text @ image[0]))


def latency(out, weights):
    import copy
    from itertools import permutations

    from ..rgbd.cloud import project

    models = {k: detector(k, weights) for k in MODES}
    control = copy.copy(models["fusion"])
    control.clip = CachedText(control.clip, models["cross"].encoders.clip)
    models["cached"] = control
    orders = list(permutations(models))
    entries = []
    for i, name in enumerate(ALL):
        with np.load(out / "inputs" / f"{name}.npz", allow_pickle=False) as f:
            rgb, depth = f["rgb"], f["depth"]
            x, y, yaw = f["odom"]
        odom = SimpleNamespace(x=x, y=y, yaw=yaw)
        # One warmup per frame, then all six permutations to balance order.
        for repeat in range(len(orders) + 1):
            start = time.perf_counter()
            xyz, colors = project(rgb, depth)
            project_ms = (time.perf_counter() - start) * 1000
            order = orders[(i + repeat) % len(orders)]
            for pos, mode in enumerate(order):
                obs = models[mode].detect(rgb, xyz, colors, odom, STATIONS["side"][1])
                if repeat:
                    entries.append(
                        {
                            "id": name,
                            "mode": mode,
                            "repeat": repeat,
                            "accepted": obs["ok"],
                            "project_ms": project_ms,
                            "detect_ms": obs["latency_ms"],
                            "position": pos,
                            "score": obs["scores"]["mug"],
                        }
                    )
        print(i + 1, name, flush=True)
    (out / "latency.json").write_text(json.dumps(entries, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=[*MODES, "all", "latency"], default="all")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    setup(args.out)
    if args.mode == "latency":
        latency(args.out, args.weights)
    else:
        physical(args.out, MODES if args.mode == "all" else [args.mode], args.weights)
