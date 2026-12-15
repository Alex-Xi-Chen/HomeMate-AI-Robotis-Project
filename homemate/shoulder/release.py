"""Assemble the shoulder study, numerical tables and ParaView package."""

import argparse
import csv
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from vtk.util.numpy_support import numpy_to_vtk

from ..cad.revb.loads import TORQUE
from ..fea.view import make_grid, write_vtu
from .contact import Joint
from .design import WIDTHS
from .fatigue import AREAS, PROOF, SPECTRUM
from .interface import FACES
from .study import dump

MODELS = ("B", "S4R")
LEVEL = "extra"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def table(file, rows):
    with file.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def screen(folder, out):
    """Preserve the original highest-resolution linear benchmark verbatim."""
    original = next(
        c for c in load(out.parent / "fea" / "study.json")["components"] if c["code"] == "L01"
    )
    high = next(m for m in original["meshes"] if m["level"] == LEVEL)
    designs = [load(folder / f"screen-{name}-medium.json") for name in WIDTHS]
    designs.extend(
        [
            {
                "name": "B",
                "level": LEVEL,
                "elements": high["elements"],
                "mass_g": original["mass_kg"] * 1000,
                "cases": high["results"],
            },
            load(folder / f"screen-S4R-{LEVEL}.json"),
        ]
    )
    rows = []
    for d in designs:
        for case in d["cases"]:
            rows.append(
                {k: d[k] for k in ("name", "level", "elements", "mass_g")}
                | {k: case[k] for k in ("case", "max_mm", "vm_p99_MPa", "vm_peak_MPa")}
            )
    table(out / "screen.csv", rows)


def tabulate(out, stats, fields):
    loads, fasteners, patches = [], [], []
    for name in MODELS:
        m = stats[f"{name}-{LEVEL}"]
        f = fields[name]
        for pose, c in m["cases"].items():
            row = {"design": name, "case": pose, "mass_g": m["mass_g"]}
            row.update(
                {
                    k: c[k]
                    for k in (
                        "axis_mm",
                        "rotation_mrad",
                        "max_mm",
                        "absolute_mm",
                        "increment_p99_MPa",
                        "increment_peak_MPa",
                        "total_p99_MPa",
                        "total_peak_MPa",
                    )
                }
            )
            for face in FACES:
                row.update({face.group + "_" + k: v for k, v in c[face.group].items()})
            loads.append(row)
            for i, values in enumerate(f[pose + "_contact"]):
                x, y, z = f["centers"][i]
                p, t, g, gap, limit = values
                patches.append(
                    {
                        "design": name,
                        "case": pose,
                        "id": i,
                        "group": FACES[f["side"][i]].group,
                        "x_mm": x,
                        "y_mm": y,
                        "z_mm": z,
                        "area_mm2": f["area"][i],
                        "p_MPa": p,
                        "tau_MPa": t,
                        "gap_um": g * 1000,
                        "open": int(gap),
                        "at_limit": int(limit),
                    }
                )
        index = 0
        for face in FACES:
            for pos, (x, y) in enumerate(face.sites, 1):
                values = {k + "_N": c["tensions_N"][index] for k, c in m["cases"].items()}
                fatigue = m["fatigue"]
                ranges = {k + "_range_MPa": fatigue[k]["bolt_ranges_MPa"][index] for k in SPECTRUM}
                fasteners.append(
                    {
                        "design": name,
                        "group": face.group,
                        "id": pos,
                        "x_mm": x,
                        "y_or_z_mm": y,
                        "torque_Nm": TORQUE[face.group],
                        "area_mm2": AREAS[index],
                        "k_N_per_mm": face.stiffness,
                        **values,
                        "proof_use": max(values.values()) / (AREAS[index] * PROOF),
                        **ranges,
                        "D_index": fatigue["bolt_D"][index],
                    }
                )
                index += 1
    table(out / "comparison.csv", loads)
    table(out / "bolts.csv", fasteners)
    table(out / "contact.csv", patches)


def grid(f):
    # The Rev B helper expects fixed/loaded markers. Neither represents this
    # floating component, so remove the empty array and add the real fields.
    data = {
        "xyz": f["xyz"],
        "tet": f["tet"],
        "fixed": [],
        "loaded": [],
        "REACH_displacement": f["U"],
        "REACH_mises": f["total"],
        "REACH_peak": f["peak"],
    }
    mesh = make_grid(data, "REACH")
    mesh.GetPointData().RemoveArray("Region")
    for label, key in [
        ("Preload_U_mm", "U0"),
        ("VM_increment_MPa", "increment"),
        ("Goodman_max_MPa", "goodman"),
        ("Miner_index", "miner"),
    ]:
        attrs = mesh.GetPointData() if key == "U0" else mesh.GetCellData()
        array = numpy_to_vtk(f[key].astype(np.float32), deep=True)
        array.SetName(label)
        attrs.AddArray(array)
    return mesh


def publish(folder, out, font):
    from .charts import report

    reduced = {}
    stats = {}
    fields = {}
    grids = {}
    screen(folder, out)
    with ZipFile(out / "L01-VTU.zip", "w") as archive:
        for name in MODELS:
            for level in ("fine", "fine-r2", LEVEL):
                key = f"{name}-{level}"
                stats[key] = load(folder / key / "result.json")
            item = stats[f"{name}-{LEVEL}"]
            item["sensitivity"] = load(folder / item["name"] / "sensitivity.json")
            with np.load(folder / item["name"] / "model.npz") as model:
                params = {
                    k: model[k]
                    for k in (
                        "area",
                        "side",
                        "compliance",
                        "modes",
                        "influence",
                        "gravity",
                        "HOME",
                        "LIFT",
                        "TILT",
                        "REACH",
                    )
                }
            nominal = Joint(params)
            params.update(
                preload_N=nominal.preload,
                stiffness_N_mm=nominal.kb,
                bolt_side=np.repeat([0, 1], [len(f.sites) for f in FACES]),
            )
            reduced.update({name + "_" + k: v for k, v in params.items()})
            with np.load(folder / item["name"] / "fields.npz") as arrays:
                f = dict(arrays)
            if (
                len(f["tet"]) != item["elements"]
                or len(f["xyz"]) != item["nodes"]
                or not np.isclose(f["peak"].max(), item["cases"]["REACH"]["total_peak_MPa"])
            ):
                raise ValueError("Mismatched field cache")
            fields[name] = f
            grids[name] = grid(f)
            path = folder / f"L01-{name}-REACH.vtu"
            write_vtu(grids[name], path)
            archive.write(path, path.name)
    stats["S4-fine"] = load(folder / "S4-fine" / "result.json")
    np.savez_compressed(out / "interfaces.npz", **reduced)
    dump(out / "study.json", stats)
    tabulate(out, stats, fields)
    report(out, font, grids, fields, {name: stats[f"{name}-{LEVEL}"] for name in MODELS})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=Path("runs/shoulder"))
    p.add_argument("--out", type=Path, default=Path("docs/shoulder"))
    p.add_argument("--font", type=Path)
    options = p.parse_args()
    publish(options.folder, options.out, options.font)
