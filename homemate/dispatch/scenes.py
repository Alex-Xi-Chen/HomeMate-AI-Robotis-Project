"""Paired tasks and held-out physical layouts. Only generation and scoring see labels."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from ..autonomy.scene import STATIONS
from ..imitation.protocol import GOAL
from ..manipulation.model import vector
from ..manipulation.scene import TABLE_Z
from ..team.scenes import Room

ROOT = Path("docs/dispatch")
OUT = Path("runs/dispatch")
RUNS = OUT / "guarded"
MODES = ("diffusion", "smolvla", "auto")
REQUESTS = {
    "express": "Express delivery. Minimize delay.",
    "delicate": "Delicate delivery. Take extra care.",
}
GOALS = {k: GOAL + " " + v for k, v in REQUESTS.items()}


@dataclass(frozen=True)
class Counter(Room):
    """Additional longitudinal displacement, kitchen clutter and upright dividers."""

    depth_offset: float = 0.0
    dividers: bool = False

    @property
    def worktop_boxes(self):
        if self.condition not in {
            "clean",
            "lighting",
            "occlusion",
            "clutter",
            "combined",
        }:
            raise ValueError("Unknown counter condition")
        boxes = ()
        if self.condition in ("occlusion", "combined"):
            boxes += ("screen",)
        if self.condition in ("clutter", "combined"):
            boxes += ("carton", "parcel")
        if self.dividers:
            boxes += ("left_bin", "right_bin")
        return boxes

    def decorate(self, root):
        if self.condition != "clean" and self.dividers:
            raise ValueError("Conflicting fixture sets")
        super().decorate(root)
        world = root.find("worldbody")
        x, y = STATIONS[self.mug][1]
        mug = world.find("body[@name='cup']")
        pos = list(map(float, mug.get("pos").split()))
        pos[1] += self.depth_offset
        mug.set("pos", vector(pos))
        if self.dividers:
            for name, dx, dy, h, color in (
                ("left_bin", -0.151, -0.009, 0.163, ".94 .46 .14 1"),
                ("right_bin", 0.151, 0.023, 0.142, ".12 .51 .54 1"),
            ):
                ET.SubElement(
                    world,
                    "geom",
                    type="box",
                    name=name,
                    pos=vector((x + dx, y + dy, TABLE_Z + h / 2)),
                    size=vector((0.016, 0.078, h / 2)),
                    rgba=color,
                )


def layouts():
    # Each layout appears under BOTH priorities and all three policies.
    return {
        "clear": Counter(
            "side", diameter_mm=83, yaw_deg=9, offset=-0.007, depth_offset=0.004
        ),
        "traffic": Counter(
            "kitchen",
            cart=True,
            diameter_mm=89,
            yaw_deg=-14,
            offset=0.013,
            depth_offset=-0.005,
        ),
        "bins": Counter(
            "side",
            dividers=True,
            diameter_mm=93,
            yaw_deg=-18,
            offset=0.019,
            depth_offset=0.009,
        ),
        "market": Counter(
            "kitchen",
            condition="combined",
            cart=True,
            style=1,
            occlusion=0.69,
            diameter_mm=86,
            offset=0.006,
            yaw_deg=-11,
        ),
        "shadow": Counter(
            "side",
            condition="lighting",
            style=2,
            clutter=True,
            offset=-0.015,
            diameter_mm=87,
            yaw_deg=13,
            depth_offset=0.013,
        ),
        "sunset": Counter(
            "side",
            condition="combined",
            style=0,
            occlusion=0.85,
            diameter_mm=82,
            offset=0.008,
            yaw_deg=-6,
            handle_scale=0.75,
        ),
        "angle": Counter(
            "kitchen",
            dividers=True,
            diameter_mm=91,
            offset=0.024,
            yaw_deg=27,
            depth_offset=-0.020,
        ),
        "front": Counter(
            "side",
            diameter_mm=80,
            offset=0.019,
            depth_offset=0.047,
            yaw_deg=-23,
            dividers=True,
        ),
        "back": Counter(
            "kitchen",
            cart=True,
            diameter_mm=96,
            offset=0.016,
            depth_offset=-0.049,
            yaw_deg=-21,
        ),
        "narrow": Counter(
            "side",
            diameter_mm=76,
            offset=-0.015,
            yaw_deg=-16,
            condition="occlusion",
            occlusion=0.88,
            depth_offset=-0.015,
        ),
        "latch": Counter(
            "side",
            kind="can",
            diameter_mm=88,
            yaw_deg=-10,
            offset=0.011,
            condition="lighting",
            style=3,
            handle_scale=0.58,
        ),
        "wrong": Counter(
            "kitchen",
            color="blue",
            condition="combined",
            style=1,
            cart=True,
            diameter_mm=88,
            yaw_deg=7,
            offset=0.005,
            occlusion=0.68,
        ),
    }


def trials():
    return {
        f"{name}-{intent}": (case, intent)
        for name, case in layouts().items()
        for intent in REQUESTS
    }
