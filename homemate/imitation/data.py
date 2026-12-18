"""Lossless teacher archive and derivation of action chunks from verified grasps."""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import numpy as np

from ..ablation.archive import decode
from ..cross.protocol import valid_observation
from ..rgbd.audit import require
from .protocol import OUT, ROOT, SEEDS, chunk, designs, features


def pack(folder=OUT / "expert", dest=ROOT / "expert.zip"):
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as z:
        for split in SEEDS:
            for key, *_ in designs(split):
                with ZipFile(folder / (key + ".zip")) as source:
                    f = "inputs/" + key + ".npz"
                    z.writestr(f, source.read(f), compress_type=ZIP_STORED)
                z.write(folder / (key + ".json"), key + ".json")


def examples(split, path=ROOT / "expert.zip", detector=None):
    from ..team.inputs import check_frame

    with ZipFile(path) as z:
        for key, case, dock, camera in designs(split):
            r = json.loads(z.read(key + ".json"))
            frame = r["frame"]
            require(
                r["id"] == key
                and r["case"] == asdict(case)
                and r["spawn"] == list(dock)
                and frame["view"] == camera
                and valid_observation(frame),
                key,
            )
            check_frame(z, key, frame, detector)
            mcu = r["mcu"]
            require(
                mcu["stop_confirmed"]
                and mcu["mode"] == "SIL"
                and not mcu["crc_errors"]
                and not mcu["faults"],
                "SIL",
            )
            require(
                len(r["series"]) == r["ros"]["cmd_vel"] == r["ros"]["odom"] - 1
                and len(r["plans"]) == r["ros"]["arm/joint_trajectory"],
                "telemetry",
            )
            if r["outcome"] != "held":
                require(
                    not any(row[1] == "hold" for row in r["series"]),
                    "excluded held trial",
                )
                continue
            tail = r["series"][-10:]
            require(
                len(tail) == 10
                and all(
                    row[1] == "hold"
                    and row[3] > 0.515
                    and min(row[4:6]) >= 1
                    and row[6] == 0
                    and row[7] <= 10
                    for row in tail
                ),
                "teacher hold",
            )
            require(max(row[3] for row in r["series"]) >= 0.535, "teacher lift")
            require(
                all(p["final_error_rad"] < 0.015 for p in r["plans"]),
                "teacher tracking",
            )
            gap = frame["pose"]["gap_mm"]
            require(math.isclose(tail[-1][2], gap, abs_tol=0.2), "gap tracking")
            rgb, _, _, sha = decode(z, key)
            yield key, rgb, features(frame, r["joints"]), chunk(r["plans"], gap), sha


def arrays(split):
    keys, rgb, state, actions, hashes = zip(*examples(split), strict=True)
    return list(keys), np.stack(rgb), np.stack(state), np.stack(actions), list(hashes)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    if args.pack:
        pack()
    seen = set()
    for group in SEEDS:
        keys, _, _, _, hashes = arrays(group)
        require(
            len(set(hashes)) == len(keys) and not seen.intersection(hashes),
            "duplicate camera frame",
        )
        seen.update(hashes)
        print(group, len(keys), "held")
