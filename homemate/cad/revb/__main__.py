"""Generate review drawings, STEP files, engineering schedules and the design record."""

import argparse
from pathlib import Path

from .drawings import drawings
from .export import export
from .loads import evaluate
from .model import poses
from .report import report
from .schedules import schedules
from .sweep import transition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/revb"))
    parser.add_argument("--font", type=Path, help="Static Chinese TrueType font to embed")
    parser.add_argument("--dwg", action="store_true", help="Also convert and verify R2000 DWG with LibreDWG")
    parser.add_argument(
        "--sweep", action="store_true", help="Check load cases, intermediate poses and jaw stroke"
    )
    args = parser.parse_args()
    home, lift = poses()
    export(args.out, home, lift)
    results = evaluate(home, lift)
    schedules(args.out, home, results)
    report(args.out, args.font, results)
    drawings(args.out, args.font, args.dwg)
    if args.sweep:
        transition()
    print(f"Rev B files written to {args.out}")


if __name__ == "__main__":
    main()
