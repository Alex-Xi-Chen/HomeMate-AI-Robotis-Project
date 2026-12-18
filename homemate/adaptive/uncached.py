"""Measure full-prompt selection when navigation evicts the skill prefix."""

from __future__ import annotations

import json
import math
from contextlib import ExitStack
from zipfile import ZipFile

from ..dispatch.manager import LETTERS, Manager
from ..dispatch.manager import dispatch as baseline
from ..imitation.archive import pick_input
from ..imitation.assets import sha
from ..rgbd.audit import require
from .manager import SemanticManager, dispatch
from .profile import ARCHIVES, index, stats
from .scenes import ROOT

GROUPS = ("before", "matched")


def summarize(items):
    return {
        key: stats([x["route_ms"] for x in items if x["group"] == key])
        for key in GROUPS
    }


def verify(data, reference):
    items = data["samples"]
    pairs = {(x["name"], x["group"]) for x in items}
    require(
        data["archive"] == sha(ARCHIVES["before"])
        and data["threads"] == data["warmups"] == 1
        and len(items) == len(pairs)
        and pairs == {key for key in reference if key[1] in GROUPS}
        and data["summary_ms"] == summarize(items),
        "uncached coverage",
    )
    for item in items:
        group = item["group"]
        choice = reference[item["name"], group]["decision"]
        require(
            item["prefix_hit"] is False
            and item["selected"] == choice["selected"]
            and item["dynamic_tokens"] == choice["dynamic_tokens"]
            and 0 < item["route_ms"] < math.inf
            and data["prefix_tokens"][group] > 0
            and all(
                abs(item["scores"][k] - choice["scores"][k]) < 0.005 for k in LETTERS
            ),
            "uncached selection",
        )
    return data["summary_ms"]


def run():
    samples = []
    with ExitStack() as stack:
        z = stack.enter_context(ZipFile(ARCHIVES["before"]))
        nets = {
            "before": (Manager(), baseline),
            "matched": (SemanticManager(), dispatch),
        }
        for net, _ in nets.values():
            stack.callback(net.close)
        lengths = {k: len(net.prefix) for k, (net, _) in nets.items()}
        for i, (name, (r, c, _)) in enumerate(index(z).items()):
            rgb, frame, _ = pick_input(z, name, r, c)
            for group in GROUPS[::-1] if i % 2 else GROUPS:
                net, fn = nets[group]
                if not i:
                    fn("auto", net, r["goal"], frame, rgb)
                net.engine.reset()
                score = fn("auto", net, r["goal"], frame, rgb)
                sample = {
                    k: score[k]
                    for k in (
                        "prefix_hit",
                        "route_ms",
                        "selected",
                        "scores",
                        "dynamic_tokens",
                    )
                }
                samples.append({"name": name, "group": group, **sample})
            print("FULL", name, flush=True)
    data = {
        "archive": sha(ARCHIVES["before"]),
        "threads": 1,
        "warmups": 1,
        "prefix_tokens": lengths,
        "samples": samples,
        "summary_ms": summarize(samples),
    }
    timings = json.loads((ROOT / "profile.json").read_text())
    ref = {(r["name"], r["group"]): r for r in timings["samples"]}
    verify(data, ref)
    (ROOT / "uncached.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )
    print(lengths, data["summary_ms"], flush=True)


if __name__ == "__main__":
    run()
