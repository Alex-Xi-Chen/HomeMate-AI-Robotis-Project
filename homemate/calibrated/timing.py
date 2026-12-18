"""Rebuild the service timeline and verify every paired answer against MuJoCo."""

from __future__ import annotations

import csv
import io
import json
import math
from contextlib import ExitStack
from zipfile import ZipFile

import numpy as np

from ..adaptive.profile import stats
from ..dispatch.manager import LETTERS
from ..imitation.assets import sha
from ..rgbd.audit import require
from ..team.inputs import compare
from .archive import ARCHIVES
from .fit import MODEL
from .parallel import BURST, METHODS, WORKERS, schedule
from .scenes import trials


def timeline(waves):
    for wave_id, wave in enumerate(waves):
        for s in wave["samples"]:
            a, b, c, d, e = s["stamps_ns"]
            done = s["received_ns"]
            decision = s["choice"]
            yield {
                "wave": wave_id,
                "repeat": wave["repeat"],
                "method": wave["method"],
                "name": s["name"],
                "slot": s["position"],
                "worker": s["worker"],
                "chosen": decision["selected"] if decision else "",
                "frames": len(s["observations"]),
                "admission_ms": a / 1e6,
                "search_ms": (b - a) / 1e6,
                "perception_ms": (c - b) / 1e6,
                "dispatch_ms": (d - c) / 1e6,
                "action_ms": (e - d) / 1e6,
                "return_ms": (done - e) / 1e6,
                "service_ms": (e - a) / 1e6,
                "e2e_ms": done / 1e6,
            }


def table(waves):
    rows = list(timeline(waves))
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def summarize(waves):
    records = list(timeline(waves))
    summary = {}
    for key in METHODS:
        items = [x for x in records if x["method"] == key]
        acted = [s for s in items if s["chosen"]]
        duration = (
            sum(
                max(r["received_ns"] for r in w["samples"])
                for w in waves
                if w["method"] == key
            )
            / 1e9
        )
        measures = {
            m: stats([r[m] for r in items])
            for m in (
                "admission_ms",
                "perception_ms",
                "service_ms",
                "return_ms",
                "e2e_ms",
            )
        }
        for m in ("dispatch_ms", "action_ms", "e2e_ms"):
            measures["picks_" + m] = stats([r[m] for r in acted])
        summary[key] = {
            "n": len(items),
            "actions": len(acted),
            "frames": sum(r["frames"] for r in items),
            "busy_s": round(duration, 4),
            "requests_s": round(len(items) / duration, 5),
            "rounds": [
                stats([r["e2e_ms"] for r in items if r["repeat"] == i])
                for i in range(2)
            ],
            **measures,
        }
    return summary


def compare_decision(s, r, method):
    require(s["station"] == r["events"][0]["tool"], "search drift")
    for a, f in zip(s["observations"], r["perception"], strict=True):
        compare(a, {k: f[k] for k in ("scan", "ok", "pose")}, "recomputed view")
    calls = r["team"]["inferences"]
    d = s["choice"]
    if not calls:
        require(d is None and s["prediction"] is None, "action on abstention")
        return
    expected = r["team"]["dispatches"][0]
    require(
        len(calls) == 1
        and d is not None
        and d["selected"] == expected["selected"]
        and d["scan"] == expected["scan"]
        and d["content"] == expected["content"]
        and d["evidence"] == expected["evidence"]
        and 0 < d["route_ms"] < math.inf
        and all(abs(d["scores"][k] - expected["scores"][k]) < 0.005 for k in LETTERS),
        "skill mismatch",
    )
    if method == "after":
        require(
            d["source"] == "compiled" and d["logits"] == expected["logits"],
            "compiled output",
        )
    else:
        require(
            d["prefix_hit"] == (method == "before")
            and d["dynamic_tokens"]
            == (expected["dynamic_tokens"] if method == "before" else 0),
            "unexpected cache condition",
        )
    require(
        np.shape(s["prediction"]) == (4, 7)
        and np.allclose(s["prediction"], calls[0]["prediction"], atol=1e-5, rtol=1e-6),
        "action drift",
    )


def verify(data):
    require(
        data["workers"] == WORKERS
        and data["threads"] == 1
        and data["burst"] == BURST
        and data["source"] == sha(ARCHIVES["before"])
        and data["model"] == sha(MODEL),
        "profile source",
    )
    expected = [(i, names, k) for i, names, methods in schedule() for k in methods]
    with ExitStack() as stack:
        archives = {k: stack.enter_context(ZipFile(p)) for k, p in ARCHIVES.items()}
        runs = {
            (k, n): json.loads(z.read(f"{n}/result.json"))
            for k, z in archives.items()
            for n in trials()
        }
        for wave, (i, names, k) in zip(data["waves"], expected, strict=True):
            items = wave["samples"]
            require(
                wave["method"] == k
                and wave["repeat"] == i
                and sorted(r["position"] for r in items) == list(range(BURST)),
                "wave schedule",
            )
            last = 0
            done = [0] * WORKERS
            for sample in items:
                pos = sample["position"]
                w = sample["worker"]
                require(
                    w == pos % WORKERS and names[pos] == sample["name"],
                    "worker assignment",
                )
                a, b, c, d, e = sample["stamps_ns"]
                final = sample["received_ns"]
                require(
                    0 < a <= b < c <= d <= e <= final
                    and final >= last
                    and a >= done[w]
                    and math.isfinite(final),
                    "noncausal profile",
                )
                done[w] = e
                last = final
                compare_decision(
                    sample, runs["after" if k == "after" else "before", names[pos]], k
                )
    summary = summarize(data["waves"])
    require(summary == data["summary"], "profile summary")
    return summary


def matched(waves):
    """Keep the worker, position and round fixed. Never pool unrelated medians."""
    lookup = {(r["method"], r["repeat"], r["name"]): r for r in timeline(waves)}
    contrasts = {}
    for left, right in (
        ("before", "compiled"),
        ("compiled", "after"),
        ("before", "after"),
    ):
        parts = {
            k: []
            for k in ("all", "switched", "unchanged", "declined", "first", "queued")
        }
        for (method, i, name), a in lookup.items():
            if method != left:
                continue
            b = lookup[right, i, name]
            require(
                a["slot"] == b["slot"]
                and a["worker"] == b["worker"]
                and bool(a["chosen"]) == bool(b["chosen"]),
                "unpaired service time",
            )
            action = (
                "declined"
                if not a["chosen"]
                else "unchanged"
                if a["chosen"] == b["chosen"]
                else "switched"
            )
            slot = "first" if a["slot"] < WORKERS else "queued"
            for k in ("all", action, slot):
                parts[k].append(a["e2e_ms"] - b["e2e_ms"])
        contrasts[left + "_vs_" + right] = {
            k: {"n": len(ds), "faster": sum(d > 0 for d in ds), "saved_ms": stats(ds)}
            for k, ds in parts.items()
            if ds
        }
    return contrasts
