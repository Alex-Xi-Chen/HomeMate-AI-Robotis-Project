"""Rebuild paired success, physical checks, order sensitivity and timing evidence."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
from statistics import mean
from zipfile import ZipFile

from ..dispatch.manager import LETTERS, observe, select
from ..dispatch.report import check_choice, row_for, summarize
from ..dispatch.scenes import trials
from ..imitation.archive import records
from ..imitation.report import training
from ..rgbd.audit import require
from .geometry import diagnostics, verify_dock
from .manager import ANSWERS, adjusted, compact
from .order import ORIGINAL
from .order import verify as verify_order
from .profile import ARCHIVES
from .profile import verify as verify_timing
from .scenes import ROOT, cases
from .uncached import verify as verify_uncached


def check_new(mode, goal, rgb, frame, decision, *, order=tuple(LETTERS)):
    obs = observe(frame, rgb)
    require(
        mode == "auto"
        and frame["scan"] == decision["scan"]
        and decision["evidence"] == obs
        and decision["content"] == compact(goal, obs)
        and tuple(decision["candidates"]) == order,
        "semantic input",
    )
    scores = adjusted(decision["logits"])
    chosen = select(scores)
    require(
        decision["scores"] == scores
        and decision["selected"] == chosen
        and decision["answer"] == ANSWERS[chosen]
        and 0 < decision["dynamic_tokens"] < 24
        and 0 < decision["route_ms"] < math.inf
        and isinstance(decision["prefix_hit"], bool),
        "semantic decision",
    )


def read_group(key, seen):
    baseline = key == "before"
    group = trials() if baseline else cases()
    results = {}
    with ZipFile(ARCHIVES[key]) as z:
        require(
            set(group)
            == {n.split("/")[0] for n in z.namelist() if n.endswith("/result.json")},
            "archive coverage",
        )
        for name, (case, intent) in group.items():
            row, calls = row_for(
                z,
                "auto",
                name,
                case,
                intent,
                seen,
                verify_decision=check_choice if baseline else check_new,
            )
            r, trace, _ = records(z, name)
            require(
                r["team"].get("check_reach", False) == (not baseline), "release marker"
            )
            motion = verify_dock(r, trace)
            row.update(
                group=key if name in trials() else "extra",
                docked=int(bool(motion)),
                advance_mm=motion.get("advance_mm"),
                initial_reach_mm=motion.get("initial_reach_mm"),
                rescan_reach_mm=motion.get("rescan_reach_mm"),
                min_range_mm=motion.get("min_range_mm"),
                tokens=sum(d["dynamic_tokens"] for d in r["team"]["dispatches"]),
            )
            require(len(calls) <= 1, "unexpected retry")
            results[name] = row
    return results


def pair(before, after):
    changes = []
    # Rerun the previous policy and check that the original, independently
    # rescored observation sequence was the same before making comparisons.
    with ZipFile(ORIGINAL) as z, ZipFile(ARCHIVES["before"]) as old:
        for name, row in before.items():
            r = json.loads(z.read(name + "/result.json"))
            require(
                r["status"] == row["status"]
                and row["selected"]
                == "|".join(d["selected"] for d in r["team"]["dispatches"]),
                "original decision drift",
            )
            for i in range(1, row["frames"] + 1):
                key = f"inputs/{name}-{i}.npz"
                require(z.read(key) == old.read(key), "original RGB-D drift")
            new = after[name]
            require(
                row["first_stop"] == new["first_stop"]
                and row["expected"] == new["expected"]
                and row["observation_sha256"].split("|")
                == new["observation_sha256"].split("|")[: row["frames"]]
                and new["frames"] - row["frames"] == new["docked"],
                "unmatched scenes",
            )
            changes.append(
                {
                    "name": name,
                    "before": row["status"],
                    "after": new["status"],
                    "success_delta": new["pass_task"] - row["pass_task"],
                    "skill_changed": row["selected"] != new["selected"],
                }
            )
    return changes


def calculate():
    seen = training()
    before, after = (read_group(k, seen) for k in ARCHIVES)
    changes = pair(before, after)
    groups = {
        "before": list(before.values()),
        "after": [after[k] for k in before],
        "extra": [r for k, r in after.items() if k not in before],
    }
    aggregates = {}
    for key, group in groups.items():
        matched = [r for r in group if r["docked"]]
        aggregates[key] = {
            **summarize(group),
            "docked": len(matched),
            "minimum_laser_mm": min((r["min_range_mm"] for r in matched), default=None),
            "docked_deliveries": sum(r["correct_delivery"] for r in matched),
        }
    timing = json.loads((ROOT / "profile.json").read_text())
    samples = verify_timing(timing)
    order = verify_order(json.loads((ROOT / "order.json").read_text()), samples)
    common = [
        k
        for k, r in before.items()
        if r["correct_delivery"] and after[k]["correct_delivery"]
    ]
    matched = [
        item["decision"]
        for (name, group), item in samples.items()
        if group == "matched"
    ]
    out = {
        "groups": aggregates,
        "shared_deliveries": {
            "n": len(common),
            "before_mean_sim_s": round(mean(before[k]["sim_s"] for k in common), 4)
            if common
            else None,
            "after_mean_sim_s": round(mean(after[k]["sim_s"] for k in common), 4)
            if common
            else None,
        },
        "prior_check": {
            "n": len(matched),
            "unique_prompts": len({c["content"] for c in matched}),
            "raw_yes": sum(select(c["logits"]) == "smolvla" for c in matched),
            "changed": [
                name
                for (name, group), item in samples.items()
                if group == "matched"
                and select(item["decision"]["logits"]) != item["decision"]["selected"]
            ],
        },
        "uncached_ms": verify_uncached(
            json.loads((ROOT / "uncached.json").read_text()), samples
        ),
        "pairs": changes,
        "order": order,
        "diagnostics": diagnostics(seen),
        "timing": timing["summary"],
    }
    table = io.StringIO()
    writer = csv.DictWriter(
        table, fieldnames=list(next(iter(before.values()))), lineterminator="\n"
    )
    writer.writeheader()
    for rows in groups.values():
        writer.writerows(rows)
    return out, table.getvalue()


def report(write=False):
    data, table = calculate()
    for filename, content in (
        ("summary.json", json.dumps(data, indent=2, allow_nan=False) + "\n"),
        ("trials.csv", table),
    ):
        path = ROOT / filename
        if write:
            path.write_text(content)
        else:
            require(path.read_text() == content, filename)
    for key, r in data["groups"].items():
        print(
            key,
            r["pass_task"],
            "/",
            r["tasks"],
            "lifts",
            r["lifts"],
            "/",
            r["positive"],
            "docked",
            r["docked"],
            flush=True,
        )
    print(data["order"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    report(p.parse_args().write)
