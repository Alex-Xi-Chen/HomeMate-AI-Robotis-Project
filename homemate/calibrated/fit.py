"""Fit a one-split, cost-sensitive classifier on older paired closed-loop evidence."""

from __future__ import annotations

import csv
import json
import math
from itertools import pairwise

from ..adaptive.manager import compact
from ..adaptive.scenes import ROOT as ADAPTIVE
from ..dispatch.manager import LETTERS
from ..dispatch.scenes import GOALS
from ..dispatch.scenes import ROOT as HISTORICAL
from ..imitation.assets import sha
from ..rgbd.audit import require
from . import ROOT
from .bank import BANK, margin, verify

TRAIN = HISTORICAL / "trials.csv"
TIMES = HISTORICAL / "profile.json"
PROMPT_LOG = ADAPTIVE / "profile.json"
MODEL = ROOT / "calibration.json"


def examples(bank):
    """Only compare successful fixed policies on the same observations."""
    with TRAIN.open() as f:
        fixed = {
            (row["scenario"], row["group"]): row
            for row in csv.DictReader(f)
            if row["group"] in LETTERS
        }
    times = {
        (r["scenario"], r["mode"]): r["compute_ms"]
        for r in json.loads(TIMES.read_text())["samples"]
        if r["mode"] in LETTERS
    }
    choices = {
        r["name"]: r["decision"]
        for r in json.loads(PROMPT_LOG.read_text())["samples"]
        if r["group"] == "matched"
    }
    rows = []
    for name, d in choices.items():
        a, b = [fixed[name, k] for k in LETTERS]
        require(
            a["observation_sha256"] == b["observation_sha256"]
            and a["request"] == b["request"],
            "unpaired calibration examples",
        )
        if a["correct_delivery"] != b["correct_delivery"]:
            raise ValueError("different safety outcomes require a new eligibility rule")
        if a["correct_delivery"] != "1":
            continue
        task = a["request"]
        content = compact(GOALS[task], d["evidence"])
        entry = bank[content]
        require(
            content == d["content"]
            and all(
                abs(entry["care"][v] - d["logits"][k]) < 0.005
                for k, v in (("diffusion", "No"), ("smolvla", "Yes"))
            ),
            "historical prompt drift",
        )
        delay = {k: times[name, k] for k in LETTERS}
        force = {k: float(fixed[name, k]["peak_pad_n"]) for k in LETTERS}
        require(
            all(0 < x < math.inf for x in (*delay.values(), *force.values())),
            "invalid calibration measurement",
        )
        # For an express request compare measured CPU cost. For gentle handling
        # compare measured peak contact force. Do not infer fragility from RGB.
        values = delay if task == "express" else force
        rows.append(
            {
                "name": name,
                "layout": a["layout"],
                "intent": task,
                "input_sha": a["observation_sha256"].split("|")[-1],
                "content": content,
                "margin": margin(entry),
                "latency_ms": delay,
                "force_n": force,
                "delta": values["smolvla"] - values["diffusion"],
                "previous": d["selected"],
            }
        )
    return rows


def scales(rows):
    # Equal importance per request class, invariant to units such as ms vs s.
    total = {k: sum(abs(x["delta"]) for x in rows if x["intent"] == k) for k in GOALS}
    require(
        all(math.isfinite(v) and v > 0 for v in total.values()), "no cost variation"
    )
    return total


def predict(x, cut):
    if not math.isfinite(x) or not math.isfinite(cut) or x == cut:
        raise ValueError("ambiguous_skill")
    return "smolvla" if x > cut else "diffusion"


def evaluate(rows, choices):
    total = scales(rows)
    regret = dict.fromkeys(GOALS, 0.0)
    hits = 0
    for r, c in zip(rows, choices, strict=True):
        excess = max(0.0, r["delta"] if c == "smolvla" else -r["delta"])
        hits += int(excess == 0)
        regret[r["intent"]] += excess
    loss = sum(regret[k] / total[k] for k in total) / len(total)
    return {
        "n": len(rows),
        "best_of_pair": hits,
        "loss": loss,
        "excess_ms": regret["express"],
        "excess_n": regret["delicate"],
    }


def fit(rows):
    points = sorted({r["margin"] for r in rows})
    require(len(points) > 1 and all(math.isfinite(s) for s in points), "no separation")
    # Include both constant classifiers as candidates. Ties prefer wider separation.
    span = points[-1] - points[0]
    trials = []
    for a, b in pairwise([points[0] - span, *points, points[-1] + span]):
        cut = (a + b) / 2
        summary = evaluate(rows, [predict(r["margin"], cut) for r in rows])
        trials.append({"cut": cut, "width": b - a, **summary})
    best = min(trials, key=lambda r: (r["loss"], -r["width"], r["cut"]))
    totals = scales(rows)
    return {
        "cut": best["cut"],
        "weight_n_per_ms": totals["delicate"] / totals["express"],
        "totals": totals,
        "training": best,
        "sweep": trials,
    }


def calibration():
    bank = verify(json.loads(BANK.read_text()))
    rows = examples(bank)
    model = fit(rows)
    folds = []
    held = []
    # Hold out both instructions and all layouts with the same compressed scene.
    for group in sorted({r["content"].split(". ")[0] for r in rows}):
        train = [r for r in rows if r["content"].split(". ")[0] != group]
        model_cv = fit(train)
        folds.append({"omit": group, "train_n": len(train), "cut": model_cv["cut"]})
    cuts = {r["omit"]: r["cut"] for r in folds}
    for r in rows:
        held.append(predict(r["margin"], cuts[r["content"].split(". ")[0]]))
    return {
        "sources": {str(p): sha(p) for p in (TRAIN, TIMES, PROMPT_LOG, BANK)},
        "model": model,
        "folds": folds,
        "cross_validation": evaluate(rows, held),
        "previous": evaluate(rows, [r["previous"] for r in rows]),
        "rows": rows,
    }


def run():
    data = calibration()
    MODEL.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(
        data["model"]["cut"],
        data["model"]["weight_n_per_ms"],
        data["model"]["training"],
    )
    print("Holdout", data["cross_validation"], "old", data["previous"])


if __name__ == "__main__":
    run()
