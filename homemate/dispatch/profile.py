"""Warm single-process comparison of selection plus action generation on equal inputs."""

from __future__ import annotations

import json
import time
from contextlib import ExitStack
from zipfile import ZipFile

import numpy as np

from ..imitation.archive import pick_input
from ..imitation.assets import sha
from ..rgbd.audit import require
from .manager import LETTERS, Manager, dispatch
from .scenes import MODES, ROOT, trials


def summarize(rows):
    summary = {}
    for mode in MODES:
        samples = [s for s in rows if s["mode"] == mode]
        metrics = {}
        for key in ("route_ms", "compute_ms", "total_ms"):
            scores = [s[key] for s in samples]
            metrics[key] = {
                "median": round(float(np.median(scores)), 4),
                "mean": round(float(np.mean(scores)), 4),
                "p95": round(float(np.percentile(scores, 95)), 4),
            }
        summary[mode] = {"n": len(samples), **metrics}
    return summary


def references():
    return {mode: sha(ROOT / (mode + ".zip")) for mode in MODES}


def calls(z):
    for name in trials():
        r = json.loads(z.read(name + "/result.json"))
        for i, (call, choice) in enumerate(
            zip(r["team"]["inferences"], r["team"]["dispatches"], strict=True)
        ):
            yield name, i, r, call, choice


def verify_profile(data):
    require(
        data["archives"] == references()
        and data["threads"] == 1
        and data["warmups"] == 1,
        "profile sources",
    )
    with ZipFile(ROOT / "auto.zip") as z:
        expected = {(n, i): s["selected"] for n, i, _, _, s in calls(z)}
    seen = set()
    for item in data["samples"]:
        key = (item["scenario"], item["attempt"])
        mode = item["mode"]
        require(
            key in expected and mode in MODES and (key, mode) not in seen,
            "timing coverage",
        )
        seen.add((key, mode))
        require(
            item["selected"] == (expected[key] if mode == "auto" else mode)
            and (item["route_ms"] > 0 if mode == "auto" else item["route_ms"] == 0)
            and item["compute_ms"] > 0
            and item["total_ms"] == item["route_ms"] + item["compute_ms"],
            "timed skill",
        )
    require(
        len(seen) == len(expected) * len(MODES)
        and data["summary"] == summarize(data["samples"]),
        "missing timing samples",
    )


def measure():
    import torch

    from ..imitation.learning import Picker

    torch.set_num_threads(1)
    models = {m: Picker(m) for m in LETTERS}
    rows = []
    with ExitStack() as stack:
        archives = {m: stack.enter_context(ZipFile(ROOT / (m + ".zip"))) for m in MODES}
        manager = Manager()
        stack.callback(manager.close)
        z = archives["auto"]
        for j, (name, index, r, call, choice) in enumerate(calls(z)):
            rgb, frame, q = pick_input(z, name, r, call)
            if not j:
                first = dispatch("auto", manager, r["goal"], frame, rgb)
                require(not first["prefix_hit"], "expected cold prefix")
                cold = first["route_ms"]
                for picker in models.values():
                    picker.predict(rgb, frame, q)
            # Round-robin the three execution orders. Each policy receives the same archived frame.
            shift = j % len(MODES)
            for mode in MODES[shift:] + MODES[:shift]:
                decision = dispatch(mode, manager, r["goal"], frame, rgb)
                skill = decision["selected"]
                if mode == "auto":
                    require(
                        decision["prefix_hit"]
                        and skill == choice["selected"]
                        and all(
                            abs(decision["scores"][k] - choice["scores"][k]) < 0.005
                            for k in LETTERS
                        ),
                        "timed router replay",
                    )
                start = time.perf_counter()
                pred = models[skill].predict(rgb, frame, q)
                compute = (time.perf_counter() - start) * 1000
                reference = json.loads(archives[mode].read(name + "/result.json"))[
                    "team"
                ]["inferences"][index]
                require(
                    np.allclose(pred, reference["prediction"], atol=1e-5, rtol=1e-6),
                    "timed model replay",
                )
                route = decision["route_ms"]
                rows.append(
                    {
                        "scenario": name,
                        "attempt": index,
                        "mode": mode,
                        "selected": skill,
                        "route_ms": route,
                        "compute_ms": compute,
                        "total_ms": route + compute,
                    }
                )
            print("TIMED", name, choice["selected"], flush=True)
    data = {
        "archives": references(),
        "threads": 1,
        "warmups": 1,
        "first_route_ms": cold,
        "samples": rows,
        "summary": summarize(rows),
    }
    verify_profile(data)
    (ROOT / "profile.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(data["summary"]), flush=True)


if __name__ == "__main__":
    measure()
