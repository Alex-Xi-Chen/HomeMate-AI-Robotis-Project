"""Export a replaceable shoulder and verify its interfaces in the Rev B assembly."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from ..cad.assembly import HOME, LIFT, L, box, cyl
from ..cad.export import assembly, check_interference
from ..cad.revb.arm import B17, F14
from ..cad.revb.common import orient, shift
from ..cad.revb.export import read_step
from ..cad.revb.loads import CASE
from ..cad.revb.model import robot
from ..fea.cases import components
from .design import design


def tool_access(s):
    # Slide the 21 mm long M5 incl. head through the open front, tip at -81.5.
    # Conservative rectangular sweep (9 mm width) up to the screw center,
    # plus the short axial tool envelope at each seated head.
    checks = []
    for x, y in F14.out:
        checks.extend(
            [
                box(9, y + 54, 21, x=x, y=(y - 45) / 2, z=-71),
                shift(cyl(4.5, -82, -62), x, y),
            ]
        )
    for x, z in B17.fix:
        checks.append(orient(cyl(3, 0, 18), L(x, -9, z, rx=90)))
    for tool in checks:
        if abs(tool.intersect(s).Volume()) > 1e-4:
            raise ValueError(f"Local assembly envelope blocked at {tool.Center()}")
    return len(checks)


def export(folder):
    folder.mkdir(exist_ok=True, parents=True)
    ref = components(["L01"])["L01"]
    result = {}
    for name in ["B", "S4", "S4R"]:
        part = design(ref, name).part
        target = folder / f"L01-{name}.step"
        part.solid.exportStep(str(target))
        read_step(target, [part.solid])
        result[name] = {
            "mass_g": part.mass * 1000,
            "center_mm": part.solid.Center().toTuple(),
            "envelopes": tool_access(part.solid),
        }
    records = {}
    poses = [
        (pose, angles, 84 if pose != "HOME" else 126, pose != "HOME")
        for pose, angles in CASE.items()
    ]
    for t in np.linspace(0, 1, 11)[1:-1]:
        poses.append(
            (
                f"sample-{t:.1f}",
                (1 - t) * np.array(HOME) + t * np.array(LIFT),
                126 - 42 * t,
                False,
            )
        )
    for pose, angles, gap, cup in poses:
        parts = [
            replace(p, solid=part.solid) if p.code == "L01" else p for p in robot(angles, gap, cup)
        ]
        shoulder = next(p for p in parts if p.code == "L01")
        for p in parts:
            if p is not shoulder:
                check_interference([shoulder, p])
        records[pose] = len(parts) - 1
        print(pose, len(parts), flush=True)
        if pose == "LIFT":
            target = folder / "HM-S4R-Lift.step"
            assembly(target.stem, parts).export(str(target))
            read_step(target, [p.placed for p in parts])
            result["assembly_solids"] = len(parts)
    result["shoulder_pairs"] = records
    (folder / "geometry.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    export(Path("docs/shoulder"))
