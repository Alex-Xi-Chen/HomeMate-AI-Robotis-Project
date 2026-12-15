"""Optional independent check of the exported STEP with CadQuery 2.8."""

import csv
import json
from pathlib import Path

import cadquery as cq

base = Path(__file__).resolve().parent.parent


def dims(shape):
    b = shape.BoundingBox()
    return [round(x, 3) for x in (b.xlen, b.ylen, b.zlen)]


with (base / "assembly/BOM.csv").open(encoding="utf-8-sig") as f:
    count = sum(int(row["数量"]) for row in csv.DictReader(f))
body = cq.importers.importStep(str(base / "assembly/HM-DRV4.step"))
solids = body.solids().vals()
assert len(solids) > count and all(s.isValid() and s.Volume() > 0 for s in solids)
substrate = max(solids, key=lambda k: k.Volume())
assert dims(substrate)[:2] == [170, 120]
print(
    json.dumps(
        {
            "checker": "CadQuery " + cq.__version__,
            "substrate_size_mm": dims(substrate),
            "assembly_envelope_mm": dims(body.val()),
            "positive_valid_solids": len(solids),
            "bom_components": count,
        },
        indent=2,
    )
)
