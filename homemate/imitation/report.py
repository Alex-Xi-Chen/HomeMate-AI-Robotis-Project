"""Offline checks of the paired trials. No ROS, model weights or network required."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from dataclasses import asdict
from statistics import mean, median
from zipfile import ZipFile

import numpy as np

from ..ablation.archive import decode
from ..autonomy.qwen import Qwen
from ..rgbd.audit import require
from ..team.audit import motion, replay, verify
from ..team.inputs import check_frame
from ..team.report import outcome
from ..team.scenes import cases
from .archive import GROUPS, records
from .assets import sha
from .data import arrays
from .motion import pick_path, validated
from .protocol import GOAL, PHASES, ROOT, SEEDS, tests
from .supervisor import LlamaSupervisor


def training():
    seen = set()
    ids = {}
    for split in SEEDS:
        keys, _, _, targets, hashes = arrays(split)
        require(
            len(set(hashes)) == len(keys) and not seen.intersection(hashes),
            "duplicate demonstration",
        )
        seen.update(hashes)
        ids[split] = keys
        if split == "train":
            scale = np.maximum(targets.std(0, ddof=1), [0.002] * 6 + [0.2])
        else:
            valid = targets
    for policy in ("smolvla", "diffusion"):
        d = json.loads((ROOT / (policy + ".json")).read_text())
        require(
            sha(ROOT / "expert.zip") == d["demo_sha256"]
            and sha(ROOT / "weights" / (policy + ".safetensors")) == d["weight_sha256"]
            and ids == d["splits"],
            "training provenance",
        )
        best = min(d["curve"], key=lambda v: v["normalized_mse"])
        err = np.abs(np.array(d["predicted"]) - valid)
        q = err[:, :, :6] * 1000
        checks = {
            "joint_mae_mrad": q.mean(),
            "joint_p95_mrad": np.percentile(q, 95),
            "joint_max_mrad": q.max(),
            "gap_mae_mm": err[:, 1:, 6].mean(),
            "normalized_mse": np.mean((err / scale) ** 2),
        }
        require(
            d["selected"] == best["step"]
            and all(np.isclose(val, best[k], atol=0.0001) for k, val in checks.items()),
            "validation metrics",
        )
    with ZipFile(ROOT / "expert.zip") as z:
        return {
            str(decode(z, key.removesuffix(".npz").split("/")[-1])[3])
            for key in z.namelist()
            if key.endswith(".npz")
        }


def checked_widths(r, rows, plans, arm):
    calls = r["team"]["inferences"]
    actions = [(i, e) for i, e in enumerate(r["events"]) if e["tool"] == "grasp"]
    gaps = []
    for (i, e), call in zip(actions, calls, strict=True):
        obs = e["observation"]["event"]
        before = r["events"][i - 1]["observation"]
        require(
            before["scan"] == call["scan"] and call["compute_ms"] > 0, "grasp input"
        )
        segments = plans[call["first_segment"] : call["last_segment"]]
        if obs == "halt":
            require(
                "outcome" not in call
                and not segments
                and e["observation"]["detail"]
                in {
                    "forearm_pad_clearance",
                    "inconsistent_width",
                    "unsafe_endpoint",
                    "joint_limits",
                    "unsafe_stow",
                    "arm_collision",
                    "invalid_chunk",
                },
                "unexplained halt",
            )
            continue
        require(
            obs == call["outcome"]
            and tuple(p["phase"] for p in segments)
            == PHASES[: 4 if obs == "lifted" else 2],
            "action boundary",
        )
        if arm == "moveit":
            require(
                "prediction" not in call
                and all("source" not in seg for seg in segments)
                and [op for op, _ in call["planner_ms"]]
                == ["solve", "plan", "solve", "plan", "solve", "plan", "plan"][
                    : 7 if obs == "lifted" else 4
                ]
                and sum(ms for _, ms in call["planner_ms"]) == call["compute_ms"],
                "planner trace",
            )
            gap = before["pose"]["gap_mm"]
        else:
            q, gap = validated(call["prediction"], before["pose"]["gap_mm"])
            require(
                call["gap_mm"] == gap
                and len(call["endpoint_error_m"]) == 3
                and max(call["endpoint_error_m"]) <= 0.012
                and "planner_ms" not in call
                and call["guard_ms"] > 0,
                "prediction checks",
            )
            for j, seg in enumerate(segments):
                times, knots = pick_path(
                    np.array(seg["positions"][0]),
                    q[j],
                    seg["phase"],
                    call.get("radial", False),
                )
                require(
                    seg["source"] == "learned"
                    and np.allclose(seg["times"], times)
                    and np.allclose(seg["positions"], knots, atol=1e-9, rtol=1e-8),
                    "trajectory substitution",
                )
        closing = [x for x in rows if x["step"] == e["step"] and x["phase"] == "close"]
        require(
            len(closing) >= 6
            and all(abs(x["h743"]["gap_mm"] - gap) < 0.16 for x in closing[-6:]),
            "jaw tracking",
        )
        gaps.append(gap)
    return gaps


def evaluate(z, group, name, case, seen, *, goal=GOAL):
    head, arm = group.split("-")
    r, rows, plans = records(z, name)
    t = r["team"]
    require(
        r["scenario"] == name
        and r["fixture"] == asdict(case)
        and r["goal"] == goal
        and (
            t["mode"],
            t["head"],
            t["controller"],
            t["threads"],
            t["hint"],
            t["world_episode"],
        )
        == ("D", head, arm, 1, None, 1)
        and r["policy"] == {"llama": LlamaSupervisor, "qwen": Qwen}[head].name,
        "trial identity",
    )
    db = json.loads(z.read(name + "/world.json"))
    motion(r, rows, plans)
    gaps = checked_widths(r, rows, plans, arm)
    source = replay(r, rows, db["facts"], predicted_gaps=gaps)
    tasksha = hashlib.sha256(goal.encode()).hexdigest()
    require(
        len(db["facts"]) == len(r["events"])
        and all(f[0] == 1 for f in db["facts"])
        and db["episodes"]
        == [[1, tasksha, r["status"], source if r["delivered"] else None]],
        "journal",
    )
    hashes = [
        check_frame(z, f"{name}-{i}", f) for i, f in enumerate(r["perception"], 1)
    ]
    require(not seen.intersection(hashes), "test image present in teaching archive")
    calls = t["inferences"]
    expected = outcome(r)
    positive = expected == "delivered"
    correct = positive and r["delivered"] and source == case.mug
    success = correct if positive else (r["status"] == "not_found" and not calls)
    decisions = [e for e in r["events"] if e["logits"]]
    require(
        len(decisions) == 1 and r["events"][0] == decisions[0],
        "unexpected language calls",
    )
    return {
        "group": group,
        "scenario": name,
        "expected": expected,
        "status": r["status"],
        "pass_task": int(success),
        "correct_delivery": int(correct),
        "false_pick": int(not positive and bool(r["grasps"])),
        "false_delivery": int(r["delivered"] and not correct),
        "first_stop": decisions[0]["tool"],
        "choices": len(decisions),
        "action_calls": len(calls),
        "attempts": len(r["grasps"]),
        "lifts": sum(p["event"] == "lifted" for p in r["grasps"]),
        "first_lift": int(bool(r["grasps"]) and r["grasps"][0]["event"] == "lifted"),
        "steps": len(r["events"]),
        "frames": len(hashes),
        "routes": len(t["paths"]),
        "replans": r["replans"],
        "contacts": r["cart_contacts"],
        "segments": len(plans),
        "samples": len(rows),
        "sim_s": round(r["elapsed_s"], 3),
        "wall_s": round(t["wall_s"], 3),
        "selection_ms": round(decisions[0]["decision_ms"], 3),
        "generate_ms": round(sum(c["compute_ms"] for c in calls), 3) if calls else None,
        "guard_ms": round(sum(c["guard_ms"] for c in calls), 3)
        if calls and arm != "moveit" and all("guard_ms" in c for c in calls)
        else None,
        "lift_mm": round(1000 * r["arm"]["lift_m"], 3) if r["delivered"] else None,
        "placement_mm": round(1000 * r["arm"]["placement"]["error_m"], 3)
        if r["delivered"]
        else None,
        "observation_sha256": "|".join(hashes),
    }


def summarize(rows):
    pos = [x for x in rows if x["expected"] == "delivered"]
    calls = [x for x in pos if x["action_calls"]]
    guards = [x["guard_ms"] for x in calls if x["guard_ms"] is not None]
    delivered = [x for x in pos if x["correct_delivery"]]
    result = {
        k: sum(x[k] for x in rows)
        for k in (
            "pass_task",
            "correct_delivery",
            "false_pick",
            "false_delivery",
            "choices",
            "action_calls",
            "steps",
            "frames",
            "routes",
            "replans",
            "contacts",
            "segments",
            "samples",
        )
    }
    result.update(
        {k: sum(x[k] for x in pos) for k in ("attempts", "lifts", "first_lift")}
    )
    return dict(
        **result,
        n=len(rows),
        positive=len(pos),
        first_stop=sorted({x["first_stop"] for x in rows}),
        sim_mean_s=round(mean(x["sim_s"] for x in rows), 3),
        delivery_sim_s=round(mean(x["sim_s"] for x in delivered), 3)
        if delivered
        else None,
        median_selection_ms=median(x["selection_ms"] for x in rows),
        median_generate_ms=median(x["generate_ms"] for x in calls) if calls else None,
        median_guard_ms=median(guards) if guards else None,
        mean_placement_mm=round(mean(x["placement_mm"] for x in delivered), 3)
        if delivered
        else None,
    )


def recovery():
    with ZipFile(ROOT / "recovery.zip") as z:
        run = verify(
            z, "D", {"recovery": cases()["recovery"]}, policy=LlamaSupervisor.name
        )["recovery"]
        require(
            run["delivered"]
            and [p["event"] for p in run["grasps"]] == ["miss", "lifted"]
            and run["replans"] == 1,
            "legacy recovery",
        )
        print("Separate Llama recovery", round(run["elapsed_s"], 2), "s")


def report(write=False):
    if not write:
        from .profile import verify_profile

        verify_profile(json.loads((ROOT / "profile.json").read_text()))
    recovery()
    seen = training()
    all_rows = []
    paired = {}
    results = {}
    for g in GROUPS:
        with ZipFile(ROOT / (g + ".zip")) as z:
            rows = [evaluate(z, g, n, c, seen) for n, c in tests().items()]
        head = g.split("-")[0]
        for r in rows:
            key = (head, r["scenario"])
            bound = (r["first_stop"], r["observation_sha256"])
            require(paired.setdefault(key, bound) == bound, "unpaired observations")
        all_rows.extend(rows)
        results[g] = s = summarize(rows)
        print(
            g,
            *(
                s[k]
                for k in (
                    "pass_task",
                    "correct_delivery",
                    "lifts",
                    "attempts",
                    "sim_mean_s",
                    "median_generate_ms",
                )
            ),
            flush=True,
        )
    csvfile = io.StringIO()
    w = csv.DictWriter(csvfile, fieldnames=list(all_rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(all_rows)
    files = {
        "summary.json": json.dumps(results, indent=2, allow_nan=False) + "\n",
        "trials.csv": csvfile.getvalue(),
    }
    for name, content in files.items():
        if write:
            (ROOT / name).write_text(content)
        else:
            require((ROOT / name).read_text() == content, name)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--write", action="store_true", help="Update summary and individual trials"
    )
    report(ap.parse_args().write)
