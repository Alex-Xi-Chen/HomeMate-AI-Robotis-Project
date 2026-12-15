"""Opposed screw-driven slides with independent encoder motors."""

from functools import lru_cache

from ..assembly import ALLOY, DARK, SHELL, TEAL, L, box, cyl
from .arm import F08, output
from .base import flat_shaft
from .common import (
    AL,
    BLACK,
    BOUGHT,
    BRONZE,
    SS,
    STEEL,
    bolts,
    holes,
    orient,
    part,
    pcd,
    placed,
    ring,
    union,
)

FIX = pcd(56, 4, 45)
JOURNAL = 10.5
HEIGHT = -61
RODS = (-23.5, 23.5)


def axis(x, y=JOURNAL, z=HEIGHT):
    return L(x, y, z, ry=90)


def bore(s, r, x0, x1, y=JOURNAL, z=HEIGHT):
    return s.cut(orient(cyl(r, x0, x1), axis(0, y, z)))


@lru_cache(None)
def motor():
    out = []

    def add(code, n, s, c, material, g=0, note=""):
        out.append(part("G", code, n, s, c, material, g, note=note))

    add(
        "G03",
        "HPCB 12V 电机及背插编码器",
        box(23.5, 13.6, 13, -32.75, JOURNAL, HEIGHT),
        DARK,
        BOUGHT,
        8,
        "Pololu 5218",
    )
    gear = box(9, 12, 10, -16.5, JOURNAL, HEIGHT)
    boss = union(cyl(2, 0, 0.7), flat_shaft(1.5, 0.7, 10, 1))
    gear = union(gear, orient(boss, axis(-12)))
    for y in (6, 15):
        gear = bore(gear, 0.8, -13.15, -11.8, y)
    add("G04", "150.58 比 1 微型减速箱与 D 轴", gear, BRONZE, BOUGHT, 5, "随 5218 供货")
    out.extend(
        bolts("GM", [(0, -4.5), (0, 4.5)], 1.6, 2.5, 0, 1.5, 1.15, "微型电机", axis(-10.5), grade="A2-70")
    )
    # Drive sleeve bonds to a separate journal. Its D socket floats axially.
    sleeve = cyl(4.5, -8.5, 5).cut(flat_shaft(1.56, -9, -1.4, 1.06), cyl(2.515, -0.5, 6))
    add("G05", "D 孔驱动套", orient(sleeve, axis(0)), STEEL, SS)
    lead = union(cyl(2.5, 0, 14), cyl(3.5, 14, 16), cyl(3, 16, 80))
    add("G06", "Tr6×1 右旋丝杠", orient(lead, axis(0)), ALLOY, SS, note="螺纹用大径表示")
    for x in (5, 10):
        out.append(
            part(
                "G",
                "G07",
                "MR125 轴承",
                ring(6, 2.5, 0, 4),
                BLACK,
                BOUGHT,
                2,
                axis(x),
                "5×12×4 / 轴向许用≥60 N",
            )
        )
    add("G08", "微轴承内隔圈", orient(ring(3.5, 2.52, 9, 10), axis(0)), STEEL, SS)
    return out


@lru_cache(None)
def frame():
    adapter = holes(output(F08, 33, 6), FIX, 1.5, -1, 7)
    items = [part("G", "G01", "换接盘", adapter, TEAL, loc=L(0, 0, -38, rx=180))]
    plate = holes(box(174, 60, 6, z=-47, radius=3, edges="|Z"), FIX, 1.7, -51, -43)
    plate = holes(plate, F08.out, 3, -47.3, -43)
    items.extend(bolts("GP", FIX, 3, 10, 50, 6, 6, "G01", L(rx=180)))
    wall = bore(box(1.5, 15, 18, -11.25, JOURNAL, -59), 2.1, -13, -10)
    for y in (6, 15):
        wall = bore(wall, 0.9, -13, -10, y)
    block = bore(box(9, 15, 19, 9.5, JOURNAL, -59.5), 4, 4, 15)
    block = bore(bore(block, 6, 4, 9), 6, 10, 15)
    # Pass the lead screw and the bearing tool through the end cheek.
    end = bore(box(6, 60, 21, 84, 0, -60.5), 6.5, 80, 88)
    for y in RODS:
        end = bore(end, 3, 80, 88, y)
    for s in (1, -1):
        rot = L(rz=(1 - s) * 90)
        plate = union(plate, orient(wall, rot), orient(block, rot), orient(end, rot))
        items.extend(placed(motor(), rot))
    items.append(part("G", "G02", "双导杆掌座", plate, TEAL, "6061-T6"))
    for y in RODS:
        items.append(part("G", "G09", "淬硬导杆", cyl(3, -87, 87), STEEL, SS, loc=axis(0, y)))
    return items


@lru_cache(None)
def jaw():
    # A relieved moving nut straddles the opposite motor at minimum gap.
    slide = box(14, 56, 19, 7, 0, -61)
    slide = slide.cut(box(16, 17, 17, 7, -10.5, -59.5))
    slide = bore(slide, 3, -1, 15)
    for y in RODS:
        slide = bore(slide, 3.015, -1, 15, y)
    finger = box(12, 32, 113.5, 8, 0, -127.25, radius=2, edges="|Z")
    finger = union(finger, box(12, 45, 4, 8, 0, -72.5)).cut(box(18, 18, 52, 8, 0, -105, radius=4, edges="|X"))
    # Four screws share the tip couple. Reliefs leave access under both rows.
    finger = finger.cut(box(18, 10, 20, 8, 2, -84.5))
    finger = finger.cut(box(18, 8, 20, 8, 18.5, -84.5))
    pattern = [(x, y) for x in (4, 10.5) for y in (2, 17.5)]
    slide = holes(slide, pattern, 1.5, -71, -61)
    finger = holes(finger, pattern, 1.7, -75, -70)
    items = [
        part("G", "G10", "自润滑螺母滑座", slide, BRONZE, "POM", note="Tr6×1 内螺纹，右旋"),
        part("G", "G11", "镂空夹指", finger, SHELL, AL),
        part("G", "G12", "防滑胶垫", box(2, 30, 48, 1, 0, -159), BLACK, "Si"),
    ]
    items.extend(bolts("GJ", [(x, -y) for x, y in pattern], 3, 12, 74.5, 4, 9.5, "G10", L(rx=180)))
    return items


def hand(gap):
    if not 52 <= gap <= 132:
        raise ValueError("Opening outside stroke")
    return frame() + placed(jaw(), L(gap / 2, 0, 0)) + placed(jaw(), L(-gap / 2, 0, 0, rz=180))
