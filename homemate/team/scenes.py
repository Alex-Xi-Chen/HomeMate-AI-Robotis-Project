"""Paired simulation protocol. Scene labels are accessed by generation and scoring only."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from xml.etree import ElementTree as ET

from ..ablation.challenge import Lookalike, challenges
from ..manipulation.model import vector
from ..rgbd.fixtures import deliveries

SIDE_YAW = math.atan(0.24)
SIDE_PITCH = math.atan(0.082 / 0.402)
# The second camera is fixed to the opposite side of the mast and looks down.
SIDE_POSITION = (0.12, -0.096, 0.446)
MODES = ("A", "B", "C", "D")


@dataclass(frozen=True)
class Room(Lookalike):
    @property
    def worktop_boxes(self):
        return () if self.condition == "clean" else super().worktop_boxes

    def decorate(self, root):
        if self.condition != "clean":
            super().decorate(root)
        base = root.find("worldbody/body[@name='base']")
        a, p = SIDE_YAW, SIDE_PITCH
        right = (math.sin(a), -math.cos(a), 0.0)
        up = (math.sin(p) * math.cos(a), math.sin(p) * math.sin(a), math.cos(p))
        ET.SubElement(
            base,
            "camera",
            name="review_rgb",
            pos=vector(SIDE_POSITION),
            xyaxes=vector((*right, *up)),
            fovy="32",
        )


def cases():
    source = deliveries()
    # A fixed, chronological stream. No program learns the fixture identity.
    previous = challenges()
    return {
        "nominal": Room(**asdict(source["nominal"])),
        "recovery": Room(**asdict(source["recovery"])),
        "near": Room(**asdict(source["near"])),
        "latch": Room(**asdict(previous["can-extra-lighting-3"])),
        "short": Room(**asdict(previous["mug-extra-lighting-3"])),
        "occluded": Room(
            "side",
            condition="combined",
            style=1,
            occlusion=0.81,
            yaw_deg=-9,
            decoy=False,
        ),
        "warm": Room(
            "side",
            condition="lighting",
            style=0,
            diameter_mm=84,
            yaw_deg=5,
            decoy=False,
        ),
        "missing": Room(**asdict(source["missing"])),
        "retry_limit": Room(**asdict(source["retry_limit"])),
        "interlock": Room(**asdict(source["interlock"])),
    }
