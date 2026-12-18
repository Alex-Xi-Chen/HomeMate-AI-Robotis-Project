"""Independent scene streams for teaching, model selection and closed-loop testing."""

from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np

from ..team.scenes import Room

ROOT = Path("docs/imitation")
MODELS = Path("runs/policy-models")
OUT = Path("runs/imitation")
GOAL = "Find the white coffee mug and deliver it to the living room table."
SKILL = "Pick up the white coffee mug and retract the arm.\n"
PHASES = ("approach", "descend", "lift", "stow")
HEADS = ("qwen", "llama")
POLICIES = ("moveit", "smolvla", "diffusion")
SEEDS = {"train": 40312, "valid": 40313}
COUNTS = {"train": 64, "valid": 16}


def designs(split):
    rng = random.Random(SEEDS[split])
    for i in range(COUNTS[split]):
        case = Room(
            "side",
            decoy=False,
            diameter_mm=rng.uniform(79, 95),
            offset=rng.uniform(-0.029, 0.029),
            yaw_deg=rng.uniform(-19, 19),
            handle_scale=rng.uniform(0.7, 1.0),
            clutter=i % 5 == 1,
            condition="lighting" if i % 5 == 2 else "clean",
            style=i % 4,
        )
        dock = (
            rng.uniform(-0.005, 0.005),
            rng.uniform(-0.016, 0.035),
            rng.uniform(-0.014, 0.014),
        )
        yield (
            f"{split}-{i:03d}",
            case,
            dock,
            "front_rgb" if i % 2 == 0 else "review_rgb",
        )


def tests():
    return {
        "side": Room("side", offset=0.019, diameter_mm=82, yaw_deg=-7),
        "kitchen": Room("kitchen", offset=-0.022, diameter_mm=90, yaw_deg=11),
        "mixed": Room(
            "kitchen", offset=-0.012, diameter_mm=92, yaw_deg=-13, clutter=True
        ),
        "cart": Room("kitchen", cart=True, offset=0.009, diameter_mm=87, yaw_deg=3),
        "small": Room("side", offset=-0.014, diameter_mm=80, yaw_deg=16),
        "warm": Room(
            "side",
            condition="lighting",
            style=0,
            offset=0.004,
            diameter_mm=85,
            yaw_deg=7,
            decoy=False,
        ),
        "occlusion": Room(
            "side",
            condition="occlusion",
            style=1,
            occlusion=0.54,
            offset=0.016,
            diameter_mm=87,
            yaw_deg=-8,
            decoy=False,
        ),
        "short": Room(
            "side",
            handle_scale=0.63,
            offset=0.008,
            diameter_mm=89,
            yaw_deg=-14,
            decoy=False,
        ),
        "combined": Room(
            "side",
            condition="combined",
            style=1,
            occlusion=0.77,
            diameter_mm=84,
            offset=0.002,
            yaw_deg=-9,
            decoy=False,
        ),
        "edge": Room("kitchen", diameter_mm=93, offset=0.026, yaw_deg=17),
        "can": Room(
            "side",
            kind="can",
            condition="lighting",
            style=3,
            handle_scale=0.55,
            offset=0.009,
            yaw_deg=-14,
            diameter_mm=88,
            decoy=False,
        ),
        "absent": Room(None),
    }


def features(frame, joints):
    """Five physical features plus proprioception. No access to object truth or IK."""
    p = frame["pose"]
    x, y, a = frame["odom"]
    u, v, z = p["xyz"]
    c, s = math.cos(a), math.sin(a)
    theta = math.remainder(p["yaw_rad"] - a - math.pi / 2, math.tau)
    raw = [(u - x) * c + (v - y) * s, -(u - x) * s + (v - y) * c, z, theta, p["gap_mm"]]
    scaled = (np.asarray(raw) - [0.52, 0, 0.435, 0, 88]) / [0.02, 0.022, 0.002, 0.24, 5]
    return np.concatenate((scaled, joints[:6], [sum(joints[6:]) * 10])).astype("f")


def chunk(plans, gap):
    """Keyframes at the actual boundaries of the teacher's four primitive motions."""
    if tuple(p["phase"] for p in plans) != PHASES:
        raise ValueError("incomplete pick")
    return np.array(
        [[*p["positions"][-1], 126.0 if i == 0 else gap] for i, p in enumerate(plans)],
        dtype="f",
    )
