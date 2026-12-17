"""Generate single-view training examples at actual robot docking poses."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ..autonomy.scene import STATIONS, Scenario, populate
from ..manipulation.scene import ManipulatorBase, initialize
from ..world.apartment import Apartment
from .cloud import LABELS, capture, project, split_instances


def generate(out, seed=854):
    import mujoco as mj

    rng = np.random.default_rng(seed)
    home = Apartment()
    station, centre = STATIONS["side"]
    samples = []
    for split, count in enumerate((12, 3, 4)):
        for group in range(count):
            for label, kind in enumerate(LABELS):
                diameter = rng.uniform(74, 100)
                handle = rng.uniform(0.83, 1.20)
                case = Scenario(
                    "side",
                    kind=kind,
                    diameter_mm=diameter,
                    handle_scale=handle,
                    color="red" if kind == "apple" else "white",
                    decoy=False,
                )
                sim = ManipulatorBase(
                    home,
                    station,
                    setup_scene=lambda root, case=case: populate(root, case),
                    initialize=initialize,
                )
                obj = sim.data.joint("cup_free")
                with mj.Renderer(sim.model, width=448, height=448) as renderer:
                    for _ in range(12):
                        # Sampling the fixture changes only the rendered training scene.
                        base_yaw = -np.pi / 2 + rng.uniform(-0.04, 0.04)
                        yaw = rng.uniform(-0.52, 0.52)
                        x, y = (
                            centre[0] + rng.uniform(-0.013, 0.013),
                            -2.4 + rng.uniform(-0.025, 0.025),
                        )
                        sim.data.qpos[:2] = x, y
                        sim.data.qpos[3:7] = [
                            np.cos(base_yaw / 2),
                            0,
                            0,
                            np.sin(base_yaw / 2),
                        ]
                        obj.qpos[:2] = np.asarray(centre) + rng.uniform(
                            -0.033, 0.033, 2
                        )
                        obj.qpos[3:7] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
                        mj.mj_forward(sim.model, sim.data)
                        rgb, depth = capture(sim, renderer)
                        depth += rng.normal(
                            0, rng.uniform(0, 0.0014), depth.shape
                        ).astype(np.float32)
                        depth[rng.random(depth.shape) < rng.uniform(0, 0.10)] = 0
                        odom = SimpleNamespace(x=x, y=y, yaw=base_yaw)
                        items = split_instances(*project(rgb, depth), odom, centre)
                        if not items:
                            raise RuntimeError("Empty training foreground")
                        inst = max(items, key=lambda item: len(item.xyz))
                        # Save only visible points. Scene IDs are supervision, never features.
                        samples.append(
                            (inst.sample(), label, split, group, diameter, handle, yaw)
                        )
        print(f"split {split}: {len(samples)} cumulative views", flush=True)
    keys = ("xyz", "label", "split", "group", "diameter", "handle", "yaw")
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        seed=seed,
        **{
            k: np.asarray(v)
            for k, v in zip(keys, zip(*samples, strict=True), strict=True)
        },
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("runs/rgbd/visible.npz"))
    ap.add_argument("--seed", type=int, default=854)
    args = ap.parse_args()
    os.environ.setdefault("MUJOCO_GL", "egl")
    generate(args.out, args.seed)
