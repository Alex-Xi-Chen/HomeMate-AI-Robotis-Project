"""Assemble reproducible tables and a compact archive from two solver runs."""

import argparse
import csv
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

TABLES = ("metrics.csv", "matched.csv", "checks.csv", "simulink.csv", "mujoco.csv")
FAMILIES = ("PID", "LQR", "MPC", "inverse", "matched_errors")
SERIES = [f"{family}_{k}.csv" for family in FAMILIES for k in range(1, 4)]
SHARED = SERIES + ["checks.csv", "metrics.csv", "matched.csv", "workspace.csv", "singularity.csv"]


def publish(source, octave, target):
    target.mkdir(exist_ok=True, parents=True)
    if not (source / "engine.txt").read_text().startswith("MATLAB "):
        raise ValueError("Use native hm_native output as source")
    if not (octave / "engine.txt").read_text().startswith("GNU Octave "):
        raise ValueError("Use GNU Octave output for independent comparison")
    rows = []
    for name in SHARED:
        a, b = (np.loadtxt(folder / name, delimiter=",", skiprows=1) for folder in (source, octave))
        np.testing.assert_allclose(a, b, rtol=0, atol=1e-7, equal_nan=False)
        index = np.unravel_index(np.argmax(abs(a - b)), a.shape)
        with (source / name).open(encoding="utf-8") as f:
            channel = next(csv.reader(f))[index[1]]
        rows.append([name, *a.shape, channel, abs(a - b)[index]])
    with (target / "octave.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["file", "rows", "columns", "max_error_column", "max_abs_error"])
        writer.writerows(rows)
    for name in (*TABLES, "HomeMateServo.slx", "Simulink.png"):
        shutil.copyfile(source / name, target / name)
    with ZipFile(target / "traces.zip", "w") as archive:

        def add(file, name):
            archive.writestr(ZipInfo(name), file.read_bytes(), compress_type=ZIP_DEFLATED)

        for name in SHARED + ["engine.txt", "ros2.csv", "jazzy.csv", "simulink.csv", "mujoco.csv"]:
            add(source / name, name)
        for name in ("engine.txt", "metrics.csv", "matched.csv"):
            add(octave / name, "octave/" + name)
        add(target / "octave.csv", "octave/comparison.csv")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("octave", type=Path)
    p.add_argument("target", type=Path)
    args = p.parse_args()
    publish(args.source, args.octave, args.target)
