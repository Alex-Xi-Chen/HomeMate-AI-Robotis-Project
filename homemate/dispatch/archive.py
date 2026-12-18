"""Archive each independent run without machine paths or unneeded databases."""

import argparse

from ..imitation.archive import save
from .scenes import MODES, ROOT, RUNS, trials

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=[*MODES, "all"], default="all")
    args = p.parse_args()
    for mode in MODES:
        if args.mode in ("all", mode):
            save(mode, RUNS, names=trials(), root=ROOT)
