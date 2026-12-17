"""Generate aligned, instance-level RGB and partial surface samples in MuJoCo."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageOps

from ..autonomy.scene import STATIONS, Scenario, populate
from ..manipulation.scene import ManipulatorBase, initialize
from ..rgbd.cloud import capture, project, split_instances
from ..rgbd.perception import crop
from ..world.apartment import Apartment

SPLITS = (16, 4, 4)
VIEWS = 10
SEED = 3607


def render_group(home, case, views):
    import mujoco as mj

    dock, center = STATIONS["side"]
    sim = ManipulatorBase(
        home, dock, setup_scene=lambda root: populate(root, case), initialize=initialize
    )
    body = sim.data.joint("cup_free")
    with mj.Renderer(sim.model, width=448, height=448) as renderer:
        for x, y, theta, dx, dy, yaw, gain, sigma, drop, seed in views:
            sim.data.qpos[:2] = x, y
            sim.data.qpos[3:7] = [np.cos(theta / 2), 0, 0, np.sin(theta / 2)]
            body.qpos[:2] = np.asarray(center) + [dx, dy]
            body.qpos[3:7] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            mj.mj_forward(sim.model, sim.data)
            rgb, depth = capture(sim, renderer)
            rng = np.random.default_rng(int(seed))
            rgb = np.clip(rgb.astype(float) * gain, 0, 255).astype(np.uint8)
            depth += rng.normal(0, sigma, depth.shape).astype(np.float32)
            depth[rng.random(depth.shape) < drop] = 0
            objects = split_instances(
                *project(rgb, depth), SimpleNamespace(x=x, y=y, yaw=theta), center
            )
            # One fixture per image. A disconnected fragment is never the label source.
            inst = max(objects, key=lambda i: len(i.xyz))
            frame = rgb if len(objects) == 1 else crop(rgb, inst.bbox)
            img = ImageOps.fit(
                Image.fromarray(frame), (224, 224), method=Image.Resampling.BICUBIC
            )
            yield np.asarray(img), inst.sample(), len(inst.xyz)


def generate(out, seed=SEED):
    rng = np.random.default_rng(seed)
    home = Apartment()
    examples = []
    group = 0
    for split, count in enumerate(SPLITS):
        for _ in range(count):
            diameter = rng.uniform(74, 100)
            handle = rng.uniform(0.73, 1.28)
            # Every colour pair shares a geometry and viewpoints, and stays in one split.
            views = [
                (
                    4.8 + rng.uniform(-0.016, 0.016),
                    -2.4 + rng.uniform(-0.025, 0.025),
                    -np.pi / 2 + rng.uniform(-0.05, 0.05),
                    rng.uniform(-0.028, 0.028),
                    rng.uniform(-0.025, 0.025),
                    rng.uniform(-0.51, 0.51),
                    rng.uniform(0.68, 1.14),
                    rng.uniform(0, 0.00125),
                    rng.uniform(0, 0.085),
                    rng.integers(2**32),
                )
                for _ in range(VIEWS)
            ]
            color = ("blue", "red", "green", "yellow")[group % 4]
            for label, (kind, tint) in enumerate(
                [("mug", "white"), ("mug", color), ("can", "white"), ("apple", "red")]
            ):
                case = Scenario(
                    "side",
                    kind=kind,
                    diameter_mm=diameter,
                    handle_scale=handle,
                    color=tint,
                    decoy=False,
                )
                for index, (image, xyz, n) in enumerate(
                    render_group(home, case, views)
                ):
                    examples.append(
                        (
                            image,
                            xyz,
                            n,
                            group,
                            split,
                            label,
                            diameter,
                            handle,
                            tint,
                            index,
                            views[index],
                        )
                    )
            group += 1
            print(group, "groups", len(examples), "pairs", flush=True)
    keys = (
        "rgb",
        "xyz",
        "size",
        "group",
        "split",
        "label",
        "diameter",
        "handle",
        "color",
        "view",
        "settings",
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        seed=seed,
        **{
            k: np.asarray(v)
            for k, v in zip(keys, zip(*examples, strict=True), strict=True)
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/cross/pairs.npz"))
    p.add_argument("--seed", type=int, default=SEED)
    args = p.parse_args()
    os.environ.setdefault("MUJOCO_GL", "egl")
    generate(args.out, args.seed)
