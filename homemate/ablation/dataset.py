"""Render registered CLIP crops and metric surface samples, split by geometry."""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageOps

from ..autonomy.scene import STATIONS, populate
from ..manipulation.scene import ManipulatorBase, initialize
from ..rgbd.cloud import FOCAL, capture, project, split_instances, to_world
from ..rgbd.perception import crop_bounds
from ..world.apartment import Apartment
from .protocol import CONDITIONS, PAIRS, SPLITS, VIEWS
from .scene import Layout

SEED = 68174


def registered_view(rgb, item, count, odom):
    """Map normalized MSG centroids to the continuous 7x7 CLIP patch lattice."""
    left, top, size = crop_bounds(item.bbox) if count > 1 else (0, 0, 448)
    pixels = rgb[top : top + size, left : left + size]
    points = item.sample()
    center = points.mean(0, dtype=np.float64)
    radius = max(np.linalg.norm(points - center, axis=1).max(), 1e-6)
    origin = to_world(np.zeros((1, 3)), odom)[0]
    axes = to_world(np.eye(3), odom) - origin
    extrinsic = np.column_stack((axes * radius, axes @ (center - origin)))
    # Integer pixel indices are at half-pixel offsets from the crop boundary.
    k = np.array([[FOCAL, 0, 224 - left], [0, FOCAL, 224 - top], [0, 0, size / 7]])
    matrix = k @ extrinsic
    return pixels, points, matrix.astype(np.float32)


def render(home, case, views):
    import mujoco as mj

    dock, center = STATIONS["side"]
    sim = ManipulatorBase(
        home, dock, setup_scene=lambda root: populate(root, case), initialize=initialize
    )
    body = sim.data.joint("cup_free")
    with mj.Renderer(sim.model, width=448, height=448) as renderer:
        for x, y, theta, dx, dy, yaw, gain, sigma, drop, noise in views:
            sim.data.qpos[:2] = x, y
            sim.data.qpos[3:7] = [np.cos(theta / 2), 0, 0, np.sin(theta / 2)]
            body.qpos[:2] = np.asarray(center) + [dx, dy]
            body.qpos[3:7] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            mj.mj_forward(sim.model, sim.data)
            rgb, depth = capture(sim, renderer)
            rng = np.random.default_rng(int(noise))
            rgb = np.clip(rgb * gain, 0, 255).astype(np.uint8)
            depth += rng.normal(0, sigma, depth.shape).astype(np.float32)
            depth[rng.random(depth.shape) < drop] = 0
            odom = SimpleNamespace(x=x, y=y, yaw=theta)
            objects = split_instances(*project(rgb, depth), odom, center)
            # Supervision only. Keep the largest fragment of the central object,
            # never a neighbouring box. Deployment scores every instance.
            central = [
                o
                for o in objects
                if abs(np.median(o.xyz[:, 0]) - center[0] - dx) < 0.063
                and abs(np.median(o.xyz[:, 1]) - center[1] - dy) < 0.061
            ]
            item = max(central, key=lambda o: len(o.xyz))
            pixels, points, matrix = registered_view(rgb, item, len(objects), odom)
            img = ImageOps.fit(
                Image.fromarray(pixels), (224, 224), method=Image.Resampling.BICUBIC
            )
            yield np.asarray(img), points, matrix, len(item.xyz), len(objects)


def group_rows(group):
    rng = np.random.default_rng([SEED, group])
    split = int(np.searchsorted(np.cumsum(SPLITS), group, side="right"))
    home = Apartment()
    diameter = rng.uniform(74, 100)
    scale = rng.uniform(0.74, 1.28)
    color = ("blue", "red", "green", "yellow")[group % 4]
    rows = []
    for j, condition in enumerate(CONDITIONS):
        amount = rng.random()
        style = group + j
        views = [
            (
                4.8 + rng.uniform(-0.013, 0.013),
                -2.4 + rng.uniform(-0.018, 0.018),
                -np.pi / 2 + rng.uniform(-0.037, 0.037),
                rng.uniform(-0.017, 0.019),
                rng.uniform(-0.009, 0.009),
                rng.uniform(-0.54, 0.54),
                rng.uniform(0.78, 1.12),
                rng.uniform(0, 0.00125),
                rng.uniform(0, 0.08),
                rng.integers(2**32),
            )
            for _ in range(VIEWS)
        ]
        for label, (kind, tint) in enumerate(
            (("mug", "white"), ("mug", color), ("can", "white"), ("apple", "red"))
        ):
            case = Layout(
                "side",
                decoy=False,
                kind=kind,
                color=tint,
                diameter_mm=diameter,
                handle_scale=scale,
                condition=condition,
                style=style,
                occlusion=amount,
            )
            for index, sample in enumerate(render(home, case, views)):
                rows.append(
                    (
                        *sample,
                        group,
                        split,
                        label,
                        diameter,
                        scale,
                        tint,
                        index,
                        views[index],
                        condition,
                        style,
                        amount,
                    )
                )
    print("geometry", group, len(rows), "pairs", flush=True)
    return rows


def generate(out=PAIRS, workers=1):
    keys = (
        "rgb",
        "xyz",
        "matrix",
        "size",
        "instances",
        "group",
        "split",
        "label",
        "diameter",
        "handle",
        "color",
        "view",
        "settings",
        "condition",
        "style",
        "occlusion",
    )
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=get_context("spawn")
    ) as pool:
        examples = [
            r for group in pool.map(group_rows, range(sum(SPLITS))) for r in group
        ]
    out.parent.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(
        out,
        seed=SEED,
        **{
            k: np.asarray(v)
            for k, v in zip(keys, zip(*examples, strict=True), strict=True)
        },
    )


if __name__ == "__main__":
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=PAIRS)
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    os.environ.setdefault("MUJOCO_GL", "egl")
    generate(args.out, args.workers)
