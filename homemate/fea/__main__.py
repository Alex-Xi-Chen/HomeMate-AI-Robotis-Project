"""Solve the Rev B study, optionally export fields, drawings and the review report."""

import argparse
from pathlib import Path

from .cases import SIZES
from .study import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=Path("runs/fea"), help="Intermediate JSON and NPZ data"
    )
    parser.add_argument("--parts", nargs="+", choices=tuple(SIZES), help="Only solve these components")
    parser.add_argument("--report", type=Path, help="Export all seven results to this directory")
    parser.add_argument("--post-only", action="store_true", help="Use existing solutions in --out")
    parser.add_argument(
        "--ccx", help="Optional CalculiX executable for independent comparisons during export"
    )
    parser.add_argument("--font", type=Path, help="Static Chinese TrueType font for plots and PDF")
    args = parser.parse_args()
    if args.parts and (args.report or args.post_only):
        parser.error(
            "Use --parts for individual solves and --post-only --report DIR for the complete review"
        )
    if (args.ccx or args.post_only or args.font) and not args.report:
        parser.error("Provide --report DIR for post-processing")
    if not args.post_only:
        run(args.out, list(dict.fromkeys(args.parts or SIZES)))
    if args.report:
        from .release import export

        export(args.out, args.report, args.font, args.ccx)


if __name__ == "__main__":
    main()
