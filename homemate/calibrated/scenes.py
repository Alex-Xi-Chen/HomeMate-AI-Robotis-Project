"""Evaluation fixtures independent of the historical fixed-policy calibration."""

from __future__ import annotations

from dataclasses import dataclass, replace
from xml.etree import ElementTree as ET

from ..autonomy.scene import STATIONS
from ..dispatch.scenes import REQUESTS, Counter
from ..manipulation.model import vector
from ..manipulation.scene import TABLE_Z


@dataclass(frozen=True)
class Galley(Counter):
    aisle: bool = False

    @property
    def worktop_boxes(self):
        return super().worktop_boxes + (
            ("rail_left", "rail_right") if self.aisle else ()
        )

    def decorate(self, root):
        if not self.aisle:
            return super().decorate(root)
        # Generate the inherited obstacles separately from the asymmetric side rails.
        if (
            self.condition not in ("lighting", "occlusion")
            or self.dividers
            or self.clutter
        ):
            raise ValueError("overlapping fixtures")
        Counter.decorate(replace(self, aisle=False), root)
        world = root.find("worldbody")
        x, y = STATIONS[self.mug][1]
        for name, dx, dy, h, color in (
            ("rail_left", -0.149, -0.035, 0.187, ".14 .55 .72 1"),
            ("rail_right", 0.132, 0.022, 0.154, ".96 .48 .10 1"),
        ):
            ET.SubElement(
                world,
                "geom",
                name=name,
                type="box",
                pos=vector((x + dx, y + dy, TABLE_Z + h / 2)),
                size=vector((0.012, 0.081, h / 2)),
                rgba=color,
            )


def layouts():
    return {
        "dusk": Galley(
            "kitchen",
            cart=True,
            condition="combined",
            style=0,
            occlusion=0.77,
            offset=0.012,
            diameter_mm=88,
            yaw_deg=-15,
            depth_offset=-0.012,
        ),
        "corridor": Galley(
            "side",
            condition="lighting",
            aisle=True,
            style=3,
            offset=-0.012,
            diameter_mm=86,
            yaw_deg=20,
            depth_offset=-0.009,
        ),
        "shelf": Galley(
            "kitchen",
            cart=True,
            condition="lighting",
            style=2,
            aisle=True,
            offset=0.013,
            diameter_mm=91,
            yaw_deg=-12,
            depth_offset=-0.044,
        ),
        "amber": Galley(
            "side",
            condition="combined",
            style=1,
            occlusion=0.91,
            offset=0.004,
            diameter_mm=81,
            yaw_deg=14,
            handle_scale=0.84,
        ),
        "hook": Galley(
            "kitchen",
            cart=True,
            condition="occlusion",
            style=1,
            occlusion=0.64,
            aisle=True,
            offset=0.009,
            diameter_mm=89,
            yaw_deg=-22,
            depth_offset=0.016,
        ),
        "fruit": Galley(
            "side",
            condition="lighting",
            style=2,
            clutter=True,
            offset=-0.019,
            diameter_mm=90,
            yaw_deg=16,
            depth_offset=0.019,
        ),
        "crates": Galley(
            "side",
            condition="clutter",
            style=3,
            offset=0.011,
            diameter_mm=79,
            yaw_deg=21,
            depth_offset=-0.013,
        ),
        "cold": Galley(
            "kitchen",
            cart=True,
            condition="combined",
            style=3,
            occlusion=0.71,
            offset=0.008,
            diameter_mm=85,
            yaw_deg=-18,
            depth_offset=-0.008,
        ),
        "corner": Galley(
            "side",
            condition="lighting",
            style=1,
            aisle=True,
            offset=0.017,
            diameter_mm=95,
            yaw_deg=-19,
            depth_offset=-0.041,
        ),
        "edge": Galley(
            "kitchen",
            cart=True,
            condition="lighting",
            style=3,
            clutter=True,
            offset=-0.014,
            diameter_mm=87,
            yaw_deg=9,
            depth_offset=-0.046,
        ),
        "shield": Galley(
            "side",
            condition="occlusion",
            aisle=True,
            occlusion=0.83,
            offset=0.013,
            diameter_mm=78,
            yaw_deg=-17,
            depth_offset=0.023,
        ),
        "rim": Galley(
            "kitchen",
            cart=True,
            condition="clutter",
            style=1,
            offset=0.017,
            diameter_mm=92,
            yaw_deg=-9,
            depth_offset=0.025,
        ),
        "oblique": Galley(
            "side",
            condition="lighting",
            style=0,
            aisle=True,
            offset=0.021,
            diameter_mm=83,
            yaw_deg=26,
            depth_offset=-0.019,
        ),
        "marketnight": Galley(
            "kitchen",
            cart=True,
            condition="combined",
            style=2,
            occlusion=0.8,
            offset=0.004,
            diameter_mm=84,
            yaw_deg=8,
            handle_scale=0.91,
        ),
        "far": Galley(
            "side",
            condition="occlusion",
            style=3,
            occlusion=0.74,
            offset=0.013,
            diameter_mm=89,
            yaw_deg=-13,
            depth_offset=-0.042,
        ),
        "sealed": Galley(
            "kitchen",
            cart=True,
            condition="lighting",
            style=2,
            kind="can",
            offset=-0.01,
            diameter_mm=84,
            yaw_deg=12,
            handle_scale=0.68,
        ),
        "blue": Galley(
            "side",
            condition="combined",
            style=0,
            occlusion=0.75,
            color="blue",
            diameter_mm=89,
            offset=0.01,
            yaw_deg=-11,
        ),
        "green": Galley(
            "kitchen",
            cart=True,
            condition="lighting",
            style=1,
            aisle=True,
            color="green",
            diameter_mm=82,
            offset=0.015,
            yaw_deg=12,
        ),
    }


def trials():
    return {
        f"{key}-{intent}": (case, intent)
        for key, case in layouts().items()
        for intent in REQUESTS
    }
