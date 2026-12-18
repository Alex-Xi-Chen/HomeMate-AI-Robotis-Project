"""Original paired set and separate rear worktop perturbations."""

from dataclasses import replace
from pathlib import Path

from ..dispatch.scenes import REQUESTS, layouts, trials

OUT = Path("runs/adaptive")
ROOT = Path("docs/adaptive")


def extra():
    rear = layouts()["back"]
    return {
        "left": replace(
            rear, offset=-0.018, diameter_mm=89, depth_offset=-0.043, yaw_deg=11
        ),
        "small": replace(
            rear, offset=0.008, diameter_mm=82, depth_offset=-0.046, yaw_deg=-6
        ),
        "sidewall": replace(
            rear,
            mug="side",
            cart=False,
            offset=-0.007,
            diameter_mm=92,
            depth_offset=-0.046,
            yaw_deg=17,
        ),
        "shade": replace(
            rear,
            mug="side",
            cart=False,
            offset=0.014,
            diameter_mm=86,
            depth_offset=-0.04,
            yaw_deg=-13,
            condition="lighting",
            style=2,
        ),
    }


def challenge():
    return {
        f"{key}-{intent}": (case, intent)
        for key, case in extra().items()
        for intent in REQUESTS
    }


def cases():
    return {**trials(), **challenge()}
