"""Recheck the Rev B report, force balance and archive membership offline."""

import argparse
import csv
import json
import math
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def check_load(result):
    for applied, support, limit, error in (
        ("force_N", "reaction_N", 1e-4, "balance_N"),
        ("moment_Nmm", "reaction_Nmm", 1e-2, "balance_Nmm"),
    ):
        delta = math.dist(result[applied], [-x for x in result[support]])
        assert delta < limit and math.isclose(delta, result[error], abs_tol=1e-9)
    assert result["residual"] < 1e-5 and result["energy_Nmm"] > 0
    assert 0 < result["vm_p99_MPa"] <= result["vm_peak_MPa"]
    assert result["max_mm"] > 0


def main(folder):
    study = json.loads((folder / "study.json").read_text(encoding="utf-8"))
    records = study["components"]
    assert {r["code"] for r in records} == {"B04", "L01", "L02", "L03", "L04", "L05", "G11"}
    files = set()
    rows = []
    changes = {"max_mm": 0, "vm_p99_MPa": 0, "vm_peak_MPa": 0}
    for record in records:
        code = record["code"]
        meshes = record["meshes"]
        cases = ("HOLD", "RAISE") if code == "G11" else ("HOME", "LIFT", "REACH", "TILT")
        assert len(meshes) == (4 if code in ("L01", "L04") else 3)
        for mesh in meshes:
            assert mesh["min_sicn"] > 0 and abs(mesh["volume_error"]) < 0.03
            assert tuple(r["case"] for r in mesh["results"]) == cases
            for result in mesh["results"]:
                check_load(result)
                rows.append((code, mesh["level"], result))
        for prev, final in zip(meshes[-2]["results"], meshes[-1]["results"], strict=True):
            for key, previous_max in changes.items():
                changes[key] = max(previous_max, 100 * abs(prev[key] / final[key] - 1))
        result = max(meshes[-1]["results"], key=lambda r: r["vm_peak_MPa"])
        name = code + "-" + result["case"]
        files.add(name)
        print(f"{name:12} {result['max_mm']:.5f} mm    {result['vm_peak_MPa']:.3f} MPa")
        if study["calculix"]:
            cross = next(c for c in study["calculix"] if c["code"] == code)
            assert cross["case"] == result["case"] and cross["nodes"] == meshes[-1]["nodes"]
            assert cross["gauss_points"] == meshes[-1]["elements"] * 4
            for ref, direct, bound in (
                ("max_mm", "ccx_mm", "max_error_mm"),
                ("vm_peak_MPa", "ccx_peak_MPa", "max_cell_peak_error_MPa"),
            ):
                assert abs(result[ref] - cross[direct]) <= cross[bound] + 1e-12
                assert cross[bound] < 1e-4 * result[ref]
    check_load(study["shoulder_support"]["bonded"])
    assert len(rows) == 86
    with (folder / "cases.csv").open(encoding="utf-8-sig") as file:
        for (code, level, result), row in zip(rows, csv.DictReader(file), strict=True):
            assert (row["零件"], row["网格"], row["工况"]) == (code, level, result["case"])
            assert float(row["最大位移 mm"]) == result["max_mm"]
            assert float(row["积分点峰值 MPa"]) == result["vm_peak_MPa"]
    for archive, suffix in (("CalculiX", ".inp"), ("VTU", ".vtu")):
        with ZipFile(folder / f"HomeMate-{archive}.zip") as zipped:
            assert set(zipped.namelist()) == {base + suffix for base in files}
            assert zipped.testzip() is None
    print("Maximum change, last two meshes (%)", {k: round(x, 2) for k, x in changes.items()})
    print(f"{len(rows)} solves, 1 support variant, {len(study['calculix'])} independent comparisons")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without the -O flag to enable verification.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=HERE)
    main(parser.parse_args().directory)
