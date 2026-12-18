"""Recompute the paired report without loading ROS 2, MuJoCo, Torch or CLIP."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import zipfile
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..cross.protocol import CLASSES, valid_observation
from ..rgbd.audit import check_trial, digest, require
from .archive import decode, trace
from .protocol import CONDITIONS, EPOCHS, MODES, REPORT, SEEDS, SPLITS, VIEWS, WEIGHTS
from .scene import fixtures
from .statistics import eligibility, reason, summarize


def training(folder=REPORT, weights=WEIGHTS):
    log = json.loads((folder / "training.json").read_text())
    data = folder / "pairs.npz"
    require(digest(data.read_bytes()) == log["data_sha256"], "Training data hash")
    with np.load(data, allow_pickle=False) as ds:
        groups, splits, labels = ds["group"], ds["split"], ds["label"]
        cond, view = ds["condition"], ds["view"]
        n = len(labels)
        require(
            ds["rgb"].shape == (n, 224, 224, 3)
            and ds["xyz"].shape == (n, 256, 3)
            and ds["matrix"].shape == (n, 3, 4),
            "Sample dimensions",
        )
        require(
            log["counts"]
            == np.bincount(splits).tolist()
            == [g * len(CONDITIONS) * VIEWS * len(CLASSES) for g in SPLITS],
            "Splits",
        )
        diam, handle, settings = ds["diameter"], ds["handle"], ds["settings"]
        require(
            len(set(zip(diam, handle, strict=True))) == len(set(groups)) == sum(SPLITS),
            "Unique geometries",
        )
        require(
            set(diam).isdisjoint(c.diameter_mm for c in fixtures().values()),
            "Repeated fixture",
        )
        for group in set(groups):
            idx = groups == group
            require(
                len(set(splits[idx]))
                == len(set(diam[idx]))
                == len(set(handle[idx]))
                == 1,
                "Geometry split",
            )
            for c in CONDITIONS:
                for v in range(VIEWS):
                    sel = idx & (cond == c) & (view == v)
                    require(
                        sorted(labels[sel]) == list(range(len(CLASSES)))
                        and len(np.unique(settings[sel], axis=0)) == 1,
                        "Unmatched class views",
                    )
    runs = {(r["mode"], r["seed"]): r for r in log["runs"]}
    require(len(runs) == len(log["runs"]) == len(MODES) * len(SEEDS), "Missing runs")
    for seed in SEEDS:
        for key in ("init_sha256", "order_sha256", "parameters"):
            require(len({runs[m, seed][key] for m in MODES}) == 1, "Unmatched training")
    require(
        len({runs["self", s]["init_sha256"] for s in SEEDS}) == len(SEEDS),
        "Repeated seed",
    )
    y = labels[splits == 2]
    conditions = cond[splits == 2]

    def score(prediction, metrics):
        require(
            prediction.shape == (len(y), 4)
            and np.all(prediction >= 0)
            and np.allclose(prediction.sum(axis=1), 1.0),
            "Invalid probabilities",
        )
        pred = prediction.argmax(1)
        for condition in ("overall", *CONDITIONS):
            ref = (
                metrics if condition == "overall" else metrics["conditions"][condition]
            )
            sel = (
                np.ones(len(y), bool)
                if condition == "overall"
                else conditions == condition
            )
            matrix = np.bincount(y[sel] * 4 + pred[sel], minlength=16).reshape(4, 4)
            loss = -np.log(prediction[np.arange(len(y)), y][sel].clip(1e-12)).mean()
            require(
                matrix.tolist() == ref["confusion"]
                and ref["correct"] == int(matrix.trace())
                and int(matrix.sum()) == ref["n"]
                and math.isclose(float(loss), ref["loss"], abs_tol=2e-6),
                "Held-out predictions",
            )

    with np.load(folder / "predictions.npz", allow_pickle=False) as preds:
        for (mode, seed), run in runs.items():
            require(
                run["weights_sha256"]
                == digest((weights / f"{mode}-{seed}.npz").read_bytes()),
                "Checkpoint",
            )
            history = run["epochs"]
            best = max(history, key=lambda e: (e["val_correct"], -e["val_loss"]))
            require(
                [e["epoch"] for e in history] == list(range(1, EPOCHS + 1))
                and run["selected_epoch"] == best["epoch"],
                "Checkpoint selection",
            )
            score(preds[f"{mode}_{seed}"], run["test"])
        for mode in MODES:
            score(
                np.mean([preds[f"{mode}_{s}"] for s in SEEDS], axis=0),
                log["ensemble"][mode],
            )
    return {m: {str(s): runs[m, s]["weights_sha256"] for s in SEEDS} for m in MODES}


def validate(row, mode, name, case, sha, checkpoints):
    require(row["fixture"] == asdict(case), "Mismatched fixture")
    obs = row["observation"]
    require(
        obs["mode"] == mode
        and obs["checkpoint"] == checkpoints
        and valid_observation(obs),
        "Decision",
    )
    for item in obs["instances"]:
        members = item["members"]
        require(set(members) == set(checkpoints), "Seed mismatch")
        for member in members.values():
            require(
                set(member) == set(CLASSES)
                and all(0 <= p <= 1 for p in member.values())
                and math.isclose(sum(member.values()), 1.0, abs_tol=2e-6),
                "Seed distribution",
            )
        for label in CLASSES:
            require(
                math.isclose(
                    sum(r[label] for r in members.values()) / len(members),
                    item["probabilities"][label],
                ),
                "Seed average",
            )
    entry = check_trial(row, mode, name, sha)
    eligible = [c["score"] for c in obs["instances"] if eligibility(c)]
    entry.update(
        condition=case.condition,
        reason=reason(row),
        instances=len(obs["instances"]),
        eligible=len(eligible),
        best_eligible=max(eligible, default=None),
        max_score=max((c["score"] for c in obs["instances"]), default=None),
    )
    return entry


def verify(folder=REPORT, weights=WEIGHTS):
    hashes = training(folder, weights)
    rows, records = [], []
    with zipfile.ZipFile(folder / "paired.zip") as z:
        for name, case in fixtures().items():
            _, _, _, sha = decode(z, name)
            pair = {}
            for mode in MODES:
                r = json.loads(z.read(f"{mode}/{name}.json"))
                rows.append(validate(r, mode, name, case, sha, hashes[mode]))
                q = trace(z, mode, name)
                require(
                    len(q) == len(r["series"]) and np.isfinite(q).all(), "Replay length"
                )
                pair[mode] = r
            a, b = [r["observation"] for r in pair.values()]
            for lft, rgt in zip(a["instances"], b["instances"], strict=True):
                for key in ("points", "bbox", "white_fraction", "pose"):
                    require(lft[key] == rgt[key], "Unpaired instance")
            records.append(pair)
    require(len({r["sha256"] for r in rows}) == len(records), "Duplicate worktops")
    return rows, summarize(records)


def outputs(rows, summary):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return {
        "trials.csv": stream.getvalue(),
        "summary.json": json.dumps(summary, indent=2, allow_nan=False) + "\n",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    p.add_argument("--folder", type=Path, default=REPORT)
    p.add_argument("--weights", type=Path, default=WEIGHTS)
    a = p.parse_args()
    rows, report = verify(a.folder, a.weights)
    for file, text in outputs(rows, report).items():
        if a.write:
            (a.folder / file).write_text(text)
        else:
            require((a.folder / file).read_text() == text, "Stale " + file)
    print(json.dumps(report["overall"], indent=2))
