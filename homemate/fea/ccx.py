"""Export the same C3D10 boundary value problem and compare a CalculiX .dat."""

import argparse
import json
from pathlib import Path

import numpy as np


def deck(path, data, case, summary):
    xyz = data["xyz"]
    conn = data["tet"]
    forces = data[f"{case}_forces"]
    with path.open("w", encoding="ascii") as f:
        print(
            "*HEADING",
            f"HomeMate Rev B {summary['code']} {case} N mm MPa",
            "*NODE, NSET=ALLN",
            sep="\n",
            file=f,
        )
        for i, (x, y, z) in enumerate(xyz, 1):
            print(f"{i},{x:.14g},{y:.14g},{z:.14g}", file=f)
        print("*ELEMENT, TYPE=C3D10, ELSET=SOLID", file=f)
        for i, nodes in enumerate(conn + 1, 1):
            print(i, *nodes, sep=",", file=f)
        print(
            "*MATERIAL, NAME=ALUMINIUM",
            "*ELASTIC",
            f"{summary['E_MPa']},{summary['nu']}",
            "*SOLID SECTION, ELSET=SOLID, MATERIAL=ALUMINIUM",
            "*BOUNDARY",
            sep="\n",
            file=f,
        )
        for node in data["fixed"] + 1:
            print(f"{node},1,3", file=f)
        print("*STEP", "*STATIC", "*CLOAD", sep="\n", file=f)
        for i, axis in zip(*np.nonzero(forces), strict=True):
            print(f"{i + 1},{axis + 1},{forces[i, axis]:.11E}", file=f)
        print(
            "*NODE PRINT, NSET=ALLN", "U", "*EL PRINT, ELSET=SOLID", "S", "*END STEP", sep="\n", file=f
        )


def compare(path, data, case):
    """Compare all displacement components and per-element maximum Gauss stresses."""
    actual = np.full_like(data["xyz"], np.nan)
    stresses = np.full((len(data["tet"]), 4), np.nan)
    mode = None
    with path.open() as f:
        for line in f:
            if "displacements (" in line:
                mode = "u"
            elif "stresses (" in line:
                mode = "s"
            elif line.strip() and mode:
                row = line.split()
                if mode == "u":
                    actual[int(row[0]) - 1] = list(map(float, row[1:]))
                else:
                    x, y, z, xy, xz, yz = map(float, row[2:8])
                    vm2 = ((x - y) ** 2 + (x - z) ** 2 + (y - z) ** 2) / 2 + 3 * (
                        xy * xy + xz * xz + yz * yz
                    )
                    stresses[int(row[0]) - 1, int(row[1]) - 1] = np.sqrt(vm2)
    target = data[f"{case}_displacement"]
    error = np.linalg.norm(actual - target, axis=1).max()
    vm_error = np.abs(stresses.max(axis=1) - data[f"{case}_peak"]).max()
    result = {
        "case": case,
        "nodes": len(target),
        "gauss_points": stresses.size,
        "ccx_mm": float(np.linalg.norm(actual, axis=1).max()),
        "ccx_peak_MPa": float(stresses.max()),
        "ref_mm": float(np.linalg.norm(target, axis=1).max()),
        "ref_peak_MPa": float(data[f"{case}_peak"].max()),
        "max_error_mm": float(error),
        "max_cell_peak_error_MPa": float(vm_error),
    }
    if not (error < 1e-5 * result["ref_mm"] and vm_error < 1e-4 * result["ref_peak_MPa"]):
        raise ValueError(f"CalculiX mismatch or incomplete .dat file: {result}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/fea"))
    parser.add_argument("--code", default="L02")
    parser.add_argument("--case", default="REACH")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    stem = args.out / f"{args.code}-{args.case}"
    with np.load(args.out / f"{args.code}.npz") as data:
        if args.compare:
            result = compare(stem.with_suffix(".dat"), data, args.case)
            text = json.dumps(dict(code=args.code, **result), indent=2)
            print(text)
            stem.with_suffix(".check.json").write_text(text + "\n", encoding="utf-8")
        else:
            summary = json.loads((args.out / f"{args.code}.json").read_text(encoding="utf-8"))
            deck(stem.with_suffix(".inp"), data, args.case, summary)
