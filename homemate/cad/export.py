"""Export named assembly instances, part masters, and an Excel-friendly BOM."""

import csv
from collections import Counter
from itertools import combinations
from pathlib import Path

import cadquery as cq

from .assembly import LIFT, MM, RADIUS, robot


def check_interference(parts):
    shapes = [p.placed for p in parts]
    boxes = [s.BoundingBox() for s in shapes]
    for i, j in combinations(range(len(parts)), 2):
        a, b = boxes[i], boxes[j]
        if any(
            min(getattr(a, d + "max"), getattr(b, d + "max"))
            - max(getattr(a, d + "min"), getattr(b, d + "min"))
            < 1e-6
            for d in "xyz"
        ):
            continue
        volume = shapes[i].intersect(shapes[j]).Volume()
        if abs(volume) > 1e-4:
            raise ValueError(f"Interference {parts[i].code}/{parts[j].code}: {volume} mm^3")


def validate_step(path, shapes):
    solids = cq.importers.importStep(str(path)).solids().vals()
    if len(solids) != len(shapes) or not all(s.isValid() for s in solids):
        raise ValueError(f"Invalid solid count or topology in {path}")
    # STEP readers can change instance order. Match by centre and volume.
    for s in shapes:
        center, v = s.Center(), s.Volume(1e-8)
        close = [t for t in solids if (t.Center() - center).Length < 0.001]
        if not close:
            raise ValueError(f"Missing part at {center} in {path}")
        match = min(close, key=lambda t: abs(t.Volume(1e-8) - v))
        if abs(match.Volume(1e-8) - v) > 1e-6 * v:
            raise ValueError(f"STEP transformed a part incorrectly in {path}")
        solids.remove(match)


def assembly(name, parts):
    assy = cq.Assembly(name=name)
    numbers = Counter()
    for part in parts:
        numbers[part.code] += 1
        tag = f"{part.code}_{numbers[part.code]:02d}"
        assy.add(part.solid, name=tag, loc=part.loc, color=cq.Color(part.color))
    return assy


def export_models(out: Path):
    home = robot()
    lift = robot(LIFT, 2 * MM * RADIUS, cup=True)
    masters = {p.code: p for p in lift}
    directory = out / "parts"
    directory.mkdir(parents=True, exist_ok=True)
    with (out / "BOM.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["零件号", "名称", "收纳数量", "持杯数量", "色号", "分类", "零件文件"])
        for code, p in sorted(masters.items()):
            path = directory / f"{code}.step"
            if len(p.solid.Solids()) != 1 or not p.solid.isValid():
                raise ValueError(f"Expected a single valid part in {code}")
            # A STEP solid at local coordinates, shared by all its occurrences.
            p.solid.exportStep(str(path))
            validate_step(path, [p.solid])
            counts = [sum(q.code == code for q in items) for items in (home, lift)]
            writer.writerow(
                [
                    code,
                    p.label,
                    *counts,
                    p.color,
                    "参考物" if code.startswith("R") else "机器人",
                    f"parts/{path.name}",
                ]
            )
    for name, parts in (("HM01-Home", home), ("HM02-Lift", lift)):
        check_interference(parts)
        assy = assembly(name, parts)
        path = out / f"{name}.step"
        assy.export(str(path))
        validate_step(path, [p.placed for p in parts])
        print(f"{name}: {len(parts)} valid solids, no static interference", flush=True)
    return home, lift
