"""Generate the two simplified CAD envelopes. Run from HM-DRV4/ with CadQuery 2.8."""

import cadquery as cq
from cadquery import Color


def box(x, y, z, a, b, h, r=0):
    o = cq.Workplane("XY").box(a, b, h)
    if r:
        o = o.edges("|Z").fillet(r)
    return o.translate((x, y, z + h / 2))


tin = Color(0.66, 0.69, 0.72)
black = Color(0.055, 0.067, 0.082)
gray = Color(0.7, 0.73, 0.72)


def letter(txt, size, x, y, z, r=0):
    return (
        cq.Workplane("XY")
        .text(txt, size, 0.009, font="DejaVu Sans", kind="bold")
        .rotate((0, 0, 0), (0, 0, 1), r)
        .translate((x, y, z))
    )


a = cq.Assembly(name="PWP0016J")
a.add(
    box(0, 0, 0.05, 4.4, 5, 1.08, 0.11).faces(">Z").edges().chamfer(0.12), color=black
)
a.add(box(0, 0, 0, 2.46, 3.55, 0.05), color=tin)
for i in range(8):
    for k in [-1, 1]:
        p = [
            (2.2, 0.63),
            (2.61, 0.63),
            (2.77, 0.13),
            (3.23, 0.13),
            (3.23, 0),
            (2.68, 0),
            (2.52, 0.50),
            (2.2, 0.50),
        ]
        obj = (
            cq.Workplane("XZ")
            .polyline([(x * k, z) for x, z in p])
            .close()
            .extrude(0.24)
            .translate((0, 2.395 - 0.65 * i, 0))
        )
        a.add(obj, color=tin)
a.add(
    cq.Workplane("XY")
    .center(-1.59, 1.84)
    .circle(0.19)
    .extrude(0.01)
    .translate((0, 0, 1.13)),
    color=gray,
)
a.add(letter("DRV8874", 0.62, 0, 0, 1.13, 90), color=gray)
a.save("models/PWP0016J.step")
a = cq.Assembly(name="G2RL-1A-E")
a.add(box(3.75, -12.1, 0.1, 12.5, 28.8, 1.20, 0.38), color=black)
a.add(
    box(3.75, -12.1, 1.3, 12.4, 28.7, 14.4, 0.47).faces(">Z").edges().fillet(0.22),
    color=Color(0.92, 0.92, 0.88),
)
for x in [0, 7.5]:
    for y in [0, -20, -25]:
        a.add(box(x, y, -3.4, 0.5, 0.6 if y == 0 else 0.9, 3.5), color=tin)
for text, size, x in [
    ("G2RL-1A-E", 2.2, 1.2),
    ("DC 24 V    /    1 FORM A", 1.23, 4.7),
    ("NO     •     24 VDC", 1.07, 7.25),
]:
    a.add(letter(text, size, x, -12.1, 15.7, 90), color=black)
a.save("models/G2RL-1A-E.step")
