"""Recompute the physical comparison and check the published weights using the stdlib."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import statistics
import zipfile
from pathlib import Path

from ..autonomy.verify import EXPECTED, validate
from ..rgbd.audit import check_trial, digest, hash_arrays, require
from .protocol import ALL, CLASSES, EXTRA, MODES, REFERENCE, valid_observation

DOCS = Path("docs/cross")
WEIGHTS = Path(__file__).with_name("attention.npz")
BASE = Path("docs/rgbd/paired.zip")


def pack(folder, output):
    with (
        zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as target,
        zipfile.ZipFile(BASE) as existing,
    ):
        for name in ALL:
            for mode in MODES:
                file = folder / mode / f"{name}.json"
                target.write(file, file.relative_to(folder))
            path = f"inputs/{name}.npz"
            # Only share byte-identical files, including the odometry and NPZ header.
            if (
                name not in REFERENCE
                or existing.read(path) != (folder / path).read_bytes()
            ):
                target.write(folder / path, path)
        target.write(folder / "latency.json", "latency.json")


def inputs(archive, base, name):
    path = f"inputs/{name}.npz"
    return (archive if path in archive.namelist() else base).read(path)


def percentile(records, quantile):
    values = sorted(records)
    return round(values[math.ceil(quantile * len(values)) - 1], 3)


def summarize(rows, timing):
    report = {}
    for key, names in [("original", REFERENCE), ("additional", EXTRA), ("all", ALL)]:
        section = {}
        for m in MODES:
            data = [r for r in rows if r["mode"] == m and r["id"] in names]
            pos = [r for r in data if r["target"]]
            neg = [r for r in data if not r["target"]]
            section[m] = {
                "targets": len(pos),
                "non_targets": len(neg),
                "accepted_targets": sum(r["accepted"] for r in pos),
                "held": sum(r["held"] for r in pos),
                "false_commands": sum(r["accepted"] for r in neg),
                "wrong_holds": sum(r["held"] for r in neg),
                "correct": sum(r["correct"] for r in data),
                "failed_cases": [r["id"] for r in data if not r["correct"]],
            }
        for m in (*MODES, "cached"):
            samples = [t for t in timing if t["id"] in names and t["mode"] == m]
            durations = [t["detect_ms"] + t["project_ms"] for t in samples]
            section.setdefault(m, {})["timing"] = {
                "n": len(durations),
                "median_ms": round(statistics.median(durations), 3),
                "p95_ms": percentile(durations, 0.95),
                "median_detection_only_ms": round(
                    statistics.median(t["detect_ms"] for t in samples), 3
                ),
            }
        report[key] = section
    pairs = [
        (a, b)
        for a, b in zip(rows[::2], rows[1::2], strict=True)
        if a["correct"] != b["correct"]
    ]
    improved = sum(b["correct"] for a, b in pairs)
    lost = len(pairs) - improved
    # Exact two-sided sign test on the discordant pairs.
    p = min(
        1.0,
        2
        * sum(math.comb(len(pairs), j) for j in range(min(improved, lost) + 1))
        / 2 ** len(pairs),
    )
    report["discordant"] = {"gained": improved, "lost": lost, "two_sided_exact_p": p}
    return report


def verify(path, weights=WEIGHTS):
    rows = []
    hashes = set()
    checkpoint = digest(weights.read_bytes())
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(BASE) as base:
        times = json.loads(z.read("latency.json"))
        require(len(times) == len(ALL) * 3 * 6, "timing sample count")
        for name in ALL:
            sha = hash_arrays(inputs(z, base, name))
            require(sha not in hashes, f"Duplicate scene {name}")
            hashes.add(sha)
            fixture = None
            for mode in MODES:
                trial = json.loads(z.read(f"{mode}/{name}.json"))
                row = check_trial(trial, mode, name, sha)
                obs = trial["observation"]
                require(
                    obs["mode"] == mode and valid_observation(obs),
                    f"{mode} {name} decision",
                )
                if mode == "cross":
                    require(obs["checkpoint"] == checkpoint, "unexpected model")
                if fixture is not None:
                    require(fixture == trial["fixture"], "unpaired fixture")
                fixture = trial["fixture"]
                is_mug = (
                    fixture["mug"]
                    and fixture["kind"] == "mug"
                    and fixture["color"] == "white"
                )
                require(bool(is_mug) == row["target"], "incorrect class")
                row["score"] = obs["scores"]["mug"]
                row["instances"] = len(obs["instances"])
                for timed in ("fusion", "cached") if mode == "fusion" else ("cross",):
                    sample = [
                        t for t in times if t["mode"] == timed and t["id"] == name
                    ]
                    require(
                        sorted(t["repeat"] for t in sample) == list(range(1, 7))
                        and sorted(t["position"] for t in sample) == [0, 0, 1, 1, 2, 2],
                        "counterbalancing",
                    )
                    require(
                        all(
                            t["accepted"] == obs["ok"]
                            and t["detect_ms"] > 0
                            and t["project_ms"] > 0
                            and math.isclose(t["score"], row["score"], abs_tol=1e-4)
                            for t in sample
                        ),
                        f"{name} {timed} timing decision",
                    )
                    if timed == mode:
                        row["median_ms"] = statistics.median(
                            t["detect_ms"] + t["project_ms"] for t in sample
                        )
                rows.append(row)
            frame_times = [t for t in times if t["id"] == name]
            for i in range(1, 7):
                group = [t for t in frame_times if t["repeat"] == i]
                require(
                    len({t["project_ms"] for t in group}) == 1
                    and {t["position"] for t in group} == {0, 1, 2},
                    "shared timing",
                )
    return rows, summarize(rows, times)


def csv_text(rows):
    f = io.StringIO()
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue()


def check_training(folder):
    log = json.loads((folder / "training.json").read_text())
    require(
        digest((folder / "pairs.npz").read_bytes()) == log["data_sha256"], "dataset"
    )
    require(digest(WEIGHTS.read_bytes()) == log["weights_sha256"], "attention weights")
    require(
        log["encoders"]["msg"]
        == digest((WEIGHTS.parent.parent / "rgbd/weights/msg.npz").read_bytes()),
        "point weights",
    )
    require(tuple(log["classes"]) == CLASSES, "class order")
    best = max(log["epochs"], key=lambda e: (e["val_correct"], -e["val_loss"]))
    require(best["epoch"] == log["selected_epoch"], "selection")
    for result in [log["test"], *log["diagnostics"].values()]:
        matrix = result["confusion"]
        require(
            result["n"] == log["counts"][2] == sum(map(sum, matrix))
            and result["correct"] == sum(matrix[i][i] for i in range(4)),
            "confusion",
        )
    with zipfile.ZipFile(folder / "delivery.zip") as z:
        require(
            z.read("recovery/result.json") == (folder / "recovery.json").read_bytes(),
            "recovery",
        )
        checks = [validate(zipfile.Path(z) / name, name) for name in EXPECTED]
        for name in EXPECTED:
            data = json.loads(z.read(f"{name}/result.json"))
            require(
                all(
                    v["mode"] == "cross" and v["checkpoint"] == log["weights_sha256"]
                    for v in data["perception"]
                ),
                "delivery model",
            )
        require(
            all(c["passed"] for c in checks)
            and checks == json.loads((folder / "suite.json").read_text()),
            "delivery suite",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument(
        "--weights", type=Path, default=WEIGHTS, help="Checkpoint used in the trials"
    )
    p.add_argument("--out", type=Path, default=DOCS)
    args = p.parse_args()
    path = args.out / "paired.zip"
    if args.pack:
        args.out.mkdir(parents=True, exist_ok=True)
        pack(args.pack, path)
    rows, report = verify(path, args.weights)
    if args.pack:
        (args.out / "trials.csv").write_text(csv_text(rows))
        (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    else:
        require((args.out / "trials.csv").read_text() == csv_text(rows), "trial list")
        require(
            json.loads((args.out / "summary.json").read_text()) == report, "summary"
        )
        check_training(args.out)
    print(json.dumps(report, indent=2))
