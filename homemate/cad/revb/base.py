"""Wheel cartridges, structural deck and J1 socket. Local +Z follows a wheel shaft."""

from functools import lru_cache

from ..assembly import (
    ALLOY,
    DARK,
    SHELL,
    TEAL,
    L,
    ball,
    box,
    chassis,
    cyl,
    rounded_disk,
)
from .arm import F14, fha_mount
from .common import (
    AL,
    BLACK,
    BLUE,
    BOUGHT,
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

MOTOR_PATTERN = [(x, y + 7) for x, y in pcd(31, 6)]
CAP_PATTERN = pcd(54, 4, 45)
RIM_PATTERN = pcd(36, 6)
DECK_PATTERN = [(x, z) for x in (-18, 18) for z in (86.75, 108, 122)]
FEET = [(x, y) for x in (-171, 171) for y in (-171, 171)]
TOWER = pcd(144, 8, 22.5)


def flat_shaft(r, z1, z2, limit):
    return cyl(r, z1, z2).cut(box(r * 4, 10, z2 - z1 + 2, y=limit + 5, z=(z1 + z2) / 2))


@lru_cache(None)
def spindle():
    # Fixed end at the wheel, floating rear outer ring. Nominal geometry,
    # actual ISO 286 deviations are specified in the inspection plan.
    body = union(cyl(6, 94, 130), cyl(8, 130, 134), cyl(23, 134, 140), cyl(12, 140, 143))
    body = body.cut(ring(7, 5.75, 99.85, 100.95), flat_shaft(3.07, 93, 107, 2.48))
    return holes(body, RIM_PATTERN, 2, 133, 141)


@lru_cache(None)
def carrier():
    # Same setup for the two bearing seats. No split bearing bores.
    s = box(60, 71, 31, y=5.5, z=114.5, radius=4, edges="|Z")
    s = s.cut(cyl(14, 98, 109.3), cyl(11, 108, 123), cyl(14, 122, 131))
    s = holes(s, CAP_PATTERN, 1.5, 122, 131)
    for x, z in DECK_PATTERN:
        if z > 100:
            s = s.cut(orient(cyl(2.5, -12, 1), L(x, 41, z, rx=-90)))
    return s


@lru_cache(None)
def wheel():
    parts = []

    def add(code, name, shape, c, mat=AL, g=0, note=""):
        parts.append(part("W", code, name, shape, c, mat, g, note=note))

    add(
        "W01",
        "37D 电机及编码器",
        union(cyl(17.4, 29.3, 60, 0, 7), cyl(17, 13.9, 29.3, 0, 7)),
        DARK,
        BOUGHT,
        130,
        "Pololu 4694",
    )
    gear = union(cyl(18.4, 60, 84, 0, 7), cyl(6, 84, 90), cyl(3, 90, 94), flat_shaft(3, 94, 106, 2.4))
    add(
        "W02",
        "70 比 1 齿轮箱及 D 轴",
        holes(gear, MOTOR_PATTERN, 1.5, 81, 85),
        BLUE,
        BOUGHT,
        80,
        "随 4694 供货",
    )
    plate = box(52, 57, 5.5, y=12.5, z=86.75).cut(cyl(6.12, 83, 90))
    plate = holes(plate, MOTOR_PATTERN, 1.7, 83, 90)
    for x in (-18, 18):
        plate = plate.cut(orient(cyl(1.5, -9, 1), L(x, 41, 86.75, rx=-90)))
    add("W03", "偏心电机板", plate, ALLOY)
    parts.extend(bolts("WM", MOTOR_PATTERN, 3, 8, 89.5, 5.5, 3, "37D面板"))
    add("W04", "双支承轴承座", carrier(), SHELL, SS)
    add("W05", "车轮法兰轴", spindle(), STEEL, SS)
    for z in (101, 122):
        parts.append(
            part(
                "W",
                "W06",
                "深沟球轴承 6001-2RS",
                ring(14, 6, 0, 8),
                DARK,
                BOUGHT,
                22,
                L(0, 0, z),
                "12×28×8 / C≥5.0 kN / C0≥2.3 kN",
            )
        )
    add("W07", "内圈隔套", ring(8, 6.04, 109, 122), ALLOY, SS)
    clip = ring(7.7, 5.75, 99.95, 100.95).cut(box(3, 9, 2, y=7, z=100.45))
    add("W08", "轴用挡圈 12×1", clip, BLACK, "C75", note="简化开口外形")
    cap = holes(ring(24, 8.75, 130, 133).fuse(ring(31, 23, 130, 133)).clean(), CAP_PATTERN, 1.7, 129, 134)
    cap = cap.cut(cyl(14.2, 129.9, 130.03))
    add("W09", "定位端轴承压盖", cap, TEAL, SS)
    parts.extend(bolts("WC", CAP_PATTERN, 3, 8, 133, 3, 8, "W04"))
    hub = union(ring(44, 34, 135, 173), ring(36, 12.015, 140, 146))
    hub = holes(hub, RIM_PATTERN, 2.25, 139, 147)
    add("W10", "轮辋", hub, TEAL, "6061-T6")
    parts.extend(bolts("WR", RIM_PATTERN, 4, 10, 146, 6, 6, "W05"))
    add(
        "W11",
        "轮胎",
        rounded_disk(70, 135, 173, 4).cut(cyl(44, 134, 174)),
        BLACK,
        BOUGHT,
        340,
        "外径140 / 胎宽38",
    )
    for x, z in DECK_PATTERN:
        small = z < 100
        parts.extend(
            bolts(
                "WBm" if small else "WBc",
                [(0, 0)],
                3 if small else 5,
                16 if small else 20,
                0,
                10,
                9 if small else 12,
                "W03" if small else "W04",
                L(x, 51, z, rx=-90),
            )
        )
    return parts


@lru_cache(None)
def base():
    parts = []
    deck = box(394, 394, 10, z=116, radius=20, edges="|Z")
    for side in (-1, 1):
        deck = deck.cut(box(218, 96, 14, y=180 * side, z=116, radius=16, edges="|Z"))
    for sign in (1, -1):
        loc = L(0, 0, 70, rx=90, rz=0 if sign == -1 else 180)
        parts.extend(placed(wheel(), loc))
        for x, z in DECK_PATTERN:
            deck = deck.cut(cyl(1.7 if z < 100 else 2.75, 110, 122, x, z * sign))
    deck = holes(deck, TOWER, 2.75, 110, 122).cut(cyl(34, 110, 122))
    deck = holes(deck, FEET, 3.3, 110, 122)
    deck = deck.cut(cyl(2.25, 110, 122, 95, 96))
    parts.append(part("B", "B01", "承力底板", deck, SHELL, "6061-T6"))
    for x, y in FEET:
        stud = union(cyl(19, 42, 111), cyl(23, 22, 42)).cut(ball(20, (0, 0, 20)), cyl(3, 97, 112))
        parts.append(
            part(
                "B",
                "B02",
                "可调万向球支腿总成",
                stud,
                DARK,
                BOUGHT,
                230,
                L(x, y, 0),
                "安装高111 / 额定载荷≥300 N",
            )
        )
        parts.append(part("B", "B03", "万向球", ball(20), STEEL, BOUGHT, 140, L(x, y, 20), "随 B02 供货"))
    parts.extend(bolts("BF", FEET, 6, 20, 121, 10, 14, "B02"))
    # A through sleeve permits rear insertion of J1 before the base is closed.
    tower = union(
        ring(81, 55, 121, 133),
        ring(61, 55, 133, 291.5),
        ring(56, 52, 283.5, 291.5),
        orient(fha_mount(F14, 8), L(0, 0, 302)),
    )
    tower = holes(tower, TOWER, 2.5, 120, 134)
    tower = tower.cut(box(40, 66, 85, x=-59, z=201, radius=10, edges="|X"))
    parts.append(part("B", "B04", "回转支筒", tower, ALLOY, "6061-T6"))
    parts.extend(bolts("BT", TOWER, 5, 20, -111, 10, 12, "B04", L(rx=180)))
    # Keep the camera at the simulation optical centre.
    mast = union(cyl(9, 121, 414), cyl(14, 121, 134)).cut(cyl(2, 120, 133))
    parts.append(part("B", "B05", "视觉立杆", mast, STEEL, "6061-T6", loc=L(95, 96, 0)))
    parts.extend(bolts("BC", [(95, -96)], 4, 18, -111, 10, 12, "B05", L(rx=180)))
    for q in chassis():
        if q.code[:3] in ("C03", "C04", "C05"):
            parts.append(
                part(
                    "B",
                    q.code,
                    q.label,
                    q.solid,
                    q.color,
                    BOUGHT,
                    {"C03": 85, "C04": 9, "C05": 5}[q.code[:3]],
                    q.loc,
                )
            )
    return parts
