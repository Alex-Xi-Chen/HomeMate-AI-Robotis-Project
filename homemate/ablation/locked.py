"""Follow-up experiment controlling stochastic MoveIt paths within each layout.

No model decision is overridden. Only an identical start and joint goal can
reuse a path, and only in a freshly reset copy of that same static worktop.
"""

from __future__ import annotations

import argparse
import copy
import json
import zipfile

import numpy as np

from ..manipulation.model import NAMES
from ..rgbd.audit import digest, require
from .audit import outputs, training, validate
from .protocol import MODES, REPORT, RUNS
from .scene import fixtures
from .statistics import summarize

OUT = RUNS.parent / "locked"


class MatchedPlanner:
    def __init__(self, planner):
        self.solve = planner.solve
        self.state = planner.state
        self.update_scene = planner.update_scene
        self.planner = planner
        self.paths = {}
        self.messages = {}
        self.used = []

    def plan(self, angles, goal):
        from ..manipulation.trajectory import decode

        key = (*map(float, angles), *(float(goal.joint_positions[j]) for j in NAMES))
        if key not in self.messages:
            msg = self.planner.plan(angles, goal)
            times, positions = decode(msg)
            payload = {
                "start": list(key[:6]),
                "goal": list(key[6:]),
                "times": times.tolist(),
                "positions": positions.tolist(),
            }
            signature = digest(
                json.dumps(payload, sort_keys=True, allow_nan=False).encode()
            )
            self.paths[signature] = payload
            self.messages[key] = (signature, msg)
        signature, msg = self.messages[key]
        self.used.append(signature)
        return copy.deepcopy(msg)


def run(shard, shards, *, out=OUT, cases=None):
    import torch

    from ..cross.features import Encoders
    from ..manipulation.planner import Planner
    from ..rgbd.benchmark import trial
    from .perception import AlignedDetector

    if not 0 <= shard < shards:
        raise ValueError("Invalid shard")
    torch.set_num_threads(1)
    encoders = Encoders()
    models = {m: AlignedDetector(m, encoders=encoders) for m in MODES}
    out.mkdir(exist_ok=True, parents=True)
    if cases is None:
        cases = fixtures()
    planner = Planner()
    try:
        for i, (name, case) in enumerate(cases.items()):
            if i % shards != shard:
                continue
            matched = MatchedPlanner(planner)
            rows = {}
            for mode in MODES if i % 2 else reversed(MODES):
                matched.used = []
                trace = []
                row = trial(models[mode], matched, case, name, out, trace=trace)
                row["plan_hashes"] = matched.used
                row["trace_sha256"] = digest(np.array(trace, dtype="<f8").tobytes())
                rows[mode] = row
            rows["paths"] = matched.paths
            (out / f"{name}.json").write_text(json.dumps(rows, allow_nan=False) + "\n")
            print("matched", name, *(rows[m]["outcome"] for m in MODES), flush=True)
    finally:
        planner.close()


def pack():
    with zipfile.ZipFile(
        REPORT / "locked.zip", "w", compression=zipfile.ZIP_DEFLATED
    ) as z:
        for name in fixtures():
            z.write(OUT / f"{name}.json", f"{name}.json")


def verify_motion(pair):
    paths = pair["paths"]
    for signature, payload in paths.items():
        require(
            signature
            == digest(json.dumps(payload, sort_keys=True, allow_nan=False).encode()),
            "Plan hash",
        )
        times, positions = (
            np.asarray(payload["times"]),
            np.asarray(payload["positions"]),
        )
        require(
            len(times) >= 2
            and times[0] == 0
            and (np.diff(times) > 0).all()
            and positions.shape == (len(times), 6)
            and np.isfinite(positions).all(),
            "Invalid segment",
        )
    for m in MODES:
        r = pair[m]
        require(
            len(r["plan_hashes"]) == r["segments"]
            and set(r["plan_hashes"]) <= set(paths),
            "Missing plan",
        )
    a, b = pair["self"], pair["cross"]
    same = a["observation"]["pose"] == b["observation"]["pose"]
    if same:
        require(
            a["plan_hashes"] == b["plan_hashes"]
            and a["trace_sha256"] == b["trace_sha256"]
            and a["series"] == b["series"]
            and a["outcome"] == b["outcome"],
            "Motion mismatch",
        )
    return same


def verify():
    hashes = training()
    rows, records = [], []
    same_commands = identical_paths = 0
    with (
        zipfile.ZipFile(REPORT / "paired.zip") as original,
        zipfile.ZipFile(REPORT / "locked.zip") as z,
    ):
        for name, case in fixtures().items():
            pair = json.loads(z.read(f"{name}.json"))
            for m in MODES:
                r = pair[m]
                ref = json.loads(original.read(f"{m}/{name}.json"))
                rows.append(validate(r, m, name, case, ref["input_sha256"], hashes[m]))
                require(
                    r["observation"]["pose"] == ref["observation"]["pose"],
                    "Different command across experiments",
                )
            if verify_motion(pair):
                same_commands += 1
                identical_paths += bool(pair["self"]["segments"])
            records.append(pair)
    summary = summarize(records)
    summary["checks"] = {
        "same_commands": same_commands,
        "identical_moving_pairs": identical_paths,
    }
    return rows, summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=("run", "pack", "check"))
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    a = p.parse_args()
    if a.task == "run":
        from ..rgbd.benchmark import setup

        setup(OUT)
        run(a.shard, a.shards)
    else:
        if a.task == "pack":
            pack()
        rows, summary = verify()
        for file, text in outputs(rows, summary).items():
            path = REPORT / ("locked-" + file)
            if a.task == "pack":
                path.write_text(text)
            else:
                require(path.read_text() == text, "Stale " + file)
        print(summary["overall"], summary["checks"])
