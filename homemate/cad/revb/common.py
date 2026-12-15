"""Dimensioned purchased envelopes and machined solids. Lengths are millimetres."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, radians, sin

import cadquery as cq

from ..assembly import Item, L, cyl

STEEL = "#849bac"
BRONZE = "#d5a454"
BLACK = "#213244"
SCREW = "#52667b"
BLUE = "#28759c"
AL = "7075-T651"
SS = "42CrMo4 QT"
BOUGHT = "采购"
DENSITY = {
    AL: 2.81,
    SS: 7.85,
    "6061-T6": 2.70,
    "POM": 1.41,
    "CuSn12": 8.8,
    "TPU": 1.2,
    "Si": 1.15,
    "12.9": 7.85,
    "10.9": 7.85,
    "8.8": 7.85,
    "A2-70": 7.9,
    "C75": 7.85,
}


@dataclass(frozen=True)
class Part(Item):
    group: str
    material: str
    grams: float = 0
    note: str = ""

    @property
    def mass(self):
        if self.grams:
            return self.grams / 1000
        return self.solid.Volume() * DENSITY[self.material] / 1e6

    def at(self, loc):
        return Part(
            self.code,
            self.label,
            self.color,
            self.solid,
            loc * self.loc,
            self.group,
            self.material,
            self.grams,
            self.note,
        )


def part(group, code, label, shape, color, material=AL, g=0, loc=None, note=""):
    return Part(code, label, color, shape, loc or L(), group, material, g, note)


def ring(ro, ri, a, b):
    return cyl(ro, a, b).cut(cyl(ri, a - 1, b + 1))


def pcd(d, n, angle=0):
    return [
        (d / 2 * cos(radians(angle + 360 * i / n)), d / 2 * sin(radians(angle + 360 * i / n)))
        for i in range(n)
    ]


def holes(body, pts, r, z1, z2):
    return body.cut(*(cyl(r, z1, z2, x, y) for x, y in pts))


def union(*items):
    return items[0].fuse(*items[1:]).clean()


def shift(s, x=0, y=0, z=0):
    return s.translate((x, y, z))


def orient(s, loc):
    return s.moved(loc)


# ISO 4762 / DIN 912. Nominal thread cylinders in CAD, no tessellated helices.
# diameter: head OD, across flats, clearance, pitch, tensile stress area
METRIC = {
    1.6: (3, 1.5, 1.8, 0.35, 1.27),
    2: (3.8, 1.5, 2.4, 0.4, 2.07),
    2.5: (4.5, 2, 2.9, 0.45, 3.39),
    3: (5.5, 2.5, 3.4, 0.5, 5.03),
    4: (7, 3, 4.5, 0.7, 8.78),
    5: (8.5, 4, 5.5, 0.8, 14.2),
    6: (10, 5, 6.6, 1, 20.1),
}


@lru_cache(None)
def bolt_shape(d, length):
    head, af, *_ = METRIC[d]
    key = cq.Workplane(origin=(0, 0, d * 0.46)).polygon(6, af * 2 / (3**0.5)).extrude(d).val()
    return union(cyl(d / 2, -length, 0), cyl(head / 2, 0, d)).cut(key)


def bolts(group, points, d, length, base, grip, depth, into, loc=None, grade="10.9"):
    engagement = length - grip
    if engagement <= 0 or engagement > depth + 1e-7:
        raise ValueError(f"{group}: overlong screw")
    code = f"S{d:g}x{length:g}_" + grade.replace(".", "")
    for x, y in points:
        yield part(
            group,
            code,
            f"内六角螺钉 M{d:g}×{length:g}",
            bolt_shape(d, length),
            SCREW,
            grade,
            loc=(loc or L()) * L(x, y, base),
            note=f"{into} / 夹厚{grip:g} / 旋入{engagement:g} / 有效孔深{depth:g}",
        )


def placed(items, loc):
    return [i.at(loc) for i in items]
