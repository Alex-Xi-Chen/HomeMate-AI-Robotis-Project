"""Keep the exploratory lookalikes separate from both primary experiments."""

from __future__ import annotations

import argparse
import json
import zipfile

import numpy as np

from ..rgbd.audit import require
from .archive import decode, encode
from .audit import outputs, training, validate
from .challenge import OUT, challenges
from .locked import verify_motion
from .protocol import MODES, REPORT
from .statistics import eligibility, summarize


def pack():
    with zipfile.ZipFile(
        REPORT / "challenge.zip", "w", compression=zipfile.ZIP_DEFLATED
    ) as z:
        for name in challenges():
            key = f"inputs/{name}.npz"
            with np.load(OUT / key, allow_pickle=False) as frame:
                z.writestr(key, encode(frame), compress_type=zipfile.ZIP_STORED)
            z.write(OUT / f"{name}.json", f"{name}.json")


def verify():
    hashes = training()
    rows, records = [], []
    changes = []
    without_score = {"mug": [], "can": []}
    with zipfile.ZipFile(REPORT / "challenge.zip") as z:
        for name, case in challenges().items():
            _, _, _, sha = decode(z, name)
            pair = json.loads(z.read(f"{name}.json"))
            for m in MODES:
                rows.append(validate(pair[m], m, name, case, sha, hashes[m]))
            if not verify_motion(pair):
                changes.append(name)
            items = [pair[m]["observation"]["instances"] for m in MODES]
            for a, b in zip(*items, strict=True):
                require(
                    all(
                        a[k] == b[k]
                        for k in ("points", "bbox", "pose", "white_fraction")
                    ),
                    "Different instance",
                )
            if sum(eligibility(c) for c in items[0]) == 1:
                without_score[case.kind].append(name)
            records.append(pair)
    summary = summarize(records)
    summary["different_commands"] = changes
    summary["would_command_without_classifier"] = without_score
    return rows, summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", action="store_true")
    a = p.parse_args()
    if a.pack:
        pack()
    rows, summary = verify()
    for file, text in outputs(rows, summary).items():
        path = REPORT / ("challenge-" + file)
        if a.pack:
            path.write_text(text)
        else:
            require(path.read_text() == text, "Stale " + file)
    print(summary["overall"], summary["different_commands"])
