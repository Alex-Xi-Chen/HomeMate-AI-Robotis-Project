"""MuJoCo fixtures. Case labels and true poses never enter the perception pipeline."""

from __future__ import annotations

import math
from xml.etree import ElementTree as ET

from ..manipulation.model import vector
from ..manipulation.scene import TABLE_Z, _object

COLORS = {
    "white": ".97 .98 .95 1",
    "red": ".89 .025 .014 1",
    "blue": ".04 .19 .91 1",
    "green": ".07 .62 .19 1",
    "yellow": ".98 .72 .06 1",
}


def configure(world, case, centre):
    obj = world.find("body[@name='cup']")
    if obj is None:
        return
    radius = case.diameter_mm / 2000
    if not 0.03 <= radius <= 0.056:
        raise ValueError("Invalid fixture diameter")
    yaw = math.radians(case.yaw_deg)
    obj.set("quat", vector((math.cos(yaw / 2), 0, 0, math.sin(yaw / 2))))
    if case.kind == "apple":
        for g in list(obj.findall("geom")):
            obj.remove(g)
        holder = ET.Element("worldbody")
        _object(holder, "apple")
        for g in holder.find("body").findall("geom"):
            obj.append(g)
        obj.find("geom").set("size", str(radius))
        obj.set("pos", vector((centre[0] + case.offset, centre[1], TABLE_Z + radius)))
    elif case.kind in ("mug", "can"):
        for g in list(obj.findall("geom")):
            if g.get("type") == "cylinder":
                if g.get("name") == "ceramic":
                    g.set("size", vector((radius, 0.055)))
                    g.set("rgba", COLORS[case.color])
                else:
                    g.set("size", vector((radius - 0.004, 0.0005)))
                    if case.kind == "can":
                        g.set("rgba", ".64 .69 .72 1")
            elif g.get("type") == "capsule":
                if case.kind == "can":
                    obj.remove(g)
                    continue
                p = list(map(float, g.get("fromto").split()))
                for j in (0, 3):
                    p[j] = 0.002 - radius + (p[j] + 0.04) * case.handle_scale
                g.set("fromto", vector(p))
                g.set("rgba", COLORS[case.color])
    else:
        raise ValueError("Unknown worktop object")
    if case.clutter:
        holder = ET.Element("worldbody")
        _object(holder, "apple")
        other = holder.find("body")
        other.set("name", "neighbour")
        other.find("freejoint").set("name", "neighbour_free")
        other.find("geom").set("size", ".038")
        other.set(
            "pos", vector((centre[0] + 0.121, centre[1] + 0.012, TABLE_Z + 0.038))
        )
        world.append(other)


def deliveries():
    from dataclasses import replace

    from ..autonomy.scene import SCENARIOS

    cases = SCENARIOS.copy()
    cases["near"] = replace(cases["near"], diameter_mm=80, yaw_deg=-8)
    cases["nominal"] = replace(cases["nominal"], diameter_mm=88, yaw_deg=8)
    cases["recovery"] = replace(
        cases["recovery"], diameter_mm=92, yaw_deg=-12, clutter=True
    )
    return cases
