"""Recompute published metrics using only the Python standard library."""

import json
import math
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

DOCS = Path(__file__).resolve().parents[1]
EXPECTED = {
    "mug": "delivered",
    "apple": "visual_rejection",
    "empty": "visual_rejection",
    "blocked": "blocked",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_contacts(rows, result):
    summary = result["manipulation"]
    lift = [r["arm"] for r in rows if r["phase"] == "lift"][-1]
    transport = [r["arm"] for r in rows if r["phase"] == "deliver_item"]
    settled = [r["arm"] for r in rows if r["phase"] == "settle"]
    # Both table surfaces are 380 mm high. The cup is 110 mm tall.
    height = lift["cup"][2] - 0.055 - 0.38
    force = min(
        r["contact_n"].get(pad, 0) for r in transport for pad in ("pad_a", "pad_b")
    )
    tilt = max(r["tilt_deg"] for r in transport)
    assert height >= 0.10 and math.isclose(height, summary["lift_m"])
    assert len(transport) == summary["carry_samples"]
    assert force >= 1 and math.isclose(force, summary["min_pad_force_n"])
    assert tilt <= 10 and math.isclose(tilt, summary["max_tilt_deg"])
    assert summary["placed"] and len(settled) == 10
    for sample in settled:
        contact = sample["contact_n"]
        assert contact.get("delivery_top", 0) >= 1
        assert not contact.get("pad_a", 0) and not contact.get("pad_b", 0)
        assert math.dist(sample["cup"][:2], (2.4, -2.31)) <= 0.025
        assert abs(sample["cup"][2] - 0.435) <= 0.003 and sample["tilt_deg"] <= 4
    final = settled[-1]
    error = math.dist(final["cup"][:2], (2.4, -2.31))
    assert math.isclose(error, summary["placement"]["error_m"])
    assert math.isclose(
        final["contact_n"]["delivery_top"], summary["placement"]["support_n"]
    )
    print(
        f"Lift {height * 100:.2f} cm, grip {force:.2f} N, tilt {tilt:.2f} deg, error {error * 1000:.3f} mm"
    )


def verify_episodes(name):
    directory = DOCS / name
    arm = name == "manipulation"
    with ZipFile(directory / "episodes.zip") as archive:
        assert archive.testzip() is None
        for scene, expected in EXPECTED.items():
            record = json.loads(archive.read(f"{scene}/result.json"))
            rows = [
                json.loads(line)
                for line in archive.read(f"{scene}/trace.jsonl").splitlines()
            ]
            index = directory / "results" / f"{scene}.json"
            if arm and scene == "mug":
                index = directory / "delivery.json"
            assert record == read_json(index), index
            assert rows and record["scene"] == scene and record["status"] == expected
            assert record["ok"] == (scene == "mug") and record["transport"] == "ros2"
            camera = f"{scene}/camera.png"
            if scene == "blocked":
                assert camera not in archive.namelist() and record["inspection"] is None
            else:
                image = archive.read(camera)
                if not arm:
                    assert image == (directory / f"{scene}.png").read_bytes()
                scores = record["inspection"]["scores"]
                assert max(scores, key=scores.get) == scene
                assert (scores["mug"] >= 0.8) == (scene == "mug")
            if arm:
                plan = json.loads(archive.read(f"{scene}/plans.json"))
                assert record["ros2_messages"]["arm/joint_trajectory"] == (
                    11 if scene == "mug" else 0
                )
                assert len(plan["segments"]) == (9 if scene == "mug" else 0)
                if scene == "mug":
                    assert plan == read_json(directory / "plans.json")
                    verify_contacts(rows, record)
        print(f"{name}: {len(EXPECTED)} scenarios verified")


def verify_benchmark():
    data = read_json(DOCS / "embodied" / "comparison.json")
    assert data["seed"] == 2026 and len(data["runs"]) == 48
    for trial in range(24):
        pair = [row for row in data["runs"] if row["trial"] == trial]
        assert {r["policy"] for r in pair} == {"classic", "ppo"}
        assert all(pair[0][key] == pair[1][key] for key in ("start", "goal", "yaw"))
    for policy in ("classic", "ppo"):
        runs = [row for row in data["runs"] if row["policy"] == policy]
        stats = data["summary"][policy]
        assert all(r["status"] == "arrived" and r["error_m"] <= 0.035 for r in runs)
        assert len(runs) == stats["arrivals"] == stats["trials"] == 24
        error = mean(row["error_m"] for row in runs)
        time_s = mean(row["elapsed_s"] for row in runs)
        assert math.isclose(error, stats["mean_error_m"])
        assert math.isclose(time_s, stats["mean_time_s"])
        print(f"{policy}: {error * 1000:.2f} mm, {time_s:.2f} s")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without the -O flag to enable verification.")
    verify_episodes("manipulation")
    verify_episodes("embodied")
    verify_benchmark()
