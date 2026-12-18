"""Paired CPU replay on unchanged inputs, plus fresh post-docking observations."""

from __future__ import annotations

import json
import math
import time
from contextlib import ExitStack
from zipfile import ZipFile

import numpy as np

from ..dispatch.manager import LETTERS, Manager
from ..dispatch.manager import dispatch as baseline
from ..dispatch.profile import calls
from ..imitation.archive import pick_input
from ..imitation.assets import sha
from ..rgbd.audit import require
from .manager import SemanticManager, dispatch
from .scenes import ROOT

ARCHIVES = {k: ROOT / k / "auto.zip" for k in ("before", "after")}


def stats(values):
    return {
        "median": round(float(np.median(values)), 4),
        "mean": round(float(np.mean(values)), 4),
        "p95": round(float(np.percentile(values, 95)), 4),
    }


def summarize(items):
    result = {}
    for group in ("before", "matched", "after"):
        part = [
            r
            for r in items
            if r["group"] == group
            or group == "after"
            and r["group"] == "matched"
            and r["shared"]
        ]
        summary = {
            "n": len(part),
            "smolvla": sum(x["decision"]["selected"] == "smolvla" for x in part),
        }
        for key in ("route_ms", "compute_ms", "total_ms", "dynamic_tokens"):
            values = [
                r["decision"][key] if key in r["decision"] else r[key] for r in part
            ]
            summary[key] = stats(values)
        result[group] = summary
    return result


def index(z):
    result = {}
    for name, i, r, call, choice in calls(z):
        require(not i and name not in result, "multiple pick attempts")
        result[name] = (r, call, choice)
    return result


def same_input(a, b):
    return (
        np.array_equal(a[0], b[0])
        and all(a[1][k] == b[1][k] for k in ("view", "pose", "instances", "odom"))
        and np.array_equal(a[2], b[2])
    )


def sources():
    return {k: sha(p) for k, p in ARCHIVES.items()}


def verify(data):
    from ..dispatch.report import check_choice
    from .report import check_new

    require(
        data["archives"] == sources()
        and data["threads"] == data["warmups"] == 1
        and all(
            math.isfinite(data["cold_ms"][k]) and data["cold_ms"][k] > 0
            for k in ("before", "matched")
        ),
        "timing sources",
    )
    recorded = {(x["name"], x["group"]): x for x in data["samples"]}
    with ZipFile(ARCHIVES["before"]) as a, ZipFile(ARCHIVES["after"]) as b:
        pre, post = index(a), index(b)
        n = 0
        for name, (r, c, _) in pre.items():
            current, other, _ = post[name]
            x = pick_input(a, name, r, c)
            y = pick_input(b, name, current, other)
            shared = same_input(x, y)
            for group in (
                ("before", "matched") if shared else ("before", "matched", "after")
            ):
                n += 1
                item = recorded[name, group]
                choice = item["decision"]
                rgb, frame, _q = y if group == "after" else x
                verifier = check_choice if group == "before" else check_new
                verifier("auto", r["goal"], rgb, frame, choice)
                require(
                    item["shared"] == shared
                    and choice["prefix_hit"]
                    and item["compute_ms"] > 0
                    and math.isfinite(item["total_ms"])
                    and item["total_ms"] == item["compute_ms"] + choice["route_ms"]
                    and np.isfinite(item["prediction"]).all()
                    and np.shape(item["prediction"]) == (4, 7),
                    "timing values",
                )
                if shared or group != "matched":
                    _, call, ref = (pre if group == "before" else post)[name]
                    require(
                        ref["selected"] == choice["selected"]
                        and ref["dynamic_tokens"] == choice["dynamic_tokens"]
                        and all(
                            abs(ref["scores"][k] - choice["scores"][k]) < 0.005
                            for k in LETTERS
                        )
                        and np.allclose(
                            item["prediction"], call["prediction"], rtol=1e-6, atol=1e-5
                        ),
                        "timing output mismatch",
                    )
    require(
        n == len(recorded) == len(data["samples"])
        and data["summary"] == summarize(data["samples"]),
        "timing coverage",
    )
    return recorded


def run():
    import torch

    from ..imitation.learning import Picker

    torch.set_num_threads(1)
    models = {k: Picker(k) for k in LETTERS}
    samples = []
    cold = {}
    with ExitStack() as stack:
        a, b = [stack.enter_context(ZipFile(p)) for p in ARCHIVES.values()]
        pre, post = index(a), index(b)
        net = Manager()
        stack.callback(net.close)
        new = SemanticManager()
        stack.callback(new.close)
        for i, (name, (r, call, _)) in enumerate(pre.items()):
            cur, c, _ = post[name]
            x = pick_input(a, name, r, call)
            y = pick_input(b, name, cur, c)
            shared = same_input(x, y)
            if not i:
                for group, fn, manager in (
                    ("before", baseline, net),
                    ("matched", dispatch, new),
                ):
                    first = fn("auto", manager, r["goal"], x[1], x[0])
                    require(not first["prefix_hit"], "unexpected prefix cache")
                    cold[group] = first["route_ms"]
                for picker in models.values():
                    picker.predict(*x)
            pair = [("before", baseline, net, x), ("matched", dispatch, new, x)]
            if i % 2:
                pair.reverse()
            if not shared:
                pair.append(("after", dispatch, new, y))
            for group, fn, manager, (rgb, frame, q) in pair:
                decision = fn("auto", manager, r["goal"], frame, rgb)
                start = time.perf_counter()
                pred = models[decision["selected"]].predict(rgb, frame, q)
                dt = (time.perf_counter() - start) * 1000
                samples.append(
                    {
                        "name": name,
                        "group": group,
                        "shared": shared,
                        "decision": decision,
                        "compute_ms": dt,
                        "total_ms": decision["route_ms"] + dt,
                        "prediction": pred.tolist(),
                    }
                )
            print("TIMED", name, "shared" if shared else "plus rescan", flush=True)
    data = {
        "archives": sources(),
        "threads": 1,
        "warmups": 1,
        "cold_ms": cold,
        "samples": samples,
        "summary": summarize(samples),
    }
    verify(data)
    (ROOT / "profile.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(data["summary"]), flush=True)


if __name__ == "__main__":
    run()
