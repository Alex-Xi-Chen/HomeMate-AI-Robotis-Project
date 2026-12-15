"""MJCF for a robot-mounted RGB camera and a countertop in the kitchen."""

from __future__ import annotations

import math
from xml.etree import ElementTree as ET

import numpy as np

from ..control.drive import tile_xy
from ..control.mujoco_base import MujocoBase
from ..planning.navigator import Coord


def add_station(root: ET.Element, tile: Coord, item: str) -> None:
    """Place the prop in the world, independently of the robot's eventual pose."""
    world = root.find("worldbody")
    base = world.find("body[@name='base']")
    ET.SubElement(
        base,
        "geom",
        type="cylinder",
        pos="0 0 .30",
        size=".014 .17",
        material="graphite",
        **{"class": "trim"},
    )
    ET.SubElement(
        base,
        "geom",
        type="box",
        pos="0 0 .48",
        size=".035 .065 .025",
        material="teal",
        **{"class": "trim"},
    )
    ET.SubElement(
        base, "camera", name="front_rgb", pos=".045 0 .48", xyaxes="0 -1 0 .13 0 1", fovy="26"
    )
    x, y = tile_xy(tile)
    table = ET.SubElement(world, "body", pos=f"{x} {y} .31")
    ET.SubElement(
        table, "geom", type="box", pos="0 0 -.17", size=".54 .32 .14", rgba=".41 .25 .15 1"
    )
    ET.SubElement(
        table, "geom", type="box", pos="0 0 -.015", size=".56 .34 .015", rgba=".77 .59 .40 1"
    )
    ET.SubElement(
        table, "geom", type="box", pos="0 -.32 .30", size=".56 .015 .30", rgba=".36 .48 .52 1"
    )
    prop = ET.SubElement(table, "body", name="counter_item", childclass="trim")
    if item == "mug":
        white = ".98 .98 .96 1"
        ET.SubElement(prop, "geom", type="cylinder", pos="0 0 .078", size=".085 .078", rgba=white)
        ET.SubElement(
            prop, "geom", type="cylinder", pos="0 0 .156", size=".077 .001", rgba=".13 .055 .02 1"
        )
        # Form a grip on the right of the cup in the robot's view.
        for i in range(12):
            points = []
            for index in (i, i + 1):
                a = math.pi * index / 12
                points.extend((-0.078 - 0.055 * math.sin(a), 0, 0.083 + 0.048 * math.cos(a)))
            ET.SubElement(
                prop,
                "geom",
                type="capsule",
                size=".011",
                rgba=white,
                fromto=" ".join(map(str, points)),
            )
    elif item == "apple":
        ET.SubElement(
            prop,
            "geom",
            type="ellipsoid",
            pos="0 0 .08",
            size=".09 .085 .08",
            rgba=".88 .035 .025 1",
        )
        ET.SubElement(
            prop,
            "geom",
            type="capsule",
            fromto="0 0 .15 .01 0 .19",
            size=".005",
            rgba=".22 .11 .035 1",
        )
        ET.SubElement(
            prop,
            "geom",
            type="ellipsoid",
            pos=".035 0 .18",
            size=".036 .016 .009",
            euler="0 -18 0",
            rgba=".12 .52 .075 1",
        )
    elif item != "empty":
        raise ValueError(f"Unknown station item {item}")


def capture(base: MujocoBase) -> np.ndarray:
    """Only RGB pixels leave the camera. No segmentation IDs or simulation labels."""
    import mujoco

    options = mujoco.MjvOption()
    options.flags[mujoco.mjtVisFlag.mjVIS_RANGEFINDER] = False
    with mujoco.Renderer(base.model, height=448, width=448) as renderer:
        renderer.update_scene(base.data, camera="front_rgb", scene_option=options)
        return renderer.render().copy()


def clear_station(base: MujocoBase) -> None:
    """Hide the visual prop when inventory records a successful pickup."""
    item = base.model.body("counter_item")
    base.model.geom_rgba[base.model.geom_bodyid == item.id, 3] = 0
