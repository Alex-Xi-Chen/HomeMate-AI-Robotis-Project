"""Derive paired task, grasp and timing statistics from recorded simulation evidence."""

from __future__ import annotations

import argparse
import csv
import io
import json
from statistics import mean
from zipfile import ZipFile

import numpy as np

from ..ablation.archive import decode
from ..imitation.report import evaluate, training
from ..rgbd.audit import require
from .clearance import check_logs, compare_all
from .kinematics import endpoints
from .manager import LETTERS, observe, prompt, select
from .scenes import GOALS, MODES, REQUESTS, ROOT, layouts, trials


def check_choice(mode, goal, rgb, frame, choice):
    require(choice["scan"] == frame["scan"], "unbound frame")
    if mode in LETTERS:
        require(
            choice == {"scan": frame["scan"], "selected": mode, "route_ms": 0.0},
            "fixed policy changed",
        )
        return
    measured = observe(frame, rgb)
    require(
        mode == "auto"
        and choice["evidence"] == measured
        and choice["content"] == prompt(goal, measured),
        "router input",
    )
    require(
        choice["selected"] == select(choice["scores"])
        and choice["route_ms"] > 0
        and isinstance(choice["prefix_hit"], bool)
        and choice["dynamic_tokens"] > 0,
        "router decision",
    )


def row_for(z, mode, name, case, intent, seen, *, verify_decision=check_choice):
    goal = GOALS[intent]
    row = evaluate(z, "llama-" + mode, name, case, seen, goal=goal)
    r = json.loads(z.read(name + "/result.json"))
    plans = json.loads(z.read(name + "/plans.json"))["segments"]
    trace = [json.loads(s) for s in z.read(name + "/trace.jsonl").splitlines()]
    check_logs(r, plans)
    # Sampled normal forces, not a continuous-time peak or a compliance guarantee.
    loaded = [
        x["arm"] for x in trace if x["phase"] in ("close", "lift", "stow", "carry")
    ]
    carry = [x["arm"] for x in trace if x["phase"] == "carry"]
    row["peak_pad_n"] = (
        round(
            max(a["contact_n"].get(k, 0) for a in loaded for k in ("pad_a", "pad_b")), 4
        )
        if carry
        else None
    )
    row["max_carry_tilt_deg"] = (
        round(max(a["tilt_deg"] for a in carry), 4) if carry else None
    )
    row["endpoint_max_mm"] = endpoints(r, trace)
    t = r["team"]
    gaps = [v for c in t["inferences"] for v in c.get("pad_clearance_mm", [])]
    row["min_clearance_mm"] = round(min(gaps), 4) if gaps else None
    choices = t["dispatches"]
    calls = t["inferences"]
    require(
        len(choices) == len(calls) and len(t["navigation_hits"]) == t["choices"],
        "decision count",
    )
    require(
        all(isinstance(hit, bool) for hit in t["navigation_hits"]),
        "invalid navigation cache log",
    )
    selected = []
    for choice, call in zip(choices, calls, strict=True):
        i, frame = next(
            (i, f)
            for i, f in enumerate(r["perception"], 1)
            if f["scan"] == call["scan"]
        )
        rgb = decode(z, f"{name}-{i}")[0]
        verify_decision(mode, goal, rgb, frame, choice)
        require(
            np.asarray(call["prediction"]).shape == (4, 7) and "planner_ms" not in call,
            "policy output",
        )
        selected.append(choice["selected"])
    route_ms = sum(d["route_ms"] for d in choices)
    row.update(
        group=mode,
        request=intent,
        layout=name.split("-")[0],
        selected="|".join(selected),
        routed=len(choices) if mode == "auto" else 0,
        diffusion=selected.count("diffusion"),
        smolvla=selected.count("smolvla"),
        route_ms=round(route_ms, 3) if choices else None,
        total_infer_ms=round(route_ms + sum(c["compute_ms"] for c in calls), 3)
        if choices
        else None,
        prefix_hits=sum(d.get("prefix_hit", False) for d in choices),
        nav_cache_hit=int(t["navigation_hits"][0]),
        view_changes=sum(e["tool"] == "change_view" for e in r["events"]),
        grip_vetoes=sum(
            e["tool"] == "grasp" and e["observation"]["event"] == "halt"
            for e in r["events"]
        ),
        skill_prompt=" | ".join(
            d["content"].replace("\n", " ") for d in choices if mode == "auto"
        ),
        score_difference="|".join(
            f"{d['scores']['smolvla'] - d['scores']['diffusion']:.6f}"
            for d in choices
            if mode == "auto"
        ),
    )
    return row, calls


def summarize(rows):
    pos = [r for r in rows if r["expected"] == "delivered"]
    called = [r for r in rows if r["action_calls"]]
    delivered = [r for r in rows if r["correct_delivery"]]
    totals = {
        k: sum(r[k] for r in rows)
        for k in (
            "pass_task",
            "correct_delivery",
            "false_pick",
            "false_delivery",
            "action_calls",
            "choices",
            "routed",
            "smolvla",
            "diffusion",
            "prefix_hits",
            "steps",
            "frames",
            "routes",
            "replans",
            "contacts",
            "segments",
            "samples",
            "view_changes",
            "grip_vetoes",
        )
    }
    totals.update(
        {k: sum(r[k] for r in pos) for k in ("attempts", "lifts", "first_lift")}
    )
    totals.update(
        tasks=len(rows),
        positive=len(pos),
        negative=len(rows) - len(pos),
        positive_calls=sum(r["action_calls"] for r in pos),
        positive_not_attempted=sum(not r["attempts"] for r in pos),
        mean_delivery_sim_s=round(mean(r["sim_s"] for r in delivered), 3)
        if delivered
        else None,
    )
    for k in ("peak_pad_n", "max_carry_tilt_deg", "placement_mm"):
        totals["mean_" + k] = (
            round(mean(r[k] for r in delivered), 4) if delivered else None
        )
    for k in ("route_ms", "generate_ms", "total_infer_ms"):
        totals["median_" + k] = (
            round(float(np.median([r[k] for r in called])), 3) if called else None
        )
    return totals


def paired(all_rows, outputs):
    # Same launch state, legal first tool, and identical RGB-D observations before the first pick.
    for name in trials():
        rows = [all_rows[m][name] for m in MODES]
        require(
            len({r["action_calls"] for r in rows}) == 1,
            "different number of skill calls",
        )
        first = rows[0]
        for row in rows[1:]:
            require(
                row["first_stop"] == first["first_stop"]
                and row["observation_sha256"] == first["observation_sha256"],
                "unpaired camera inputs",
            )
        for i, call in enumerate(outputs["auto"][name]):
            selected = rows[-1]["selected"].split("|")[i]
            ref = outputs[selected][name][i]
            require(
                np.allclose(call["joints"], ref["joints"], atol=1e-7, rtol=0)
                and np.allclose(
                    call["prediction"], ref["prediction"], atol=1e-5, rtol=1e-6
                ),
                "selected model did not produce these actions",
            )
    a = all_rows["auto"]
    switches = []
    for layout in layouts():
        x, y = (a[f"{layout}-{i}"] for i in REQUESTS)
        # A paired change of request is only meaningful when the sensor input is identical.
        if (
            x["action_calls"]
            and y["action_calls"]
            and x["observation_sha256"] == y["observation_sha256"]
        ):
            switches.append(
                {"layout": layout, "changed": x["selected"] != y["selected"]}
            )
    return switches


def calculate():
    seen = training()
    rows = {}
    predictions = {}
    result = {}
    for mode in MODES:
        rows[mode] = {}
        predictions[mode] = {}
        with ZipFile(ROOT / f"{mode}.zip") as z:
            for name, (case, intent) in trials().items():
                row, calls = row_for(z, mode, name, case, intent, seen)
                rows[mode][name] = row
                predictions[mode][name] = calls
        group = list(rows[mode].values())
        result[mode] = summarize(group)
        result[mode]["by_request"] = {
            k: summarize([r for r in group if r["request"] == k]) for k in REQUESTS
        }
    changes = paired(rows, predictions)
    data = {"modes": result, "same_view_requests": changes, "rear_edge": compare_all()}
    csvfile = io.StringIO()
    writer = csv.DictWriter(
        csvfile, fieldnames=list(next(iter(rows["auto"].values()))), lineterminator="\n"
    )
    writer.writeheader()
    for group in rows.values():
        writer.writerows(group.values())
    return data, csvfile.getvalue()


def report(write=False):
    data, table = calculate()
    for key, content in (
        ("trials.csv", table),
        ("summary.json", json.dumps(data, allow_nan=False, indent=2) + "\n"),
    ):
        path = ROOT / key
        if write:
            path.write_text(content)
        else:
            require(path.read_text() == content, key)
    for k, t in data["modes"].items():
        print(
            k,
            "success",
            t["pass_task"],
            "lifts",
            t["lifts"],
            "physical attempts",
            t["attempts"],
            "calls",
            t["action_calls"],
            "smolvla",
            t["smolvla"],
            "diffusion",
            t["diffusion"],
            flush=True,
        )
    if not write:
        from .order import verify_order
        from .profile import verify_profile

        verify_profile(json.loads((ROOT / "profile.json").read_text()))
        verify_order(json.loads((ROOT / "order.json").read_text()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    report(p.parse_args().write)
