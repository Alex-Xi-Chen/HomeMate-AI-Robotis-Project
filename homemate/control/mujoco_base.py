"""MuJoCo backend. Only wheel actuator targets are written during a drive."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from xml.etree import ElementTree as ET

from ..planning.navigator import Coord
from ..world.apartment import Apartment
from .drive import TILE_M, Feedback, Velocity, tile_xy

WHEEL_RADIUS = 0.070
TRACK = 0.308
RAYS = range(-30, 31, 5)


def wheel_rates(command: Velocity) -> tuple[float, float]:
    """Left/right axle setpoints in radians per second."""
    half = command.angular * TRACK / 2
    return (command.linear - half) / WHEEL_RADIUS, (command.linear + half) / WHEEL_RADIUS


def scene_xml(apt: Apartment, start: Coord, obstacles: tuple[Coord, ...],
              markers: tuple[Coord, ...],
              setup_scene: Callable[[ET.Element], None] | None = None) -> str:
    """Extrude HomeMate's actual wall tiles, leaving the four doorways open."""
    root = ET.parse(Path(__file__).with_name("base.xml")).getroot()
    world = root.find("worldbody")
    body = world.find("body")
    x, y = tile_xy(start)
    body.set("pos", f"{x} {y} .071")
    for i, angle in enumerate(RAYS):
        a = math.radians(angle)
        name = f"beam{i}"
        ET.SubElement(body, "site", name=name, size=".001", pos="0 0 .165",
                      zaxis=f"{math.cos(a)} {math.sin(a)} 0", rgba="0 0 0 0")
        ET.SubElement(root.find("sensor"), "rangefinder", site=name)

    # Continuous floor avoids contact seams under the wheels.
    half = TILE_M / 2
    cx, cy = (apt.cols - 1) * half, -(apt.rows - 1) * half
    ET.SubElement(world, "geom", type="box", pos=f"{cx} {cy} -.05",
                  size=f"{apt.cols * half} {apt.rows * half} .05", material="floor")
    ET.SubElement(world, "light", pos=f"{cx - 2} {cy - 3} 9", dir=".2 .3 -1",
                  diffuse=".48 .46 .41", cutoff="75")
    for tile in sorted(apt.walls()):
        if apt.is_door(*tile):
            continue
        x, y = tile_xy(tile)
        ET.SubElement(world, "geom", type="box", pos=f"{x} {y} .21",
                      size=f"{half} {half} .21", rgba=".32 .405 .48 1")
    # Visual-only floor markers for the target appliance and owner.
    for tile, color in zip(markers, (".04 .61 .56 1", ".97 .65 .17 1"), strict=False):
        x, y = tile_xy(tile)
        ET.SubElement(world, "site", type="cylinder", pos=f"{x} {y} .002",
                      size=".22 .002", rgba=color)
        ET.SubElement(world, "site", type="cylinder", pos=f"{x} {y} .005",
                      size=".145 .002", rgba=".95 .97 .99 1")
    for tile in obstacles:
        if not apt.is_walkable(*tile) or tile == start:
            raise ValueError(f"Invalid obstacle tile {tile}")
        x, y = tile_xy(tile)
        ET.SubElement(world, "geom", type="box", pos=f"{x} {y} .20",
                      size=".21 .21 .20", rgba=".94 .35 .12 1")
    if setup_scene:
        setup_scene(root)
    return ET.tostring(root, encoding="unicode")


class MujocoBase:
    """Free rigid body, two driven wheels, passive supports and a frontal range fan."""

    def __init__(self, apt: Apartment, start: Coord, *, obstacles: tuple[Coord, ...] = (),
                 markers: tuple[Coord, ...] = (),
                 setup_scene: Callable[[ET.Element], None] | None = None,
                 initialize: Callable[[MujocoBase], None] | None = None) -> None:
        import mujoco

        if not apt.is_walkable(*start):
            raise ValueError("Start must be on the floor")
        self._mj = mujoco
        self.model = mujoco.MjModel.from_xml_string(
            scene_xml(apt, start, obstacles, markers, setup_scene))
        self.data = mujoco.MjData(self.model)
        if initialize is not None:
            initialize(self)
        self._mj.mj_step(self.model, self.data, nstep=100)  # settle under gravity

    def observe(self) -> Feedback:
        # Ideal simulated odometry. No map or planned pose enters the feedback.
        body = self.data.body("base")
        x, y, _ = body.xpos
        yaw = math.atan2(body.xmat[3], body.xmat[0])
        ranges = self.data.sensordata
        if not all(map(math.isfinite, ranges)):
            raise ValueError("Invalid MuJoCo rangefinder feedback")
        front = min((float(r) for r in ranges if r >= 0), default=20.0)
        return Feedback(self.data.time, float(x), float(y), yaw, front)

    def step(self, command: Velocity) -> Feedback:
        self.data.ctrl[:2] = wheel_rates(command)
        self._mj.mj_step(self.model, self.data, nstep=25)  # 20 Hz
        return self.observe()

    def stop(self) -> None:
        self.data.ctrl[:2] = 0
        self._mj.mj_step(self.model, self.data, nstep=100)
