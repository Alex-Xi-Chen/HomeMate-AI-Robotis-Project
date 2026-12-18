"""Package or verify the two recovery smoke tests, outside the parked trials."""

from __future__ import annotations

import argparse
import json
import zipfile

from ..autonomy.verify import validate
from ..rgbd.audit import require
from .protocol import MODES, REPORT, RUNS


def pack():
    folder = RUNS.parent / "smoke"
    with zipfile.ZipFile(
        REPORT / "delivery.zip", "w", compression=zipfile.ZIP_DEFLATED
    ) as z:
        for mode in MODES:
            for f in sorted((folder / mode / "recovery").iterdir()):
                if f.suffix in {".npz", ".png", ".json", ".jsonl"}:
                    z.write(f, f.relative_to(folder))


def check():
    with zipfile.ZipFile(REPORT / "delivery.zip") as z:
        result = {}
        for mode in MODES:
            root = zipfile.Path(z) / mode / "recovery"
            record = json.loads((root / "result.json").read_text())
            require(
                all(v["mode"] == mode for v in record["perception"]), "Wrong detector"
            )
            result[mode] = validate(root, "recovery")
            require(result[mode]["passed"], "Recovery failed")
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", action="store_true")
    a = p.parse_args()
    if a.pack:
        pack()
    text = json.dumps(check(), indent=2) + "\n"
    path = REPORT / "delivery.json"
    if a.pack:
        path.write_text(text)
    else:
        require(text == path.read_text(), "Stale delivery summary")
    print(text)
