"""Offline consistency checks for the published L01 results. Standard library only."""

import csv
import json
import math
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MODELS = ("B", "S4R")
POSES = ("PRE", "HOME", "LIFT", "REACH", "TILT")
CYCLES = {"LIFT": 800000, "REACH": 150000, "TILT": 50000}


def table(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def near(a, b):
    if not math.isclose(float(a), float(b), rel_tol=1e-8, abs_tol=1e-7):
        raise ValueError(f"Mismatch {a} vs {b}")


def validate_contacts(rows, case, group):
    assert len(rows) == 72
    area = sum(float(r["area_mm2"]) for r in rows)
    result = case[group]
    near(area, result["area_mm2"])
    near(max(float(r["p_MPa"]) for r in rows), result["pressure_MPa"])
    near(sum(float(r["area_mm2"]) * float(r["p_MPa"]) for r in rows), result["normal_N"])
    for key, target in (("open", "open_fraction"), ("at_limit", "limit_fraction")):
        near(sum(float(r["area_mm2"]) * int(r[key]) for r in rows) / area, result[target])
    for r in rows:
        normal, tangential, gap = (float(r[k]) for k in ("p_MPa", "tau_MPa", "gap_um"))
        near(normal, 20 * max(-gap, 0))
        assert 0 <= tangential <= 0.14 * normal + 1e-6
        assert int(r["open"]) == int(normal < 1e-7)
        assert int(r["at_limit"]) == int(normal >= 1e-7 and tangential >= 0.14 * normal - 1e-7)
    # The J1 flange also supports external weight. The J2 normal is horizontal.
    end = 6 if group == "J1O" else 18
    start = 0 if group == "J1O" else 6
    extra = case["body_N"] - case["force_N"][2] if start == 0 else case["force_N"][1]
    near(result["normal_N"], sum(case["tensions_N"][start:end]) + extra)


def validate_model(name, m, loads, bolts, patches):
    assert m["cells"] == 144 and m["solver"]["states"] == 153
    assert tuple(m["cases"]) == POSES
    for pose, case in m["cases"].items():
        assert case["balance_N"] < 1e-4 and case["balance_Nmm"] < 0.01
        assert case["gap_error_mm"] < 1e-7 and case["work_relative_error"] < 1e-6
        near(math.hypot(*case["axis_xyz_mm"]), case["axis_mm"])
        summary = next(r for r in loads if r["case"] == pose and r["design"] == name)
        for k in ("axis_mm", "max_mm", "total_peak_MPa", "increment_p99_MPa"):
            near(summary[k], case[k])
        for group in ("J1O", "J2S"):
            rows = [
                r
                for r in patches
                if r["design"] == name and r["case"] == pose and r["group"] == group
            ]
            validate_contacts(rows, case, group)
    fatigue = m["fatigue"]
    near(max(fatigue[p]["goodman_MPa"] for p in CYCLES), fatigue["goodman_MPa"])
    for pose, n in CYCLES.items():
        f = fatigue[pose]
        assert n == f["cycles"]
        near(f["amplitude_MPa"] / (1 - f["mean_tensile_MPa"] / 566), f["goodman_MPa"])
    near(fatigue["goodman_MPa"] / fatigue["reference_MPa"], fatigue["utilization"])
    selected = [b for b in bolts if b["design"] == name]
    assert len(selected) == 18
    for i, b in enumerate(selected):
        near(b["PRE_N"], float(b["torque_Nm"]) * 1000 / (0.2 * (5 if i < 6 else 3)))
        for pose in POSES:
            near(b[pose + "_N"], m["cases"][pose]["tensions_N"][i])
        damage = sum(
            n / 2e6 * (float(b[pose + "_range_MPa"]) / 50) ** 3 for pose, n in CYCLES.items()
        )
        near(damage, fatigue["bolt_D"][i])
        near(damage, b["D_index"])
    sens = m["sensitivity"]
    assert len(sens) == 8 and all(v["solver"]["max_residual_N"] < 1e-6 for v in sens.values())
    near(sens["nominal"]["axis_mm"], m["cases"]["REACH"]["axis_mm"])
    print(
        f"{name:4}  REACH {m['cases']['REACH']['axis_mm']:.5f} mm   Goodman {fatigue['goodman_MPa']:.3f} MPa"
    )


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    stats = json.loads((HERE / "study.json").read_text(encoding="utf-8"))
    geom = json.loads((HERE / "geometry.json").read_text(encoding="utf-8"))
    assert len(geom["shoulder_pairs"]) == 13 and geom["assembly_solids"] == 248
    loads, bolts, patches = map(table, ("comparison.csv", "bolts.csv", "contact.csv"))
    assert [len(loads), len(bolts), len(patches)] == [10, 36, 1440]
    assert len(table("screen.csv")) == 32
    for key, m in stats.items():
        assert m["name"] == key and m["solver"]["max_residual_N"] < 1e-6
        assert m["cells"] == (576 if key.endswith("r2") else 144)
        assert m["quality"] > 0 and abs(m["volume_error"]) < 0.03
    with ZipFile(HERE / "L01-VTU.zip") as archive:
        assert archive.testzip() is None
        for name in MODELS:
            m = stats[name + "-extra"]
            near(geom[name]["mass_g"], m["mass_g"])
            assert geom[name]["envelopes"] == 24
            validate_model(name, m, loads, bolts, patches)
            header = archive.read(f"L01-{name}-REACH.vtu")[:6000]
            for token in (
                f'NumberOfPoints="{m["nodes"]}"',
                f'NumberOfCells="{m["elements"]}"',
                "Goodman_max_MPa",
                "VM_increment_MPa",
                "Motion_mm",
                "Miner_index",
            ):
                assert token.encode() in header
    for pose in POSES:
        for key in ("force_N", "moment_Nmm"):
            assert stats["B-extra"]["cases"][pose][key] == stats["S4R-extra"]["cases"][pose][key]
    print("OK   10 states, 36 fastener records, 1440 contact cells, 2 VTU files")


if __name__ == "__main__":
    main()
