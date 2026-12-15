"""Emit component transforms in SOLIDWORKS IMathTransform order."""

import csv
from pathlib import Path
from shutil import copyfile

from .assembly import MM


def matrix(loc):
    # SOLIDWORKS stores the three local axes as rows, then translation
    # in metres. Open Cascade stores the same axes as columns.
    tr = loc.wrapped.Transformation()
    axes = [tr.Value(r, c) for c in (1, 2, 3) for r in (1, 2, 3)]
    origin = [tr.Value(r, 4) / MM for r in (1, 2, 3)]
    return [*axes, *origin, 1, 0, 0, 0]


def export_placements(out, home, lift):
    copyfile(Path(__file__).with_name("HomeMate.bas"), out / "HomeMate.bas")
    for name, parts in (("HM01-Home", home), ("HM02-Lift", lift)):
        with (out / f"{name}.csv").open("w", newline="", encoding="ascii") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "part",
                    "RGB",
                    "Xx",
                    "Xy",
                    "Xz",
                    "Yx",
                    "Yy",
                    "Yz",
                    "Zx",
                    "Zy",
                    "Zz",
                    "tx_m",
                    "ty_m",
                    "tz_m",
                    "scale",
                    "n",
                    "o",
                    "p",
                ]
            )
            for item in parts:
                writer.writerow([item.code, item.color[1:], *(f"{v:.14f}" for v in matrix(item.loc))])
