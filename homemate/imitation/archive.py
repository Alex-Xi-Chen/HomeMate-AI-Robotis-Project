"""Store complete policy evidence including one cold-start journal per trial."""

from __future__ import annotations

import argparse
import json
import sqlite3
from zipfile import ZIP_DEFLATED, ZipFile

from ..ablation.archive import decode
from ..team.report import pack
from .protocol import HEADS, OUT, POLICIES, ROOT, tests

GROUPS = tuple(f"{head}-{arm}" for head in HEADS for arm in POLICIES)


def records(z, name):
    data = json.loads(z.read(name + "/result.json"))
    rows = [json.loads(row) for row in z.read(name + "/trace.jsonl").splitlines()]
    plans = json.loads(z.read(name + "/plans.json"))["segments"]
    return data, rows, plans


def pick_input(z, name, data, call):
    index = next(
        i for i, f in enumerate(data["perception"]) if f["scan"] == call["scan"]
    )
    rgb = decode(z, f"{name}-{index + 1}")[0]
    return rgb, data["perception"][index], call["joints"]


def save(group, folder=OUT / "trials", *, names=None, root=ROOT):
    names = tuple(tests() if names is None else names)
    root.mkdir(parents=True, exist_ok=True)
    base = (folder / group).resolve()
    temp = root / (group + ".tmp")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED) as z:
        pack(z, base, names)
        for name in names:
            db = sqlite3.connect(
                (base / name / "world.sqlite").as_uri() + "?mode=ro", uri=True
            )
            try:
                journal = {
                    "episodes": db.execute(
                        "SELECT * FROM episodes ORDER BY id"
                    ).fetchall(),
                    "facts": db.execute(
                        "SELECT * FROM facts ORDER BY episode,step"
                    ).fetchall(),
                }
            finally:
                db.close()
            z.writestr(name + "/world.json", json.dumps(journal, allow_nan=False))
    temp.replace(root / (group + ".zip"))
    print("Archived", group, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", nargs="*")
    parser.add_argument(
        "--recovery", action="store_true", help="Pack the separate legacy recovery run"
    )
    args = parser.parse_args()
    if args.recovery:
        with ZipFile(ROOT / "recovery.zip", "w", compression=ZIP_DEFLATED) as z:
            pack(z, (OUT / "legacy-smoke" / "D").resolve(), ["recovery"])
        raise SystemExit(0)
    for g in args.groups or GROUPS:
        if g not in GROUPS:
            parser.error("Unknown group")
        save(g)
