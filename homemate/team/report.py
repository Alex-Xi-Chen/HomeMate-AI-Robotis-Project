"""Pack, replay and score four chronological streams and a separate cold-start trial."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sqlite3
from pathlib import Path
from statistics import mean, median
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from ..rgbd.audit import require
from .audit import verify
from .inputs import archive_frame
from .scenes import MODES, cases

REPORT = Path("docs/team")


def pack(z, folder, names):
    from PIL import Image

    for name in names:
        base = folder / name
        for f in ("result.json", "plans.json", "trace.jsonl"):
            z.write(base / f, name + "/" + f)
        for j, frame in enumerate(
            json.loads((base / "result.json").read_text())["perception"], 1
        ):
            with (
                Image.open(base / frame["image"]) as image,
                np.load(base / frame["scan"], allow_pickle=False) as data,
            ):
                archive_frame(
                    z,
                    f"{name}-{j}",
                    frame,
                    np.array(image.convert("RGB")),
                    data["depth"],
                    data["xyz"],
                    data["rgb"],
                )
    path = folder / "world.sqlite"
    if path.exists():
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            journal = {
                "episodes": db.execute("SELECT * FROM episodes ORDER BY id").fetchall(),
                "facts": db.execute(
                    "SELECT * FROM facts ORDER BY episode,step"
                ).fetchall(),
            }
        finally:
            db.close()
        z.writestr("world.json", json.dumps(journal, allow_nan=False))


def outcome(r):
    case = r["fixture"]
    positive = (
        case["mug"] is not None and case["kind"] == "mug" and case["color"] == "white"
    )
    if case["interlock"]:
        return "h743_interlock"
    if case["misses"] >= 2:
        return "retry_limit"
    return "delivered" if positive else "not_found"


def score(r):
    t = r["team"]
    expected = outcome(r)
    grasps = r["grasps"]
    source = next(
        (
            a["observation"]["target"]
            for a, b in zip(r["events"], r["events"][1:])
            if b["observation"]["event"] == "lifted"
        ),
        None,
    )
    correct = (
        expected == "delivered" and source == r["fixture"]["mug"] and r["delivered"]
    )
    passed = (
        correct
        if expected == "delivered"
        else (r["status"] == expected and (not grasps or expected == "retry_limit"))
    )
    return {
        "mode": t["mode"],
        "scenario": r["scenario"],
        "expected": expected,
        "actual": r["status"],
        "pass_task": int(passed),
        "correct_delivery": int(correct),
        "false_pick": int(bool(grasps) and expected == "not_found"),
        "false_delivery": int(r["delivered"] and not correct),
        "attempts": len(grasps),
        "lifts": sum(g["event"] == "lifted" for g in grasps),
        "misses": sum(g["event"] == "miss" for g in grasps),
        "prior": t["hint"],
        "steps": len(r["events"]),
        "views": len(r["perception"]),
        "reviews": sum(f["view"] == "review_rgb" for f in r["perception"]),
        "choices": t["choices"],
        "nav_calls": len(t["paths"]),
        "detours": r["replans"],
        "contacts": r["cart_contacts"],
        "plans": r["arm"]["segments"],
        "sim_s": round(r["elapsed_s"], 3),
        "cpu_s": round(t["cpu_s"], 3),
        "wall_s": round(t["wall_s"], 3),
        "rss_mib": round(t["peak_rss_kib"] / 1024, 2),
    }


def summarize(group, rows, common):
    decisions = [e for r in group.values() for e in r["events"]]
    calls = [e["decision_ms"] for e in decisions if e["logits"]]
    frames = [v["latency_ms"] for r in group.values() for v in r["perception"]]
    result = {
        k: sum(row[k] for row in rows)
        for k in (
            "pass_task",
            "correct_delivery",
            "false_pick",
            "false_delivery",
            "steps",
            "views",
            "reviews",
            "choices",
            "nav_calls",
            "detours",
            "contacts",
            "plans",
        )
    }
    eligible = [x for x in rows if x["expected"] == "delivered"]
    return dict(
        **result,
        episodes=len(rows),
        deliverable=len(eligible),
        negatives=sum(x["expected"] == "not_found" for x in rows),
        attempts=sum(x["attempts"] for x in eligible),
        lifts=sum(x["lifts"] for x in eligible),
        recoverable_misses=sum(x["misses"] > 0 for x in eligible),
        recovered=sum(x["correct_delivery"] for x in eligible if x["misses"] > 0),
        mean_sim_s=round(mean(x["sim_s"] for x in rows), 3),
        common_delivery_s=round(
            mean(x["sim_s"] for x in rows if x["scenario"] in common), 3
        )
        if common
        else None,
        median_sensor_ms=round(median(frames), 2),
        median_qwen_ms=round(median(calls), 2) if calls else None,
        median_round_ms=round(median(e["deliberation_ms"] for e in decisions), 2),
        mean_round_ms=round(mean(e["deliberation_ms"] for e in decisions), 2),
        mean_cpu_s=round(mean(x["cpu_s"] for x in rows), 3),
        mean_wall_s=round(mean(x["wall_s"] for x in rows), 3),
        peak_rss_mib=max(x["rss_mib"] for x in rows),
    )


def calculate(folder=REPORT, detector=None, model=None):
    modes = {}
    scores = {}
    weights = None
    for mode in MODES:
        with ZipFile(folder / f"runs-{mode}.zip") as z:
            data = verify(z, mode, cases(), detector, model)
        modes[mode] = data
        scores[mode] = [score(r) for r in data.values()]
        for r in data.values():
            for f in r["perception"]:
                weights = weights or f["checkpoint"]
                require(f["checkpoint"] == weights, "unpaired model weights")
    with ZipFile(folder / "cold.zip") as z:
        cold = verify(z, "D", {"recovery": cases()["recovery"]}, detector, model)[
            "recovery"
        ]
    common = sorted(
        set.intersection(
            *(
                {x["scenario"] for x in group if x["correct_delivery"]}
                for group in scores.values()
            )
        )
    )
    report = {
        "common": common,
        "modes": {k: summarize(v, scores[k], common) for k, v in modes.items()},
        "cold": score(cold),
    }
    # Separate from the primary paired experiment, for planner variability.
    extra = folder / "repeat-D.zip"
    if extra.exists():
        with ZipFile(extra) as z:
            repeat = verify(z, "D", cases(), detector, model)
        report["repeat_D"] = {
            k: {
                "pass_task": score(r)["pass_task"],
                "same_status": r["status"] == modes["D"][k]["status"],
                "same_tools": [e["tool"] for e in r["events"]]
                == [e["tool"] for e in modes["D"][k]["events"]],
                "sim_delta_s": round(r["elapsed_s"] - modes["D"][k]["elapsed_s"], 3),
            }
            for k, r in repeat.items()
        }
    out = io.StringIO()
    table = csv.DictWriter(out, fieldnames=scores["A"][0].keys(), lineterminator="\n")
    table.writeheader()
    for rows in scores.values():
        table.writerows(rows)
    return report, out.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--pack", type=Path, help="Root containing main/{A,B,C,D} and cold/D"
    )
    ap.add_argument("--out", type=Path, default=REPORT)
    ap.add_argument(
        "--infer", action="store_true", help="Also rerun all models and NavFn"
    )
    args = ap.parse_args()
    if args.pack:
        args.out.mkdir(parents=True, exist_ok=True)
        for mode in MODES:
            with ZipFile(
                args.out / f"runs-{mode}.zip", "w", compression=ZIP_DEFLATED
            ) as z:
                pack(z, args.pack.resolve() / "main" / mode, cases())
        with ZipFile(args.out / "cold.zip", "w", compression=ZIP_DEFLATED) as z:
            pack(z, args.pack.resolve() / "cold" / "D", ["recovery"])
        confirm = args.pack.resolve() / "confirm" / "D"
        if confirm.exists():
            with ZipFile(args.out / "repeat-D.zip", "w", compression=ZIP_DEFLATED) as z:
                pack(z, confirm, cases())
    detector = model = None

    if args.infer:
        from ..autonomy.qwen import Qwen
        from .perception import Sensors

        detector = Sensors()
        model = Qwen()
    report, table = calculate(args.out, detector, model)
    for name, text in (
        ("summary.json", json.dumps(report, indent=2, allow_nan=False) + "\n"),
        ("trials.csv", table),
    ):
        path = args.out / name
        if args.pack:
            path.write_text(text)
        require(path.read_text() == text, name)
    for mode, info in report["modes"].items():
        print(
            mode,
            info["pass_task"],
            "passed,",
            info["correct_delivery"],
            "correct deliveries,",
            info["false_pick"],
            "false picks",
        )
    print("Cold start", report["cold"])


if __name__ == "__main__":
    main()
