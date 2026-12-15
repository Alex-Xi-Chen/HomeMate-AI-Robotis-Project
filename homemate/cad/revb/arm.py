"""Six intersecting axes with external mounting interfaces from HD data.

Local Z points out of the actuator. Output datum is z=0. The group of coloured
envelopes for each sealed servo is ordered and weighed as one purchased unit.
"""

from dataclasses import dataclass
from functools import lru_cache

from ..assembly import DARK, SHELL, L, box, cyl, frames
from .common import (
    BLUE,
    BOUGHT,
    STEEL,
    bolts,
    holes,
    orient,
    part,
    pcd,
    placed,
    ring,
    shift,
    union,
)


@dataclass(frozen=True)
class Drive:
    series: str
    mass: float
    stroke: float  # face to rear
    dia: float  # housing pilot
    bore: float
    face: float  # output pilot
    step: float  # front mounting face inset
    flange: float
    fix_pcd: float
    fix_d: int
    out_pcd: float
    out_d: int
    out_depth: float
    stall: float
    peak: float
    current: float
    peak_current: float
    dynamic: int
    static: int
    permissible: float
    axial: float
    radial: float
    offset: float

    @property
    def bha(self):
        return self.series.startswith("BHA")

    @property
    def fix(self):
        return pcd(self.fix_pcd, 12 if self.bha else 4, 0 if self.bha else 45)

    @property
    def out(self):
        return pcd(self.out_pcd, 12 if self.bha else 6, 0 if self.bha else 30)


# Harmonic Drive Mechatronics EN 1053524, tables 1.2.7 / 1.2.11,
# 1.5.6 / 1.5.10. Optional BHA holding brake selected.
B17 = Drive(
    "BHA-17A-100-DB-LA-SZB-B-1",
    2.8,
    142.2,
    88,
    18,
    59,
    5,
    13.5,
    80,
    3,
    52,
    4,
    8,
    51,
    70,
    9.8,
    15.3,
    10700,
    14800,
    114,
    2286,
    1532,
    13.6,
)
F14 = Drive(
    "FHA-14C-100-D200-E",
    1.2,
    66,
    74,
    13.5,
    52.5,
    18.5,
    15,
    88,
    5,
    44,
    5,
    7,
    6.8,
    28,
    4.4,
    12.3,
    7400,
    12800,
    75,
    500,
    5357,
    14,
)
F11 = Drive(
    "FHA-11C-100-D200-E",
    0.6,
    56,
    59,
    8,
    41,
    13.5,
    12,
    70,
    4,
    33,
    4,
    5,
    4.2,
    11,
    2.8,
    5.6,
    6500,
    9900,
    40,
    300,
    2857,
    14,
)
F08 = Drive(
    "FHA-8C-100-D200-E",
    0.4,
    48.5,
    49,
    6.2,
    33.5,
    13,
    10,
    58,
    3,
    25.5,
    3,
    5,
    2,
    4.8,
    1.3,
    2.4,
    5800,
    8000,
    15,
    200,
    1163,
    12.9,
)
AXES = {"J1": F14, "J2": B17, "J3": B17, "J4": F11, "J5": F11, "J6": F08}
# Relative to shoulder/elbow/wrist intersection. J2,J5 have inverted local Z.
LOC = {
    "J1": L(0, 0, 302),
    "J2": L(0, -9, 0, rx=90),
    "J3": L(0, -13, 0, rx=-90),
    "J4": L(-100, 0, 0, ry=90),
    "J5": L(0, 44, 0, rx=90),
    "J6": L(0, 0, -38, rx=180),
}


@lru_cache(None)
def cartridge(m):
    # Only exterior surfaces/interfaces, not invented internals of the purchased gear.
    z = -m.step - m.flange
    radius = m.dia / 2
    face_z = -5 if m.bha else -3 if m is F08 else -3.5
    gear = ring(radius, m.bore / 2, z, face_z)
    if m.bha:
        gear = holes(gear, m.fix, 1.5, -13, -4)
        gear = holes(gear, pcd(80, 12, 10), 1.7, z - 1, -4)
        motor = ring(47.5, m.bore / 2, -m.stroke, z)
    else:
        side = {F14: 75, F11: 60, F08: 50}[m]
        square = box(side, side, m.flange, z=z + m.flange / 2, radius=4, edges="|Z")
        square = square.intersect(cyl({F14: 50, F11: 40, F08: 33}[m], z - 1, -m.step + 1))
        gear = union(gear, square.cut(cyl(m.bore / 2, z - 1, -m.step + 1)))
        gear = holes(gear, m.fix, {F14: 2.75, F11: 2.25, F08: 1.7}[m], z - 1, -m.step + 1)
        motor = ring(radius, m.bore / 2, -m.stroke, z)
    face = holes(ring(m.face / 2, m.bore / 2, -m.out_depth, 0), m.out, m.out_d / 2, -m.out_depth - 0.1, 0.1)
    gear = gear.cut(cyl(m.face / 2, -m.out_depth, 0.1))
    return (motor, gear, face)


def actuator(j):
    m = AXES[j]
    motor, gear, face = cartridge(m)
    typ = {F14: "14", F11: "11", F08: "08", B17: "17"}[m]
    kind = "CSG-2A" if m.bha else "HFUC-2A"
    # Mass booked as an aggregate in the purchasing BOM and sizing calculation.
    return [
        part(j, "D" + typ + k, n, solid, c, BOUGHT, 1000 * m.mass * frac, note=m.series)
        for k, n, solid, c, frac in (
            ("M", "永磁伺服及反馈外形", motor, DARK, 0.56),
            ("G", kind + " 谐波减速及交叉滚子轴承总成", gear, BLUE, 0.39),
            ("F", "输出盘", face, STEEL, 0.05),
        )
    ]


def fha_mount(m, t):
    # Front spigot recess, screws enter from rear. Machined and tapped mount.
    z = -m.step
    radius = {F14: 53, F11: 43, F08: 35}[m]
    mount = ring(radius, m.dia / 2 + 0.02, z, z + t)
    return holes(mount, m.fix, m.fix_d / 2, z - 0.1, z + t + 0.1)


def fixed_hardware(j):
    m = AXES[j]
    if m.bha:
        return list(bolts(j + "S", m.fix, 3, 10, 0, 5, 8, "BHA M3", grade="12.9"))
    # Captive flange screw heads clear the motor barrel.
    t, length = {F14: (8, 22), F11: (7, 18), F08: (6, 15)}[m]
    return list(
        bolts(
            j + "S", m.fix, m.fix_d, length, m.step + m.flange, m.flange, t, "安装环", L(rx=180), grade="12.9"
        )
    )


def output_hardware(j):
    m = AXES[j]
    t, length = {B17: (12, 18), F14: (10, 16), F11: (6, 10), F08: (6, 10)}[m]
    return list(bolts(j + "O", m.out, m.out_d, length, t, t, m.out_depth, m.series, grade="12.9"))


def output(m, r, t):
    return holes(
        ring(r, m.bore / 2 + 1, 0, t), m.out, {B17: 2.25, F14: 2.75, F11: 2.25, F08: 1.7}[m], -1, t + 1
    )


def bha_mount():
    # Steel pilot is located by the stationary Ø88, not by the rotating output.
    return holes(ring(51, 30, 0, 8), B17.fix, 1.7, -1, 9).cut(cyl(44.02, -1, 3))


def link_plate(length):
    # Local XY is the plane of motion, thickness along Z. Both attachment
    # patterns are machined from a single blank. The arm webs sit on opposite
    # sides of the J3 interface, with 4 mm relief at each moving flange.
    plate = union(cyl(35, 4, 12), cyl(29.5, 0, 4), box(length, 48, 8, x=length / 2, z=8))
    plate = holes(plate, B17.out, 2.25, -1, 13).cut(cyl(11, -1, 14))
    if length == 340:
        # At J3 the housing points away from the link's front side.
        plate = union(plate, cyl(51, 4, 12, length, 0))
        plate = plate.cut(cyl(30, 3, 13, length, 0), cyl(44.02, 9, 13, length, 0))
        plate = holes(plate, [(x + length, y) for x, y in B17.fix], 1.7, 3, 14)
    return plate


@lru_cache(None)
def links():
    L2, L3, L4, L5, L6 = (LOC[f"J{k}"] for k in range(2, 7))
    # J1 tower and J2 clevis. Datum is the J2 axis, 394 mm above ground.
    foot = output(F14, 47, 10)
    # Leave the axial driver paths to the six PCD44 screws clear.
    foot = union(foot, box(64, 18, 10, y=32, z=5))
    foot = holes(foot, F14.out, 2.75, -1, 11)
    yoke = union(
        shift(foot, z=-92),
        box(64, 10, 30, y=34, z=-67),
        box(64, 48, 8, y=15, z=-56),
        box(64, 8, 23, y=-5, z=-43.5),
        orient(bha_mount(), L(0, -1, 0, rx=90)),
    )
    # Restore the counterbore at the web intersection.
    yoke = yoke.cut(orient(cyl(44.02, -2, 3), L(0, -1, 0, rx=90)))
    yoke = holes_local(yoke, B17.fix, 1.7, -1, 9, L(0, -1, 0, rx=90))
    upper = orient(link_plate(340), L2)
    # The forearm steps around the J4 motor barrel.
    fore = union(
        orient(link_plate(151), L3),
        box(12, 43, 48, x=147, y=-22.5),
        box(66, 8, 48, x=180, y=-40),
        orient(fha_mount(F11, 7), L(320, 0, 0) * L4),
    )
    fore = relieve(fore, L(320, 0, 0) * L4, F11, 7)
    # Output bridge J4 -> J5. The mounting annulus stays behind the output face.
    w4 = union(
        orient(output(F11, 29, 6), L4),
        box(6, 45, 36, x=-97, y=38.5),
        box(100, 7, 36, x=-50, y=54),
        orient(fha_mount(F11, 7), L5),
    )
    w4 = holes_local(w4, F11.out, 2.25, -1, 7, L4)
    w4 = relieve(w4, L5, F11, 7)
    w5 = union(
        orient(output(F11, 29, 6), L5),
        box(38, 6, 26, y=41, z=-18),
        box(38, 24, 6, y=32, z=-28),
        orient(fha_mount(F08, 6), L6),
    )
    w5 = holes_local(w5, F11.out, 2.25, -1, 7, L5)
    w5 = relieve(w5, L6, F08, 6)
    return (yoke, upper, fore, w4, w5)


def holes_local(s, pts, r, a, b, loc):
    return s.cut(*(orient(cyl(r, a, b, x, y), loc) for x, y in pts))


def relieve(s, loc, m, t):
    # Do not let joining webs close a register or bolt passage.
    s = s.cut(orient(cyl(m.dia / 2 + 0.02, -m.step - 1, -m.step + t + 1), loc))
    return holes_local(s, m.fix, m.fix_d / 2, -m.step - 1, -m.step + t + 1, loc)


def arm(angles):
    f = frames(angles)
    poses = [L(), f["pan"], f["shoulder"] * L(340, 0, 0), f["elbow"] * L(320, 0, 0), f["roll"], f["pitch"]]
    out = []
    for j, base in zip(AXES, poses, strict=True):
        motor, gear, face = actuator(j)
        out.extend(placed([motor, gear] + fixed_hardware(j), base * LOC[j]))
        # Rotate the bolted output with the child link.
        frame = {
            "J1": L(0, 0, -394) * f["pan"],
            "J2": f["shoulder"],
            "J3": f["elbow"],
            "J4": f["roll"],
            "J5": f["pitch"],
            "J6": f["wrist"],
        }[j]
        # The output bolt pattern is placed on the moving flange. Only
        # its axisymmetric register is common to the stationary housing.
        out.extend(placed([face] + output_hardware(j), frame * LOC[j]))
    for j, solid, loc, name in zip(
        ("J2", "J3", "J4", "J5", "J6"),
        links(),
        poses[1:],
        ("肩座", "大臂", "前臂", "滚转桥", "俯仰桥"),
        strict=True,
    ):
        if j == "J4":
            loc = f["elbow"]
        if j == "J3":
            loc = f["shoulder"]
        out.append(part(j, "L0" + str(int(j[1]) - 1), name, solid, SHELL, loc=loc))
    return out
