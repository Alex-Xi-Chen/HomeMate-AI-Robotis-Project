"""Generate CAD deliverables in a directory separate from simulation assets."""

import argparse
from pathlib import Path

from .drawings import export_drawings
from .dwg import convert
from .export import export_models
from .solidworks import export_placements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/robot-cad"))
    parser.add_argument("--font", type=Path, help="Embed a Chinese TrueType font in the PDF")
    parser.add_argument("--dwg", action="store_true", help="Run LibreDWG dxf2dwg and dwg2dxf")
    args = parser.parse_args()
    home, lift = export_models(args.out)
    export_placements(args.out, home, lift)
    export_drawings(args.out, home, lift, args.font)
    if args.dwg:
        for stem in ("HM01-Home", "HM02-Gripper", "HM03-Index"):
            convert(args.out / (stem + ".dxf"))


if __name__ == "__main__":
    main()
