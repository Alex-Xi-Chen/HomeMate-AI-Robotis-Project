"""Comparable bore-fixed screen of six designs, all four load cases."""

import argparse
import json
from pathlib import Path

from ..fea.cases import MATERIALS, components
from ..fea.mesh import build
from ..fea.solver import solve
from .design import WIDTHS, design


def screen(reference, name, level):
    candidate = design(reference, name)
    model = build(candidate.part, level)
    fields = solve(model, MATERIALS[candidate.part.material], candidate.loads)
    return {
        "name": name,
        "level": level,
        "mass_g": candidate.part.mass * 1000,
        "elements": model.basis.nelems,
        "nodes": int(model.basis.N),
        "cases": [field.metrics for field in fields],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="+", choices=tuple(WIDTHS))
    parser.add_argument("--level", default="medium")
    parser.add_argument("--out", type=Path, default=Path("runs/shoulder"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    ref = components(["L01"])["L01"]
    for name in args.names:
        result = screen(ref, name, args.level)
        file = args.out / f"screen-{name}-{args.level}.json"
        file.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(
            name,
            result["mass_g"],
            result["elements"],
            [(f["case"], f["max_mm"], f["vm_peak_MPa"]) for f in result["cases"]],
            flush=True,
        )
