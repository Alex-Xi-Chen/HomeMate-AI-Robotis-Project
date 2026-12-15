"""Geometry, mounting interfaces and quasi-static load paths. Units: N, mm, kg."""

from dataclasses import dataclass

import numpy as np

from ..cad.assembly import L
from ..cad.revb.arm import AXES, LOC
from ..cad.revb.base import TOWER
from ..cad.revb.common import AL, Part
from ..cad.revb.loads import CASE, PAYLOAD, G, grip_case, level
from ..cad.revb.model import robot

# Isotropic engineering assumptions for the release, not lot-specific coupon data.
MATERIALS = {AL: (71_700.0, 0.33), "6061-T6": (68_900.0, 0.33)}
# Coarsest characteristic size. Two refinements reduce the target edge length.
SIZES = {"B04": 10, "L01": 7, "L02": 8, "L03": 7, "L04": 6, "L05": 5, "G11": 4}
LEVELS = {"coarse": (1.0, 10), "medium": (0.72, 14), "fine": (0.5, 20), "extra": (0.36, 24)}
REFINE = {"L01", "L04"}
FACTOR = 1.30


def transform(loc):
    tr = loc.wrapped.Transformation()
    matrix = np.array([[tr.Value(i, j) for j in range(1, 5)] for i in range(1, 4)])
    return matrix[:, :3], matrix[:, 3]


@dataclass(frozen=True)
class Bores:
    """A set of parallel cylindrical bolt holes, expressed in the part frame."""

    pose: L
    centers: list
    radius: float

    def triangles(self, xyz):
        rotation, origin = transform(self.pose)
        xy = ((xyz - origin) @ rotation)[..., :2]
        selection = np.zeros(len(xyz), bool)
        for center in self.centers:
            near = np.abs(np.linalg.norm(xy - center, axis=2) - self.radius) < 1e-5
            match = near.all(axis=1)
            if not match.any() or np.any(selection & match):
                raise ValueError(f"Missing or duplicate bore at {center}, radius {self.radius}")
            selection |= match
        return selection


@dataclass(frozen=True)
class Pad:
    """Flat portion of the right finger touching the silicone backing."""

    def triangles(self, xyz):
        middle = xyz.mean(axis=1)
        return (np.abs(xyz[:, :, 0] - 2) < 1e-6).all(axis=1) & (
            (np.abs(middle[:, 1]) <= 15) & (np.abs(middle[:, 2] + 159) <= 24)
        )


def interfaces(code):
    """Proximal constraint, then distal load patch. Locations follow arm.links()."""
    if code == "G11":
        return Bores(L(), [(x, y) for x in (4, 10.5) for y in (2, 17.5)], 1.7), Pad()
    index = 0 if code == "B04" else int(code[-1])
    if index == 0:
        support = Bores(L(), TOWER, 2.5)
    else:
        joint = f"J{index}"
        mounting = L(0, 0, -92) if index == 1 else LOC[joint]
        support = Bores(mounting, AXES[joint].out, 2.75 if index == 1 else 2.25)
    joint = f"J{index + 1}"
    motor = AXES[joint]
    offset = {2: 340, 3: 320}.get(index, 0)
    radius = 1.7 if motor.bha else motor.fix_d / 2
    return support, Bores(L(offset, 0, 0) * LOC[joint], motor.fix, radius)


@dataclass
class Load:
    name: str
    # Gravity on the part itself, external force and its application point in the CAD frame.
    body: np.ndarray
    force: np.ndarray
    point: np.ndarray
    carried_kg: float


@dataclass
class Component:
    part: Part
    loads: list[Load]


def components(codes):
    result = {}
    for name, angles in CASE.items():
        filled = name != "HOME"
        parts = robot(angles, 84, True) if filled else robot(angles)
        # Each manufactured link is upstream of the motor bolted to its distal flange.
        # Include that entire motor and its mounting screws, exclude the link itself.
        masses = [(p, p.mass, np.array(p.placed.Center().toTuple())) for p in parts if level(p)]
        for code in codes:
            part = next(p for p in parts if p.code == code)
            current = result.setdefault(code, Component(part, []))
            if code == "G11":
                if name != "LIFT":
                    continue
                # +X is the reaction from the cup on the right pad. The load acts at
                # the cup side of the 2 mm pad. Its weight is included at this point.
                pad = next(p for p in parts if p.code == "G12")
                for label, acceleration in (("HOLD", 0), ("RAISE", 1.0)):
                    vertical = np.array([0, 0, -G - acceleration])
                    contact = np.array([grip_case()["N"], 0, 0]) + vertical * (PAYLOAD / 2 + pad.mass)
                    current.loads.append(
                        Load(
                            label,
                            vertical * part.mass,
                            contact,
                            np.array([0.0, 0.0, -159.0]),
                            PAYLOAD / 2 + pad.mass,
                        )
                    )
                continue
            index = 1 if code == "B04" else int(code[-1]) + 1
            downstream = [
                (m, xyz)
                for p, m, xyz in masses
                if level(p) >= index
                and p is not part
                and p.group != f"J{index - 1}O"
                and not (p.group == f"J{index - 1}" and p.code.endswith("F"))
            ]
            kg = sum(m for m, _ in downstream)
            center = sum(m * xyz for m, xyz in downstream) / kg
            rotation, origin = transform(part.loc)
            gravity = rotation.T @ np.array([0, 0, -G * FACTOR])
            current.loads.append(
                Load(name, part.mass * gravity, kg * gravity, rotation.T @ (center - origin), kg)
            )
    return result
