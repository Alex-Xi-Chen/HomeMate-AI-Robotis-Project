"""Build the release STEP models, inspect their geometry and export the BOM."""

import csv
from collections import Counter
from dataclasses import replace

import cadquery as cq

from ..assembly import L, box
from ..export import assembly, check_interference
from ..solidworks import matrix
from .base import wheel
from .grip import hand


def csv_write(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for row in rows:
            w.writerow([round(float(x), 6) if isinstance(x, float) else x for x in row])


def read_step(path, shapes):
    """Read every solid back and match it to geometry in world coordinates."""

    def measure(s):
        if not s.isValid():
            raise ValueError(f"Invalid shape in {path}")
        return s.Center(), s.Volume(1e-8)

    actual = [measure(s) for s in cq.importers.importStep(str(path)).solids().vals()]
    if len(actual) != len(shapes):
        raise ValueError(f"Solid count in {path}: {len(actual)} vs {len(shapes)}")
    for shape in shapes:
        pos, v = measure(shape)
        for idx, (center, vol) in enumerate(actual):
            if (pos - center).Length < 0.001 and abs(v - vol) < max(v * 2e-6, 0.0001):
                actual.pop(idx)
                break
        else:
            raise ValueError(f"STEP mismatch at {pos} / {v} mm³ in {path}")


def wheel_section():
    # Cut along the axial YZ plane. Keep the rear half. Separate service
    # view only, not counted as additional parts in the production BOM.
    result = []
    for p in wheel():
        if p.group in ("WBc", "WBm"):
            continue
        cut = p.placed.intersect(box(140, 200, 210, x=-70, z=100))
        for s in cut.Solids():
            if s.Volume() > 1e-5:
                result.append(replace(p, solid=s, loc=L()))
    return result


def export(out, home, lift):
    directory = out / "parts"
    directory.mkdir(exist_ok=True, parents=True)
    masters = {p.code: p for p in lift}
    counts = [Counter(p.code for p in scene) for scene in (home, lift)]
    rows = []
    for key, p in sorted(masters.items()):
        if not p.solid.isValid() or len(p.solid.Solids()) != 1:
            raise ValueError(f"Disconnected or invalid solid: {key}")
        dest = directory / f"{key}.step"
        p.solid.exportStep(str(dest))
        read_step(dest, [p.solid])
        rows.append(
            [
                key,
                p.label,
                p.material,
                counts[0][key],
                counts[1][key],
                1000 * p.mass,
                p.color,
                "见紧固表" if key.startswith("S") else p.note,
            ]
        )
    csv_write(
        out / "BOM.csv",
        ["零件编号", "名称", "材料或采购", "收纳数量", "持杯数量", "单件估重 g", "RGB", "备注"],
        rows,
    )
    print(f"{len(masters)} individual masters validated", flush=True)
    for name, parts in (
        ("HM-B-Home", home),
        ("HM-B-Lift", lift),
        ("HM-B-Wheel", wheel()),
        ("HM-B-Hand", hand(84)),
        ("HM-B-Section", wheel_section()),
    ):
        if name in ("HM-B-Home", "HM-B-Lift"):
            check_interference(parts)
            csv_write(
                out / (name + ".csv"),
                ["group", "part", "RGB", *[f"m{k}" for k in range(16)]],
                ([p.group, p.code, p.color, *[f"{x:.14f}" for x in matrix(p.loc)]] for p in parts),
            )
        target = out / f"{name}.step"
        assembly(name, parts).export(str(target))
        read_step(target, [p.placed for p in parts])
        print(f"{name}: {len(parts)} verified solids", flush=True)
