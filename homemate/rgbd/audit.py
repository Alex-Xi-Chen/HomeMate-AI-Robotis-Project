"""Verify the published paired experiments and recompute the report using the stdlib."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import statistics
import zipfile
from pathlib import Path

MODES = ("mono", "depth", "pointnet", "fusion")
IDS = tuple(
    [f"mug-{size}-{j}" for size in (76, 80, 84, 88, 92) for j in range(3)]
    + [f"{kind}-{size}" for size in (80, 92) for kind in ("blue", "red", "can")]
    + ["apple", "empty"]
)
PUBLISHED = Path("docs/rgbd")


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pack(folder, path):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for name in IDS:
            for sub in (*MODES, "inputs"):
                file = folder / sub / (name + (".npz" if sub == "inputs" else ".json"))
                target.write(file, file.relative_to(folder))
        target.write(folder / "latency.json", "latency.json")


def hash_arrays(data):
    # NumPy .npy stores a length-prefixed header followed by contiguous values.
    sha = hashlib.sha256()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for k in ("rgb", "depth", "xyz", "colors"):
            payload = z.read(k + ".npy")
            require(payload[:6] == b"\x93NUMPY", "invalid .npy")
            width = 2 if payload[6] == 1 else 4
            offset = 8 + width + int.from_bytes(payload[8 : 8 + width], "little")
            sha.update(payload[offset:])
    return sha.hexdigest()


def check_trial(record, mode, name, sha):
    check = lambda valid, reason: require(valid, f"{mode} {name} {reason}")
    check(
        record["mode"] == mode
        and record["id"] == name
        and record["input_sha256"] == sha,
        "input",
    )
    target = name.startswith("mug-")
    check(record["target"] == target, "label")
    mcu, ros = record["mcu"], record["ros2"]
    check(
        mcu["stop_confirmed"]
        and mcu["faults"] == mcu["crc_errors"] == mcu["final_state"] == 0,
        "stop",
    )
    check(
        all(
            ros[k] == 1
            for k in (
                "camera/points",
                "camera/depth/image_raw",
                "camera/camera_info",
                "camera/image_raw",
            )
        ),
        "sensors",
    )
    rows = record["series"]
    check(
        len(rows) == ros["cmd_vel"]
        and all(
            math.isclose(b[0] - a[0], 0.05, abs_tol=1e-6) and b[-1] - a[-1] == 10
            for a, b in itertools.pairwise(rows)
        ),
        "timing",
    )
    obs = record["observation"]
    accepted = obs["ok"]
    check(
        accepted == bool(obs["pose"]) == (record["outcome"] != "rejected"), "decision"
    )
    check(record["segments"] == ros["arm/joint_trajectory"], "plans")
    if not accepted:
        check(not record["segments"] and not ros["gripper/gap_mm"], "move on rejection")
    if mode == "fusion":
        valid = []
        for item in obs["instances"]:
            clip, pn = item["clip"]["mug"], item["pointnet"]["mug"]
            score = math.sqrt(clip * pn)
            check(math.isclose(score, item["score"]), "model score")
            allow = bool(
                item["pose"]
                and item["pose"]["yaw_rad"] is not None
                and item["white_fraction"] >= 0.60
                and min(clip, pn) >= 0.60
                and score >= 0.8
            )
            check(allow == item["accepted"], "fusion")
            if allow:
                valid.append(item)
        check(
            (len(valid) == 1) == accepted
            and (not accepted or valid[0]["pose"] == obs["pose"]),
            "unique target",
        )
    if accepted and target:
        fixture = record["fixture"]
        pose = obs["pose"]
        check(
            math.isclose(
                1000 * math.dist(pose["xy"], (4.8 + fixture["offset"], -2.91)),
                record["center_error_mm"],
            ),
            "localization",
        )
        check(
            math.isclose(
                abs(pose["diameter_mm"] - fixture["diameter_mm"]),
                record["diameter_error_mm"],
            ),
            "diameter",
        )
    held = record["outcome"] == "held"
    if held:
        check(record["lift_m"] >= 0.1 and record["segments"] == 4, "lift")
        check(
            all(
                r[1] == "hold"
                and r[3] > 0.535
                and min(r[4:6]) >= 1
                and r[6] == 0
                and r[7] <= 10
                and abs(r[2] - obs["pose"]["gap_mm"]) < 0.15
                for r in rows[-10:]
            )
            and len(rows) >= 10,
            "stable hold",
        )
    return {
        "id": name,
        "mode": mode,
        "target": target,
        "accepted": accepted,
        "outcome": record["outcome"],
        "held": held,
        "correct": held if target else not accepted,
        "center_error_mm": record["center_error_mm"],
        "diameter_error_mm": record["diameter_error_mm"],
        "yaw_error_deg": record["yaw_error_deg"],
        "gap_mm": obs["pose"]["gap_mm"] if accepted else None,
        "sha256": sha,
    }


def average(seq):
    values = [x for x in seq if x is not None]
    return round(statistics.mean(values), 4) if values else None


def verify_bench(path):
    result = []
    with zipfile.ZipFile(path) as z:
        timings = json.loads(z.read("latency.json"))
        for name in IDS:
            sha = hash_arrays(z.read(f"inputs/{name}.npz"))
            fixture = None
            for m in MODES:
                r = json.loads(z.read(f"{m}/{name}.json"))
                if fixture is not None:
                    require(r["fixture"] == fixture, "fixture mismatch")
                fixture = r["fixture"]
                row = check_trial(r, m, name, sha)
                records = [t for t in timings if t["id"] == name and t["mode"] == m]
                require(
                    sorted(t["repeat"] for t in records) == [1, 2, 3]
                    and all(t["accepted"] == row["accepted"] for t in records),
                    "unpaired latency",
                )
                row["median_ms"] = statistics.median(
                    t["project_ms"] + t["detect_ms"] for t in records
                )
                result.append(row)
    summary = {}
    common = {
        name
        for name in IDS
        if name.startswith("mug-")
        and all(row["accepted"] for row in result if row["id"] == name)
    }
    for m in MODES:
        rows = [r for r in result if r["mode"] == m]
        pos = [r for r in rows if r["target"]]
        neg = [r for r in rows if not r["target"]]
        times = sorted(
            t["project_ms"] + t["detect_ms"] for t in timings if t["mode"] == m
        )
        summary[m] = {
            "targets": len(pos),
            "non_targets": len(neg),
            "accepted_targets": sum(r["accepted"] for r in pos),
            "held_targets": sum(r["held"] for r in pos),
            "false_commands": sum(r["accepted"] for r in neg),
            "wrong_holds": sum(r["held"] for r in neg),
            "correct": sum(r["correct"] for r in rows),
            "mean_xy_mm": average(r["center_error_mm"] for r in pos),
            "mean_diameter_error_mm": average(r["diameter_error_mm"] for r in pos),
            "common_n": len(common),
            "paired_mean_xy_mm": average(
                r["center_error_mm"] for r in pos if r["id"] in common
            ),
            "median_ms": round(statistics.median(times), 3),
            "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 3),
        }
    return result, summary


def validate_models(folder):
    for v in ("msg", "ssg"):
        log = json.loads((folder / "training" / (v + ".json")).read_text())
        require(
            log["data_sha256"]
            == digest((folder / "training/visible.npz").read_bytes()),
            "training data",
        )
        require(
            log["weights_sha256"]
            == digest((Path(__file__).parent / "weights" / (v + ".npz")).read_bytes()),
            "weights",
        )
        winner = max(log["epochs"], key=lambda e: (e["val_accuracy"], -e["val_loss"]))
        require(winner["epoch"] == log["selected_epoch"], "selection")
        matrix = log["test"]["confusion"]
        require(
            sum(map(sum, matrix)) == log["counts"][2]
            and math.isclose(
                sum(matrix[i][i] for i in range(3)) / log["counts"][2],
                log["test"]["accuracy"],
                abs_tol=1e-6,
            ),
            "test score",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pack", type=Path, help="Benchmark directory to archive and summarize"
    )
    p.add_argument("--out", type=Path, default=PUBLISHED)
    args = p.parse_args()
    path = args.out / "paired.zip"
    if args.pack:
        args.out.mkdir(parents=True, exist_ok=True)
        pack(args.pack, path)
    rows, summary = verify_bench(path)
    if args.pack:
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        with (args.out / "trials.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    else:
        validate_models(args.out)
        require(
            summary == json.loads((args.out / "summary.json").read_text()),
            "published summary",
        )
    print(json.dumps(summary, indent=2))
