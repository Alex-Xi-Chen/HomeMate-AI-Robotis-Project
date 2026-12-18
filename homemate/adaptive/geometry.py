"""Audit the short motion and compare the two rear descent interpolations."""

from __future__ import annotations

import math
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from ..autonomy.scene import STATIONS
from ..dispatch.kinematics import cross_matrix
from ..dispatch.manager import LETTERS
from ..dispatch.report import row_for
from ..dispatch.scenes import trials
from ..imitation.archive import records
from ..imitation.motion import radial_path, spline
from ..manipulation.model import JOINTS, urdf
from ..rgbd.audit import require
from ..team.agents import MAX_PICK_REACH_M, forward_reach
from .docking import BRAKE_M, MAX_ADVANCE_M, MIN_RANGE_M, PERIOD_S, SPEED, TARGET_M
from .scenes import ROOT


def verify_dock(r, rows, *, pilot=False):
    events = r["events"]
    moves = [
        e
        for e in events
        if e["tool"] == "change_view" and "travel_m" in e["observation"]
    ]
    require(len(moves) <= 1, "second docking attempt")
    travel = [row for row in rows if row["phase"] == "fine_dock"]
    require(bool(moves) == bool(travel), "docking trace missing")
    for call in r["team"]["inferences"]:
        require(
            call.get("radial", False) == (bool(moves) and not pilot), "wrong path type"
        )
    if not moves:
        return {}
    move = moves[0]
    i = move["step"] - 1
    start = next(row for row in reversed(rows) if row["step"] <= i)
    end = travel[-1]
    before, after = (events[j]["observation"] for j in (i - 1, i + 1))
    origin = (start["x"], start["y"])
    reach = forward_reach(before)
    obs = move["observation"]
    require(
        move["permit"]
        and before["view"] == "front_rgb"
        and MAX_PICK_REACH_M < reach <= TARGET_M + MAX_ADVANCE_M + 0.01
        and before["stamp"] == start["time_s"] == move["start_s"]
        and np.allclose(before["odom"], [*origin, start["yaw"]], rtol=0, atol=1e-9),
        "docking observation",
    )
    require(5 <= len(travel) <= 40, "docking samples")
    previous = start
    for n, row in enumerate(travel):
        driving = n < len(travel) - 4
        distance = math.dist(origin, (previous["x"], previous["y"]))
        if driving:
            require(
                previous["front_m"] > MIN_RANGE_M + BRAKE_M + SPEED * PERIOD_S
                and distance < min(MAX_ADVANCE_M, reach - TARGET_M) - BRAKE_M
                and abs(math.remainder(previous["yaw"] + math.pi / 2, math.tau))
                <= 0.04,
                "unsafe docking command",
            )
        require(
            row["step"] == move["step"]
            and math.isclose(row["time_s"] - previous["time_s"], PERIOD_S, abs_tol=1e-8)
            and row["front_m"] >= MIN_RANGE_M
            and row["cmd_vel"] == {"linear": SPEED if driving else 0.0, "angular": 0.0},
            "invalid docking trace",
        )
        previous = row
    require(
        0 < obs["travel_m"] <= MAX_ADVANCE_M
        and obs["final_range_m"] == end["front_m"]
        and math.isclose(math.dist(origin, (end["x"], end["y"])), obs["travel_m"])
        and math.isclose(start["y"] - end["y"], obs["advance_m"])
        and obs["initial_reach_m"] == reach
        and math.isclose(move["end_s"], end["time_s"]),
        "docking distance",
    )
    require(
        after["view"] == "review_rgb"
        and after["scan"] != before["scan"]
        and after["stamp"] > end["time_s"]
        and after["target"] == before["target"],
        "stale rescan",
    )
    final = forward_reach(after) if after["ok"] else None
    if r["team"]["inferences"]:
        require(
            final is not None
            and final <= MAX_PICK_REACH_M
            and events[i + 2]["tool"] == "grasp"
            and events[i + 2]["permit"]
            and r["team"]["inferences"][0]["scan"] == after["scan"]
            and math.dist(before["pose"]["xy"], after["pose"]["xy"]) <= 0.018,
            "invalid reacquisition",
        )
    return {
        "advance_mm": round(1000 * obs["travel_m"], 4),
        "initial_reach_mm": round(1000 * reach, 4),
        "rescan_reach_mm": round(1000 * final, 4) if final else None,
        "min_range_mm": round(min(x["front_m"] for x in travel) * 1000, 4),
    }


def board_gap(base, knots, station):
    """Signed y clearance of the URDF hand envelope to the front plane of the backboard."""
    hand = ET.fromstring(urdf()).find("link[@name='hand']/collision")
    offset = np.fromstring(hand.find("origin").get("xyz"), sep=" ")
    extent = np.fromstring(hand.find("geometry/box").get("size"), sep=" ") / 2
    # Kitchen and side worktops share the same mount and 10 mm thick board.
    plane = STATIONS[station][1][1] - 0.153 + 0.005
    k = cross_matrix(base[4:7])
    rot = np.eye(3) + 2 * base[3] * k + 2 * k @ k
    gaps = []
    for q in knots:
        y = base[1]
        axis = rot[1]
        for (_, _, translation, joint, _, _), angle in zip(JOINTS, q, strict=True):
            y += axis @ translation
            j = cross_matrix(joint)
            axis = axis @ (
                np.eye(3) + math.sin(angle) * j + (1 - math.cos(angle)) * j @ j
            )
        gaps.append(1000 * (y + axis @ offset - abs(axis) @ extent - plane))
    return np.array(gaps)


def diagnostics(seen):
    name = "back-express"
    values = {}
    for mode in LETTERS:
        with (
            ZipFile(ROOT / "pilot" / f"{mode}.zip") as pilot,
            ZipFile(ROOT / "straight" / f"{mode}.zip") as final,
        ):
            old, rows, plans = records(pilot, name)
            new, final_rows, executed = records(final, name)
            row, _ = row_for(final, mode, name, *trials()[name], seen)
            a, b = (r["team"]["inferences"][0] for r in (old, new))
            require(
                verify_dock(old, rows, pilot=True) == verify_dock(new, final_rows)
                and old["team"]["controller"] == mode
                and len(old["perception"]) == len(new["perception"]) == 3
                and old["status"] == "arm_collision"
                and len(plans) == 1
                and plans[0]["phase"] == "approach"
                and old["mcu"]["stop_confirmed"]
                and row["correct_delivery"]
                and new["team"]["controller"] == mode
                and np.allclose(a["prediction"], b["prediction"], rtol=0, atol=1e-6),
                "unpaired interpolation study",
            )
            for i in range(1, 4):
                require(
                    pilot.read(f"inputs/{name}-{i}.npz")
                    == final.read(f"inputs/{name}-{i}.npz"),
                    "changed input",
                )
            base = rows[-1]["arm"]["qpos"]
            q0 = np.array(base[9:15])
            goal = np.array(a["prediction"][1][:6])
            _, linear = spline(q0, goal)
            _, radial = radial_path(q0, goal)
            require(
                np.allclose(radial, executed[1]["positions"], rtol=0, atol=1e-7),
                "wrong wrist path",
            )
            first, second = (board_gap(base, k, "kitchen") for k in (linear, radial))
            require(min(first) < 0 < min(second), "board envelope")
            values[mode] = {
                "joint_gap_mm": first.tolist(),
                "radial_gap_mm": second.tolist(),
                "original_min_mm": float(min(first)),
                "new_min_mm": float(min(second)),
                "lift_mm": row["lift_mm"],
                "placement_mm": row["placement_mm"],
            }
    return values
