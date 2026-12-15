"""Generate visible linework directly from the positioned Open Cascade solids."""

import itertools
from math import atan2, degrees, dist

import cadquery as cq
from OCP.BRepLib import BRepLib
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape

FRONT = ((0, -1, 0), (1, 0, 0))
RIGHT = ((1, 0, 0), (0, 1, 0))
TOP = ((0, 0, 1), (1, 0, 0))
ISO = ((1, -1.8, 0.9), (1.8, 1, 0))


def xy(v):
    return (v.x, v.y)


def primitives(edge):
    if edge.Length() < 0.01:
        return
    a, b = xy(edge.startPoint()), xy(edge.endPoint())
    if edge.geomType() == "LINE":
        yield "line", *sorted((a, b))
    elif edge.geomType() == "CIRCLE":
        center, radius = xy(edge.arcCenter()), edge.radius()
        if edge.IsClosed():
            yield "circle", center, radius
        else:

            def angle(p):
                return degrees(atan2(p[1] - center[1], p[0] - center[0])) % 360

            start, end, mid = map(angle, (a, b, xy(edge.positionAt(0.5))))
            if (mid - start) % 360 > (end - start) % 360:
                start, end = end, start
            yield "arc", center, radius, start, end
    else:
        pts = list(map(xy, edge.sample(0.035)[0]))
        if edge.IsClosed() and pts:
            pts.append(pts[0])
        for a, b in itertools.pairwise(pts):
            if dist(a, b) > 0.001:
                yield "line", *sorted((a, b))


def project(shapes, view):
    normal, right = view
    axis = gp_Ax2(gp_Pnt(), gp_Dir(*normal), gp_Dir(*right))
    hlr = HLRBRep_Algo()
    hlr.Add(cq.Compound.makeCompound(shapes).wrapped)
    hlr.Projector(HLRAlgo_Projector(axis))
    hlr.Update()
    hlr.Hide()
    result = HLRBRep_HLRToShape(hlr)
    seen = set()
    for lines in (result.VCompound(), result.OutLineVCompound(), result.Rg1LineVCompound()):
        if lines.IsNull():
            continue
        BRepLib.BuildCurves3d_s(lines, 1e-6)
        for edge in cq.Shape(lines).Edges():
            for item in primitives(edge):
                if item not in seen:
                    seen.add(item)
                    yield item
