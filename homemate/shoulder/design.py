"""Candidate shoulder geometries share the Rev B interface datums in millimetres."""

from dataclasses import replace

import numpy as np

from ..cad.assembly import box
from ..cad.revb.common import union
from ..fea.cases import Component

WIDTHS = {"B": None, "R": 0, "S4": 4, "S6": 6, "S7": 7, "S4R": 4}


def corner(solid, y, z, radius):
    edges = [
        e
        for e in solid.Edges()
        if e.geomType() == "LINE"
        and e.Length() > 49
        and np.allclose(e.Center().toTuple()[1:], [y, z], atol=1e-6)
    ]
    if len(edges) != 1:
        raise ValueError(f"Expected one shoulder bend at y={y}, z={z}")
    return solid.Solids()[0].fillet(radius, edges)


def design(reference: Component, name: str) -> Component:
    width = WIDTHS[name]
    if width is None:
        return reference
    s = reference.part.solid
    # Radii under the shelf, at the heel and behind the J2 ring.
    for y, z, r in [(29, -60, 3), (29, -82, 2), (-1, -52, 3)]:
        s = corner(s, y, z, r)
    if width:
        s = union(
            s,
            *(box(width, 35, 22, x=sign * (32 - width / 2), y=11.5, z=-71) for sign in (-1, 1)),
        )
    if name == "S4R":
        # Round the four rib ends at the shelf/foot, then blend the two inner
        # seams. Tangent propagation follows the existing heel and shelf arcs.
        toes = [e for e in s.Edges() if np.isclose(e.Center().y, -6) and np.isclose(e.Length(), 4)]
        if len(toes) != 4:
            raise ValueError("Missing rib ends")
        s = s.Solids()[0].fillet(2.5, toes)
        seams = [
            e
            for e in s.Edges()
            if np.isclose(abs(e.Center().x), 28)
            and np.isclose(e.Center().y, 29)
            and e.Length() > 10
        ]
        if len(seams) != 2:
            raise ValueError("Missing inner rib seams")
        s = s.Solids()[0].fillet(1.5, seams)
    if not s.isValid() or len(s.Solids()) != 1:
        raise ValueError("Invalid L01 solid")
    part = replace(reference.part, solid=s)
    loads = [
        replace(load, body=load.body * part.mass / reference.part.mass) for load in reference.loads
    ]
    return Component(part, loads)
