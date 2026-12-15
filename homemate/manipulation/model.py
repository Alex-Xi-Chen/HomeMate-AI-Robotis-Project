"""Shared arm geometry in metres, relative to the differential drive's body frame."""

from __future__ import annotations

import math
from xml.etree import ElementTree as ET

SHOULDER = 0.324
UPPER, FORE = 0.34, 0.32
TOOL = 0.152
JOINTS = (
    ("pan", "turret", (0, 0, SHOULDER), (0, 0, 1), -3.10, 3.10),
    ("shoulder", "upper", (0, 0, 0), (0, 1, 0), -2.75, 0.55),
    ("elbow", "forearm", (UPPER, 0, 0), (0, 1, 0), 0.05, 2.8),
    ("roll", "roll_link", (FORE, 0, 0), (1, 0, 0), -2.2, 2.2),
    ("pitch", "pitch_link", (0, 0, 0), (0, 1, 0), -2.1, 2.1),
    ("wrist", "hand", (0, 0, 0), (0, 0, 1), -3.1, 3.1),
)
NAMES = [joint[0] for joint in JOINTS]


def vector(values) -> str:
    return " ".join(map(str, values))


def vertical_seed(x: float, y: float, z: float, yaw: float):
    """Elbow-up seed for KDL, and the reset posture. z refers to the pad centre."""
    r = math.hypot(x, y)
    h = z + TOOL - SHOULDER
    cosine = (r * r + h * h - UPPER**2 - FORE**2) / (2 * UPPER * FORE)
    if not -1 <= cosine <= 1:
        raise ValueError("Grip target outside the arm workspace")
    q1 = math.atan2(y, x)
    q3 = math.acos(cosine)
    q2 = -math.atan2(h, r) - math.atan2(FORE * math.sin(q3), UPPER + FORE * math.cos(q3))
    return [q1, q2, q3, 0.0, -q2 - q3, math.remainder(yaw - q1, math.tau)]


HOME = vertical_seed(0.204, 0, 0.53, 0.0)


def urdf() -> str:
    """Use a conservative swept envelope for the two moving pads in planning."""
    robot = ET.Element("robot", name="homemate")

    def link(name, offset, size):
        node = ET.SubElement(robot, "link", name=name)
        if size:
            for tag in ("collision", "visual"):
                shape = ET.SubElement(node, tag)
                ET.SubElement(shape, "origin", xyz=vector(offset))
                ET.SubElement(ET.SubElement(shape, "geometry"), "box", size=vector(size))

    link("base", (0, 0, 0.12), (0.134, 0.134, 0.31))
    boxes = {
        "upper": ((UPPER / 2, 0, 0), (UPPER, 0.065, 0.065)),
        "forearm": ((FORE / 2, 0, 0), (FORE, 0.058, 0.058)),
        "hand": ((0, 0, -0.094), (0.17, 0.085, 0.18)),
    }
    parent = "base"
    for name, child, pos, axis, lo, hi in JOINTS:
        link(child, *boxes.get(child, (None, None)))
        joint = ET.SubElement(robot, "joint", name=name, type="revolute")
        ET.SubElement(joint, "parent", link=parent)
        ET.SubElement(joint, "child", link=child)
        ET.SubElement(joint, "origin", xyz=vector(pos))
        ET.SubElement(joint, "axis", xyz=vector(axis))
        ET.SubElement(joint, "limit", lower=str(lo), upper=str(hi), effort="30", velocity="1.6")
        parent = child
    link("grasp", None, None)
    fixed = ET.SubElement(robot, "joint", name="tool", type="fixed")
    ET.SubElement(fixed, "parent", link="hand")
    ET.SubElement(fixed, "child", link="grasp")
    ET.SubElement(fixed, "origin", xyz=vector((0, 0, -TOOL)))
    return ET.tostring(robot, encoding="unicode")


SRDF = """<robot name="homemate">
  <group name="arm"><chain base_link="base" tip_link="grasp"/></group>
  <disable_collisions link1="base" link2="upper" reason="Adjacent"/>
  <disable_collisions link1="upper" link2="forearm" reason="Adjacent"/>
  <disable_collisions link1="forearm" link2="hand" reason="Adjacent"/>
</robot>"""
