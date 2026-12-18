"""Pack the new runs and the matched rerun of the previous controller."""

from __future__ import annotations

import argparse

from ..dispatch.scenes import trials
from ..imitation.archive import save
from .scenes import OUT, ROOT, cases


def pack(group):
    if group == "before":
        save("auto", OUT / "base", names=trials(), root=ROOT / group)
    elif group == "after":
        save("auto", OUT / "new", names=cases(), root=ROOT / group)
    elif group == "diagnostic":
        for source in ("pilot", "straight"):
            for skill in ("smolvla", "diffusion"):
                save(skill, OUT / source, names=["back-express"], root=ROOT / source)
    else:
        raise ValueError("unknown archive")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "group",
        choices=("before", "after", "diagnostic", "both"),
        default="both",
        nargs="?",
    )
    arg = p.parse_args()
    for name in ("before", "after") if arg.group == "both" else (arg.group,):
        pack(name)
