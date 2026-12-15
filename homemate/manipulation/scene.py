"""A mobile arm, a free rigid mug and two physical supporting surfaces."""

from __future__ import annotations

import math
from xml.etree import ElementTree as ET

import numpy as np

from ..control.mujoco_base import MujocoBase
from ..world.apartment import Apartment
from .model import FORE, HOME, JOINTS, NAMES, TOOL, UPPER, vector

TABLE_Z = 0.38
CUP_H = 0.055  # half height
RADIUS = 0.042
OPEN = 0.063
CLOSED = 0.035
KITCHEN = (8.4, -2.91)
DEST = (2.4, -2.31)
TABLE_SIZE = (0.26, 0.158)
PADS = ("pad_a", "pad_b")


def _arm(root, base):
    base.find("geom").set("mass", "8")
    ET.SubElement(
        base, "geom", type="cylinder", pos="0 0 .226", size=".049 .098", material="graphite", mass=".55"
    )
    ET.SubElement(
        base, "geom", type="cylinder", pos="0 0 .26", size=".051 .011", material="teal", mass=".02"
    )
    motors = root.find("actuator")
    parent = base
    for i, (name, link, pos, axis, lo, hi) in enumerate(JOINTS):
        body = ET.SubElement(parent, "body", name=link, pos=vector(pos), gravcomp="1")
        ET.SubElement(
            body,
            "joint",
            name=name,
            axis=vector(axis),
            type="hinge",
            range=vector(np.degrees([lo, hi])),
            armature=str([0.08, 0.09, 0.05, 0.012, 0.012, 0.012][i]),
            damping=".12",
        )
        kp = (800, 1000, 820, 270, 300, 260)[i]
        kv = (23, 29, 18, 5, 5, 5)[i]
        limit = (30, 32, 25, 9, 9, 8)[i]
        ET.SubElement(
            motors,
            "position",
            name=name + "_motor",
            joint=name,
            kp=str(kp),
            kv=str(kv),
            forcerange=vector((-limit, limit)),
            ctrlrange=vector((lo, hi)),
        )
        if i in (1, 2):
            length = UPPER if i == 1 else FORE
            radius = 0.028 if i == 1 else 0.024
            ET.SubElement(
                body,
                "geom",
                type="capsule",
                fromto=f".026 0 0 {length - 0.027} 0 0",
                size=str(radius),
                mass=".34" if i == 1 else ".26",
                material="shell",
            )
            ET.SubElement(
                body,
                "geom",
                type="cylinder",
                size=".039 .037",
                euler="90 0 0",
                mass=".085",
                material="graphite",
            )
            for sign in (-1, 1):
                ET.SubElement(
                    body,
                    "geom",
                    type="cylinder",
                    size=".028 .002",
                    pos=f"0 {sign * 0.038} 0",
                    euler="90 0 0",
                    material="teal",
                    **{"class": "trim"},
                )
        elif i == 5:
            ET.SubElement(
                body,
                "geom",
                type="box",
                pos="0 0 -.037",
                size=".082 .027 .017",
                material="teal",
                mass=".115",
            )
            ET.SubElement(body, "site", name="grasp", pos=f"0 0 {-TOOL}", size=".003", rgba="0 0 0 0")
        else:
            ET.SubElement(
                body,
                "geom",
                type="sphere",
                size=".032" if i == 3 else ".019",
                mass=".055",
                material="graphite",
                contype="0",
                conaffinity="0",
            )
        parent = body
    for sign, name in zip((1, -1), PADS, strict=True):
        pad = ET.SubElement(parent, "body", name=name, pos=f"{sign * 0.009} 0 0", gravcomp="1")
        ET.SubElement(
            pad,
            "joint",
            name=name,
            type="slide",
            axis=f"{sign} 0 0",
            range=".026 .066",
            armature=".018",
            damping=".6",
        )
        ET.SubElement(
            pad,
            "geom",
            type="box",
            name=name,
            pos="0 0 -.119",
            size=".009 .022 .065",
            mass=".059",
            material="graphite",
            condim="6",
            priority="1",
            friction="1.4 .009 .002",
            solref=".005 1",
            solimp=".96 .995 .001",
        )
        ET.SubElement(
            pad,
            "geom",
            type="box",
            pos=f"{sign * 0.009} 0 -.103",
            size=".003 .018 .047",
            material="shell",
            **{"class": "trim"},
        )
        ET.SubElement(
            motors,
            "position",
            name=name + "_motor",
            joint=name,
            kp="1900",
            kv="18",
            forcerange="-18 18",
            ctrlrange=".026 .066",
        )
    # A forward RGB camera on a short offset mast. It moves with the chassis.
    ET.SubElement(
        base,
        "geom",
        type="cylinder",
        pos=".095 .096 .237",
        size=".009 .12",
        mass=".06",
        material="graphite",
    )
    ET.SubElement(
        base, "geom", type="box", pos=".095 .096 .364", size=".024 .034 .02", material="teal", mass=".04"
    )
    ET.SubElement(
        base, "camera", name="front_rgb", pos=".12 .096 .364", xyaxes="-.24 -1 0 0 0 1", fovy="32"
    )
    contact = ET.SubElement(root, "contact")
    for link1, link2 in (("base", "upper"), ("forearm", "hand")):
        ET.SubElement(contact, "exclude", body1=link1, body2=link2)


def _counter(world, name, xy):
    top = ET.SubElement(world, "body", name=name, pos=vector((*xy, TABLE_Z)))
    ET.SubElement(
        top,
        "geom",
        name=name,
        type="box",
        pos="0 0 -.017",
        size=vector((*TABLE_SIZE, 0.017)),
        rgba=".73 .49 .29 1",
        friction="1 .005 .001",
    )
    ET.SubElement(top, "geom", type="box", pos="0 0 -.207", size=".242 .139 .173", rgba=".26 .32 .35 1")
    if name == "kitchen_top":
        ET.SubElement(
            top,
            "geom",
            name="backboard",
            type="box",
            pos="0 -.153 .125",
            size=".26 .005 .125",
            rgba=".37 .52 .56 1",
        )
    else:
        ET.SubElement(top, "site", type="cylinder", size=".078 .0005", rgba=".97 .71 .29 .82")


def _object(world, item):
    if item == "empty":
        return
    cup = ET.SubElement(world, "body", name="cup", pos=vector((*KITCHEN, TABLE_Z + CUP_H + 0.0001)))
    ET.SubElement(cup, "freejoint", name="cup_free")
    if item == "apple":
        ET.SubElement(
            cup,
            "geom",
            type="sphere",
            size=str(CUP_H),
            mass=".14",
            condim="6",
            friction="1.1 .01 .005",
            rgba=".89 .025 .014 1",
        )
        ET.SubElement(
            cup,
            "geom",
            type="capsule",
            size=".004",
            fromto="0 0 .05 .005 0 .07",
            mass=".001",
            material="graphite",
        )
        ET.SubElement(
            cup,
            "geom",
            type="ellipsoid",
            size=".024 .008 .006",
            pos=".019 0 .065",
            rgba=".14 .55 .06 1",
            mass=".001",
        )
        return
    white = ".97 .98 .95 1"
    ET.SubElement(
        cup,
        "geom",
        name="ceramic",
        type="cylinder",
        size=vector((RADIUS, CUP_H)),
        rgba=white,
        mass=".151",
        condim="4",
        solref=".005 1",
    )
    ET.SubElement(
        cup,
        "geom",
        type="cylinder",
        size=".038 .0005",
        pos="0 0 .055",
        rgba=".14 .05 .018 1",
        **{"class": "trim"},
    )
    for i in range(10):
        points = []
        for j in (i, i + 1):
            t = math.pi * j / 10
            points.extend((-0.04 - 0.032 * math.sin(t), 0, 0.031 * math.cos(t)))
        ET.SubElement(
            cup, "geom", type="capsule", size=".005", fromto=vector(points), rgba=white, mass=".0009"
        )


def setup(root, scene):
    if scene not in ("mug", "blocked", "empty", "apple"):
        raise ValueError("Invalid scene")
    root.find("option").set("impratio", "100")
    ET.SubElement(
        root.find("asset"),
        "texture",
        type="skybox",
        builtin="gradient",
        rgb1=".18 .31 .40",
        rgb2=".72 .80 .84",
        width="256",
        height="1536",
    )
    world = root.find("worldbody")
    _arm(root, world.find("body[@name='base']"))
    _counter(world, "kitchen_top", KITCHEN)
    _counter(world, "delivery_top", DEST)
    _object(world, "mug" if scene == "blocked" else scene)


def initialize(sim):
    """Set initial joints before the first simulation step. Never set the mug pose."""
    for name, angle in zip(NAMES + list(PADS), HOME + [OPEN, OPEN], strict=True):
        sim.data.joint(name).qpos[0] = angle
        sim.data.actuator(name + "_motor").ctrl[0] = angle


class ManipulatorBase(MujocoBase):
    """Only the wheel and arm actuators change after reset."""

    setpoints: np.ndarray | None = None

    def step(self, command):
        if self.setpoints is None:
            return super().step(command)
        if command.linear or command.angular:
            raise ValueError("Chassis must be stationary during manipulation")
        self.data.ctrl[:2] = 0
        for target in self.setpoints:
            self.data.ctrl[2:] = target
            self._mj.mj_step(self.model, self.data)
        self.setpoints = None
        return self.observe()


def build_sim(home: Apartment, scene: str) -> ManipulatorBase:
    return ManipulatorBase(
        home,
        home.room("living_room").center,
        obstacles=((12, 3),) if scene == "blocked" else (),
        markers=((14, 6), (4, 5)),
        setup_scene=lambda root: setup(root, scene),
        initialize=initialize,
    )
