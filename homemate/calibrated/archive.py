"""Archive seed-matched end-to-end trials and all perception frames."""

import argparse

from ..imitation.archive import save
from . import OUT, ROOT
from .scenes import trials

GROUPS = ("before", "after")
ARCHIVES = {key: ROOT / key / "auto.zip" for key in GROUPS}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "group", choices=(*GROUPS, "live", "both"), default="both", nargs="?"
    )
    group = parser.parse_args().group
    for k in GROUPS if group == "both" else (group,):
        save(
            "auto",
            OUT / k,
            names=(["dusk-express", "dusk-delicate"] if k == "live" else trials()),
            root=ROOT / k,
        )
