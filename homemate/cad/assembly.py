"""Exterior design study. Body coordinates follow MuJoCo, with the floor at Z=0.

Each part has a local solid and a rigid placement. The two poses reuse exactly
the same robot parts. The filled cup is a separate, optional reference.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import atan2, cos, degrees, radians, sin

import cadquery as cq

from ..control.mujoco_base import TRACK, WHEEL_RADIUS
from ..manipulation.model import FORE, HOME, JOINTS, TOOL, UPPER, vertical_seed
from ..manipulation.scene import CUP_H, OPEN, RADIUS

MM = 1000
AXLE = MM * WHEEL_RADIUS
HALF_TRACK = MM * TRACK / 2
SHELL, DARK, TEAL = "#E4EDF2", "#203248", "#099F99"
RUBBER, ALLOY, LIGHT = "#26313C", "#96AFBC", "#45F2DE"
LIFT = vertical_seed(0.510, 0.044, 0.505, atan2(0.044, 0.510))
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
L = cq.Location


@dataclass(frozen=True)
class Item:
    code: str
    label: str
    color: str
    solid: cq.Solid
    loc: L

    @property
    def placed(self):
        return self.solid.moved(self.loc)


def frames(angles):
    """Chain the same parent-to-child joint transforms as MoveIt."""
    loc = L(0, 0, AXLE)
    result = {}
    for (name, _, offset, axis, lo, hi), angle in zip(JOINTS, angles, strict=True):
        if not lo <= angle <= hi:
            raise ValueError(f"Joint {name} outside its limits")
        loc *= L(tuple(MM * t for t in offset), axis, degrees(angle))
        result[name] = loc
    result["tcp"] = loc * L(0, 0, -MM * TOOL)
    return result


def cyl(r, low, high, x=0, y=0):
    return cq.Solid.makeCylinder(r, high - low, (x, y, low))


def ball(radius, xyz=(0, 0, 0)):
    return cq.Solid.makeSphere(radius, xyz, angleDegrees1=-90)


def box(dx, dy, dz, x=0, y=0, z=0, radius=0, edges=None):
    wp = cq.Workplane().box(dx, dy, dz)
    if radius:
        wp = wp.edges(edges).fillet(radius)
    return wp.val().translate((x, y, z))


def axial(r, a, b):
    return cq.Solid.makeCylinder(r, b - a, (a, 0, 0), X)


def drum(r, half, x=0):
    return cq.Solid.makeCylinder(r, half * 2, (x, -half, 0), Y)


def rim_holes(solid, orbit, r, n, z):
    # Cosmetic recesses only, without any implied thread or fit.
    for i in range(n):
        a = radians(360 * i / n)
        solid = solid.cut(cyl(r, z, z + 8, orbit * cos(a), orbit * sin(a)))
    return solid


def rounded_disk(r, z1, z2, fillet):
    return cq.Workplane(origin=(0, 0, z1)).circle(r).extrude(z2 - z1).edges().fillet(fillet).val()


@lru_cache(maxsize=1)
def chassis():
    parts = []

    def add(*args):
        parts.append(Item(*args))

    # Wheel wells are flat through the belt and rounded over the tyre.
    def well(s):
        for side in (1, -1):
            s = s.cut(box(180, 60, 200, y=162 * side, z=44))
        return s

    add("B01_Tray", "底盘下托", SHELL, well(rounded_disk(140, 58, 72, 3)), L())
    add("B02_Bumper", "环形防撞带", TEAL, well(rounded_disk(143, 72, 108, 3)), L())
    add("B03_Waist", "中框", SHELL, well(cyl(140, 108, 121)), L())
    shell = well(rounded_disk(142, 121, 177, 3))
    for s in (1, -1):
        pos = (138, s * 42, 149)
        shell = shell.cut(ball(12, pos))
        add("B05_Lamp", "前向指示灯", LIGHT, ball(12), L(pos))
    add("B04_Sensor", "传感器罩", DARK, shell, L())
    deck = rounded_disk(140, 177, 188, 2)
    handle = drum(8, 24).fuse(ball(8, (0, -24, 0)), ball(8, (0, 24, 0))).clean()
    add("B06_Deck", "底盘上盖", SHELL, deck.cut(handle.translate((103, 0, 189))), L())
    add("B07_Strip", "顶部指示条", TEAL, handle, L(103, 0, 189))

    tyre = rounded_disk(AXLE, -19, 19, 4).cut(cyl(44, -20, 20))
    for d in (-6, 6):
        tyre = tyre.cut(cyl(AXLE + 1, d - 1.2, d + 1.2).cut(cyl(AXLE - 2, d - 2, d + 2)))
    hub = cyl(44, -20, 20).cut(cyl(28, 16, 25))
    hub = rim_holes(hub, 35, 3.5, 8, 15)
    cover = rounded_disk(28, 16, 20, 1).cut(cyl(10, 19, 23))
    socket = cyl(24, 25, 58).cut(ball(20, (0, 0, 20.5)))
    for s in (1, -1):
        loc = L((0, s * HALF_TRACK, AXLE), X, -90 * s)
        add("W01_Tyre", "驱动轮胎", RUBBER, tyre, loc)
        add("W02_Rim", "驱动轮毂", TEAL, hub, loc)
        add("W03_Cap", "轮毂盖", ALLOY, cover, loc)
        add("W04_Shaft", "轮轴接口", DARK, cyl(7, 132 - HALF_TRACK, -20), loc)
        add("W05_Ball", "辅助支承球", ALLOY, ball(20), L(115 * s, 0, 20.5))
        add("W06_Cup", "球座", DARK, socket, L(s * 115, 0, 0))

    # Merge the overlapping turntable and scanner silhouettes at the pedestal.
    foot = cyl(63, 188, 218, -25).fuse(cyl(50, 188, 218)).clean().cut(cyl(49, 198, 219))
    add("B08_Plinth", "立柱基座", DARK, foot, L())
    add("B09_Column", "回转立柱", DARK, cyl(49, 198, 319), L())
    add("B10_Yaw", "回转环", TEAL, rounded_disk(51, 319, 341, 2), L())

    mast = L(95, 96, 0)
    add("C01_Mast", "相机支杆", DARK, cyl(9, 188, 414), mast)
    add("C02_Foot", "支杆底座", ALLOY, cyl(14, 188, 202).cut(cyl(9, 186, 204)), mast)
    cam = L(95, 96, 434)
    add("C03_Camera", "RGB 相机外壳", TEAL, box(48, 68, 40, radius=6), cam)
    add("C04_Bezel", "镜头座", DARK, axial(15, 24, 31).cut(axial(11, 29, 32)), cam)
    add("C05_Lens", "镜片", LIGHT, axial(11, 29, 31), cam)
    return parts


def segment(length, radius, front, back, end_tool=False):
    # Necks leave room around the shared elbow. The wrist tapers earlier
    # to clear the rear step in the gripper body in the lifting pose.
    end = length - (107 if end_tool else 54)
    main = axial(radius, 54, end)
    main = main.fillet(3, main.Edges())
    start = axial(front, 0, 54).cut(drum(39, 50))
    finish = axial(back, end, length)
    if end_tool:
        finish = finish.cut(ball(32, (length, 0, 0)))
    else:
        finish = finish.cut(drum(39, 50, length))
    return main.fuse(start, finish).clean()


@lru_cache(maxsize=1)
def arm_parts():
    hub = drum(39, 37).cut(drum(28, 2).translate((0, 38, 0)), drum(28, 2).translate((0, -38, 0)))
    cap = rim_holes(cyl(28, 36, 40), 21, 2, 6, 38).cut(cyl(10, 39, 42))
    yoke = box(72, 66, 53, z=-26.5, radius=8, edges="|Z").cut(drum(39, 50))
    upper = segment(MM * UPPER, 28, 22, 22)
    fore = segment(MM * FORE, 24, 20, 18, end_tool=True)
    wrist = ball(32).intersect(box(80, 56, 60, z=10))
    palm = (
        box(164, 54, 17, z=-45.5, radius=5, edges="|Z")
        .fuse(box(100, 54, 17, x=32, z=-28.5, radius=5, edges="|Z"))
        .clean()
    )
    # Model each gripping shoe once in local coordinates; its mate is rotated.
    guard = box(6, 36, 94, x=18, z=-103, radius=2)
    for h in (-67, -139):
        guard = guard.cut(axial(3, 19, 24).translate((0, 0, h)))
    pad = box(18, 44, 130, x=9, z=-119, radius=2).cut(guard)
    return yoke, hub, cap, upper, fore, wrist, palm, pad, guard


def robot(angles=HOME, gap=2 * MM * OPEN, cup=False):
    if not 52 <= gap <= 132 or (cup and abs(gap - 2 * MM * RADIUS) > 1e-6):
        raise ValueError("Inconsistent jaw opening")
    f = frames(angles)
    yoke, hub, cap, upper, fore, wrist, palm, pad, guard = arm_parts()
    parts = chassis().copy()

    def add(*args):
        parts.append(Item(*args))

    add("A01_Yoke", "肩部支座", DARK, yoke, f["pan"])
    for joint in ("shoulder", "elbow"):
        loc = f[joint]
        add("A02_Drum", "俯仰关节筒", DARK, hub, loc)
        for s in (1, -1):
            add("A03_Cap", "关节端盖", TEAL, cap, loc * L(rx=-90 * s))
    add("A04_Upper", "大臂", SHELL, upper, f["shoulder"])
    add("A05_Fore", "前臂", SHELL, fore, f["elbow"])
    loc = f["wrist"]
    add("A06_Wrist", "三轴腕部外罩", DARK, wrist, loc)
    for s in (1, -1):
        add("A07_Badge", "腕部侧盖", TEAL, rounded_disk(14, 28, 31, 1), loc * L(rx=-90 * s))
    add("G01_Palm", "平行夹爪掌座", TEAL, palm, loc)
    for s in (1, -1):
        slide = loc * L(s * gap / 2, 0, 0, rz=90 - 90 * s)
        add("G02_Jaw", "夹指接触块", DARK, pad, slide)
        add("G03_Guard", "夹指外护板", SHELL, guard, slide)
    if cup:
        h, r = MM * CUP_H, MM * RADIUS
        vessel = cyl(r, -h, h).cut(cyl(r - 4, -h + 5, h + 1))
        add("R01_Mug", "参考杯", "#F7F3EB", vessel, f["tcp"])
        add("R02_Fill", "参考液面", "#794529", cyl(r - 4, -h + 5, h - 10), f["tcp"])
    return parts
