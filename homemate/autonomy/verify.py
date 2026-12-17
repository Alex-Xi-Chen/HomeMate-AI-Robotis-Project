"""Independent checks against the recorded trajectory, task and controller events."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import zipfile
from pathlib import Path

EXPECTED = {
    "near": "delivered",
    "nominal": "delivered",
    "recovery": "delivered",
    "missing": "not_found",
    "retry_limit": "retry_limit",
    "interlock": "h743_interlock",
}


def validate(folder, expected=None):
    data = json.loads((folder / "result.json").read_text())
    rows = [
        json.loads(line) for line in (folder / "trace.jsonl").read_text().splitlines()
    ]
    plans = json.loads((folder / "plans.json").read_text())["segments"]
    name = data["scenario"]
    picks = data["grasps"]
    views = data["perception"]
    events = data["events"]
    mcu = data["mcu"]
    failed = []

    def check(ok, label):
        if not ok:
            failed.append(label)

    check(expected is None or expected == name, "scenario")
    check(data["status"] == EXPECTED[name], "terminal_state")
    check(0 < len(events) <= 22 and 0 <= data["replans"] <= 3, "task_limits")
    check(
        views == [e["observation"] for e in events if e["tool"] == "inspect"],
        "frame_sequence",
    )
    check(
        all(a["h743"]["ack"] < b["h743"]["ack"] for a, b in itertools.pairwise(rows)),
        "fresh_ack",
    )
    check(
        all(
            math.dist(a["arm"]["cup"], b["arm"]["cup"]) < 0.04
            for a, b in itertools.pairwise(rows)
            if "cup" in a["arm"]
        ),
        "continuous_cup_motion",
    )
    check(
        mcu["mode"] == "SIL" and mcu["stop_confirmed"] and mcu["crc_errors"] == 0,
        "shutdown",
    )
    check(
        all(
            math.isclose(b["time_s"] - a["time_s"], 0.05, abs_tol=1e-6)
            and b["h743"]["tick"] - a["h743"]["tick"] == 10
            for a, b in itertools.pairwise(rows)
        ),
        "fresh_feedback",
    )
    check(
        len(rows)
        == data["ros2"]["odom"]
        == data["ros2"]["scan"]
        == data["ros2"]["h743/status"]
        == data["ros2"]["gripper/measured_mm"],
        "sensor_counts",
    )
    check(
        all(
            r["h743"]["state"] == 3
            and r["h743"]["faults"] == 0
            and r["h743"]["flags"] & 3 == 1
            for r in rows
        ),
        "drive_permission",
    )
    check(
        len(rows) > 1
        and any(any(abs(v) > 0 for v in r["h743"]["duty"][:2]) for r in rows),
        "wheel_control",
    )
    check(
        data["ros2"]["camera/image_raw"] == len(views)
        and all((folder / v["image"]).is_file() for v in views),
        "camera",
    )
    check(
        all(
            e["tool"] in e["options"]
            and (not e["logits"] or e["tool"] == max(e["logits"], key=e["logits"].get))
            for e in events
        ),
        "admissible_actions",
    )
    if data["policy"] != "rules":
        check(
            any(len(e["logits"]) > 1 for e in events)
            and all(
                e["selector"] == data["policy"]
                and e["logits"].keys() == e["options"].keys()
                for e in events
                if len(e["options"]) > 1
            ),
            "language_policy",
        )
    if "camera/points" in data["ros2"]:
        check(
            all(
                data["ros2"][name] == len(views)
                for name in (
                    "camera/depth/image_raw",
                    "camera/camera_info",
                    "camera/points",
                )
            ),
            "rgbd_sync",
        )
        check(
            all(
                v["mode"] == "fusion"
                and v["cloud_points"] > 0
                and (folder / v["scan"]).is_file()
                for v in views
            ),
            "pointcloud",
        )
        check(
            all(
                sum(c["accepted"] for c in v["instances"]) == 1
                and any(
                    c["pose"] == v["pose"]
                    and c["accepted"]
                    and c["white_fraction"] >= 0.60
                    and c["pose"]["yaw_rad"] is not None
                    and math.isclose(
                        math.sqrt(c["pointnet"]["mug"] * c["clip"]["mug"]),
                        v["scores"]["mug"],
                    )
                    for c in v["instances"]
                )
                for v in views
                if v["event"] == "seen"
            ),
            "fusion_decision",
        )
        if data["fixture"]["clutter"]:
            check(
                any(len(v["instances"]) >= 2 and v["event"] == "seen" for v in views),
                "instance_separation",
            )
    attempts = [i for i, e in enumerate(events) if e["tool"] == "grasp"]
    check(
        len(attempts) == len(picks) <= 2
        and all(
            i > 0
            and events[i - 1]["tool"] == "inspect"
            and events[i - 1]["observation"]["event"] == "seen"
            and events[i - 1]["observation"]["scores"]["mug"] >= 0.8
            for i in attempts
        ),
        "fresh_grasp",
    )
    for i, pick in zip(attempts, picks):
        if "camera/points" in data["ros2"]:
            chosen = events[i - 1]["observation"]["pose"]
            check(
                84 <= pick["gap_mm"] <= 100
                and pick["gap_mm"] == chosen["gap_mm"]
                and pick["yaw_rad"] == chosen["yaw_rad"]
                and abs(chosen["diameter_mm"] - data["fixture"]["diameter_mm"]) < 3,
                "adaptive_grasp",
            )
        if pick["event"] == "miss":
            f = pick["forces_n"]
            check(
                max(f.get("kitchen_top", 0), f.get("side_top", 0)) >= 1
                and max(f.get("pad_a", 0), f.get("pad_b", 0)) <= 0.05
                and i + 1 < len(events)
                and events[i + 1]["observation"]["event"] == "recovered",
                "safe_miss",
            )
    check(data["cart_contacts"] == 0, "cart_contact")
    check(
        data["ros2"]["arm/joint_trajectory"] == len(plans) == data["arm"]["segments"],
        "ros_plans",
    )
    check(all(p.get("final_error_rad", 1) < 0.015 for p in plans), "tracking")
    if name == "interlock":
        check(
            mcu["faults"] & 2 and mcu["final_state"] == 4 and not picks and not plans,
            "latched_fault",
        )
    else:
        check(mcu["faults"] == 0 and mcu["final_state"] == 0, "driver_fault")
    if EXPECTED[name] == "delivered":
        check(data["delivered"] and picks and picks[-1]["event"] == "lifted", "grasp")
        check(
            data["localization_errors_m"] and max(data["localization_errors_m"]) < 0.01,
            "localization",
        )
        check(data["arm"].get("lift_m", 0) >= 0.10, "lift")
        check(
            data["ros2"]["gripper/gap_mm"] >= 2
            and any(any(abs(v) > 0 for v in r["h743"]["duty"][2:]) for r in rows),
            "jaw_control",
        )
        carry = [r["arm"] for r in rows if r["phase"] == "carry"]
        check(
            carry
            and all(
                min(x["contact_n"].get(p, 0) for p in ("pad_a", "pad_b")) >= 1
                and x["tilt_deg"] <= 10
                for x in carry
            ),
            "sustained_contact",
        )
        lift = [r["arm"] for r in rows if r["phase"] == "lift"]
        check(
            lift
            and lift[-1]["cup"][2] - 0.435 >= 0.10
            and min(lift[-1]["contact_n"].get(p, 0) for p in ("pad_a", "pad_b")) >= 1,
            "physical_lift",
        )
        settled = [r["arm"] for r in rows if r["phase"] == "settle"]
        check(
            len(settled) >= 10
            and all(
                x["contact_n"].get("delivery_top", 0) >= 1
                and not {"pad_a", "pad_b"}.intersection(x["contact_n"])
                and x["tilt_deg"] <= 4
                and abs(x["cup"][2] - 0.435) <= 0.003
                and math.dist(x["cup"][:2], (2.4, -2.31)) <= 0.025
                for x in settled
            )
            and data["arm"].get("placement", {}).get("error_m", 1) < 0.025,
            "placement",
        )
    else:
        check(not data["delivered"] and not data["arm"]["placed"], "false_delivery")
    if name == "recovery":
        hits = [r["blocked_cell"] for r in data["routes"] if "blocked_cell" in r]
        check(
            data["replans"] >= 1
            and hits
            and any(
                hits[0] in r["avoided"]
                and hits[0] not in r["path"]
                and r.get("outcome") == "arrived"
                for r in data["routes"]
            ),
            "detour",
        )
        check(len({round(r["cart"][1], 3) for r in rows}) > 5, "moving_cart")
        check(
            len(picks) == 2
            and picks[0]["event"] == "miss"
            and any(e["tool"] == "recover" for e in events),
            "miss_recovery",
        )
        check(
            len(views) >= 3
            and views[0]["label"] == "apple"
            and sum(v["event"] == "seen" for v in views) >= 2,
            "visual_search",
        )
    if name in {"near", "nominal", "recovery"}:
        station = "side" if name == "near" else "kitchen"
        check(
            bool(views)
            and views[-1]["target"] == station
            and views[-1]["pose"] is not None,
            "object_site",
        )
    if name == "missing":
        check(
            not picks
            and not plans
            and {v["label"] for v in views} == {"apple", "empty"},
            "visual_veto",
        )
    if name == "retry_limit":
        check(
            len(picks) == 2 and all(p["event"] == "miss" for p in picks),
            "bounded_retries",
        )
    return {
        "scenario": name,
        "passed": not failed,
        "failed": failed,
        "status": data["status"],
        "sim_s": round(data["elapsed_s"], 2),
        "grasps": len(picks),
        "replans": data["replans"],
        "segments": len(plans),
        "h743_ticks": mcu["ticks"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    parser.add_argument(
        "--archive",
        type=Path,
        help="Write only the validated logs, plans and referenced frames",
    )
    args = parser.parse_args()
    if args.suite.is_file():
        if args.archive:
            parser.error("--archive requires a directory")
        with zipfile.ZipFile(args.suite) as src:
            checks = [validate(zipfile.Path(src) / n, n) for n in EXPECTED]
    else:
        checks = [validate(args.suite / n, n) for n in EXPECTED]
        if args.archive and all(c["passed"] for c in checks):
            with zipfile.ZipFile(
                args.archive, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.writestr("suite.json", json.dumps(checks, indent=2) + "\n")
                for name in EXPECTED:
                    folder = args.suite / name
                    views = json.loads((folder / "result.json").read_text())[
                        "perception"
                    ]
                    for file in [
                        "trace.jsonl",
                        "plans.json",
                        "result.json",
                        *[v["image"] for v in views],
                        *[v["scan"] for v in views if "scan" in v],
                    ]:
                        if Path(file).name != file:
                            raise ValueError("Expected a filename")
                        archive.write(folder / file, name + "/" + file)
    print(json.dumps(checks, indent=2))
    raise SystemExit(not all(c["passed"] for c in checks))
