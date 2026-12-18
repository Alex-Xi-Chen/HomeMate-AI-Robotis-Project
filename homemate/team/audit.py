"""Recompute permissible actions, motion and outcome checks from the evidence bundle."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict
from itertools import pairwise

from ..autonomy.navigation import route
from ..autonomy.react import DEFAULT_GOAL, MAX_ACTIONS, MAX_GRASPS, MAX_REPLANS, Task
from ..autonomy.scene import DROP, STATIONS
from ..control.drive import TILE_M, Velocity
from ..cross.protocol import valid_observation
from ..rgbd.audit import require
from ..world.apartment import Apartment
from .agents import (
    legal_extensions,
    manipulation,
    navigation,
    perception,
    reflection,
    review_need,
)
from .inputs import check_frame
from .safety import MAX_CHOICES, MAX_FRAMES, OWNERS, check


def motion(r, rows, plans):
    mcu, ros = r["mcu"], r["ros2"]
    require(
        mcu["mode"] == "SIL" and mcu["stop_confirmed"] and mcu["crc_errors"] == 0,
        "shutdown",
    )
    if r["fixture"]["interlock"]:
        require(
            mcu["faults"] & 2
            and mcu["final_state"] == 4
            and not plans
            and not r["grasps"],
            "latched driver fault",
        )
    else:
        require(mcu["faults"] == mcu["final_state"] == 0, "driver fault")
    require(r["cart_contacts"] == 0, "cart contact")
    require(
        len(rows)
        == ros["odom"]
        == ros["scan"]
        == ros["gripper/measured_mm"]
        == ros["h743/status"]
        > 1,
        "ROS telemetry",
    )
    require(
        ros["arm/joint_trajectory"] == len(plans) == r["arm"]["segments"]
        and all(p["final_error_rad"] < 0.015 for p in plans),
        "trajectory tracking",
    )
    require(
        all(
            ros[k] == len(r["perception"])
            for k in (
                "camera/image_raw",
                "camera/depth/image_raw",
                "camera/points",
                "camera/camera_info",
            )
        ),
        "RGB-D topics",
    )
    for row in rows:
        Velocity(**row["cmd_vel"])
        h = row["h743"]
        require(
            h["state"] == 3 and h["flags"] & 3 == 1 and not h["faults"],
            "drive permission",
        )
    for a, b in pairwise(rows):
        require(
            math.isclose(b["time_s"] - a["time_s"], 0.05, abs_tol=1e-6)
            and b["h743"]["ack"] > a["h743"]["ack"]
            and b["h743"]["tick"] - a["h743"]["tick"] == 10,
            "stale SIL feedback",
        )
        if "cup" in a["arm"]:
            require(
                math.dist(a["arm"]["cup"], b["arm"]["cup"]) < 0.04,
                "object discontinuity",
            )
    require(
        r["delivered"] == r["arm"]["placed"] == (r["status"] == "delivered"),
        "delivery state",
    )
    if not r["delivered"]:
        return
    carry = [row["arm"] for row in rows if row["phase"] == "carry"]
    lift = [row["arm"] for row in rows if row["phase"] == "lift"]
    settled = [row["arm"] for row in rows if row["phase"] == "settle"]
    require(
        r["grasps"][-1]["event"] == "lifted"
        and r["arm"]["lift_m"] >= 0.10
        and lift
        and lift[-1]["cup"][2] >= 0.535
        and carry
        and all(
            min(x["contact_n"].get(p, 0) for p in ("pad_a", "pad_b")) >= 1
            and x["tilt_deg"] <= 10
            for x in [lift[-1], *carry]
        ),
        "grip and carry",
    )
    require(
        len(settled) >= 10
        and all(
            x["contact_n"].get("delivery_top", 0) >= 1
            and not {"pad_a", "pad_b"}.intersection(x["contact_n"])
            and x["tilt_deg"] <= 4
            and abs(x["cup"][2] - 0.435) <= 0.003
            and math.dist(x["cup"][:2], (2.4, -2.31)) <= 0.025
            for x in settled
        )
        and r["arm"]["placement"]["error_m"] < 0.025,
        "stable placement",
    )


def replay(r, rows, facts, model=None, native=False, *, predicted_gaps=None):
    """Rebuild the decision graph independently using only pre-action observations."""
    t = r["team"]
    mode = t["mode"]
    events = r["events"]
    require(
        0 < len(events) <= MAX_ACTIONS and t["permissions"] == len(events),
        "action budget or denied action",
    )
    require(
        [e["observation"] for e in events if e["tool"] == "inspect"] == r["perception"],
        "ordered inputs",
    )
    require(
        len(r["perception"]) <= MAX_FRAMES and len(r["grasps"]) <= MAX_GRASPS,
        "skill budgets",
    )
    task = Task(r["goal"])
    home = Apartment()
    blocked = set()
    anchor = last = source = None
    frames = chooses = picks = paths = 0
    recent = {}
    for i, e in enumerate(events):
        tool, obs, now = e["tool"], e["observation"], e["start_s"]
        before = next(row for row in reversed(rows) if row["step"] <= i)
        require(
            e["step"] == i + 1
            and e["owner"] == OWNERS[tool]
            and e["permit"]
            and abs(before["time_s"] - now) < 1e-6
            and e["end_s"] >= now,
            "unbound action",
        )
        start = round(before["x"] / TILE_M), round(-before["y"] / TILE_M)
        legal = task.options(
            {k: len(route(home, start, v[0], blocked)) - 1 for k, v in STATIONS.items()}
        )
        if (
            not legal
            and last
            and last["view"] == "front_rgb"
            and review_need(last)
            and mode == "D"
        ):
            task.status = "active"
        if frames >= MAX_FRAMES and "grasp" in legal:
            legal.pop("inspect", None)
        state = {
            "legal": legal,
            "options": legal,
            "hints": [],
            "station": task.at,
            "frame": last,
            "remembered": t["hint"],
            "frames": frames,
            "check_reach": t.get("check_reach", False),
            "anchor": anchor,
            "recent": recent.get(task.at, [])[:6],
        }
        if mode != "A":
            for role in (navigation, perception, manipulation):
                state.update(role(state))
        if mode == "D":
            state.update(reflection(state))
        require(
            state["options"] == e["options"]
            and e["hints"] == state["hints"]
            and tool in e["options"],
            "proposal mismatch",
        )
        choices = e["options"]
        context = "Observation: " + (
            " | ".join(task.observations[-4:]) or "no table inspected yet."
        )
        require(context == e["context"], "unexpected supervisor input")
        if len(choices) > 1:
            chooses += 1
            require(
                e["selector"] == r["policy"]
                and e["logits"].keys() == choices.keys()
                and tool == max(e["logits"], key=e["logits"].get),
                "model choice",
            )
            if model is not None:
                chosen, scores = model.choose(task.goal, context, choices)
                require(
                    chosen == tool
                    and all(abs(scores[k] - e["logits"][k]) < 0.005 for k in scores),
                    "model replay",
                )
        else:
            require(e["selector"] == "guard" and not e["logits"], "forced choice")
        h = before["h743"]
        status = (h["state"], h["ack"], h["tick"], h["faults"], h["flags"], 0)
        reason = check(
            {"tool": tool, "owner": e["owner"], "stamp": now, "step": i + 1},
            task,
            status,
            now,
            last,
            frames,
            task.carrying,
            legal_extensions(state, mode),
        )
        require(reason == "ok", reason)
        if tool in ("visit_side", "visit_kitchen", "transport", "detour", "wait"):
            path = t["paths"][paths]
            nav = r["routes"][paths]
            paths += 1
            if tool == "detour":
                blocked.add(tuple(events[i - 1]["observation"]["cell"]))
            goal = DROP if nav["target"] == "drop" else STATIONS[nav["target"]][0]
            require(
                tuple(path["from"]) == start
                and tuple(path["to"]) == goal
                and nav["avoided"]
                == path["blocked"]
                == [list(p) for p in sorted(blocked)]
                and path["path"]
                == nav["path"]
                == [list(p) for p in route(home, start, goal, blocked)]
                and path["navfn"] >= 0,
                "route or NavFn failure",
            )
            if native:
                from .navigation import cost

                require(
                    abs(cost(home, start, goal, blocked) - path["navfn"]) < 1e-4,
                    "native NavFn disagreement",
                )
        if tool == "inspect":
            frames += 1
            camera = (
                "review_rgb"
                if i and events[i - 1]["tool"] == "change_view"
                else "front_rgb"
            )
            require(
                obs["view"] == camera
                and obs["target"] == task.at
                and valid_observation(obs)
                and obs["mode"] == "cross"
                and abs(e["end_s"] - obs["stamp"]) < 1e-6,
                "sensor evidence",
            )
        if tool == "grasp" and not (
            predicted_gaps is not None and obs["event"] == "halt"
        ):
            p = r["grasps"][picks]
            picks += 1
            offset = 0.072 if picks <= r["fixture"]["misses"] else 0
            pose = last["pose"]
            gap = (
                pose["gap_mm"] if predicted_gaps is None else predicted_gaps[picks - 1]
            )
            require(
                obs["event"] == p["event"]
                and p["gap_mm"] == gap
                and abs(gap - pose["gap_mm"]) <= 1.5
                and p["yaw_rad"] == pose["yaw_rad"]
                and p["injected_offset_m"] == offset
                and math.dist(
                    p["commanded_xy"], (pose["xy"][0] + offset, pose["xy"][1])
                )
                < 1e-6,
                "grasp command",
            )
            if p["event"] == "miss":
                force = p["forces_n"]
                require(
                    max(force.get(k, 0) for k in ("side_top", "kitchen_top")) >= 1
                    and max(force.get(k, 0) for k in ("pad_a", "pad_b")) <= 0.05
                    and events[i + 1]["tool"] == "recover",
                    "miss",
                )
            if p["event"] == "lifted":
                source = task.at
        station = obs.get("target", task.at)
        if facts is not None:
            f = facts[i]
            require(
                [e["step"], e["owner"], station, obs["event"]] == f[1:5]
                and all(obs[k] == v for k, v in json.loads(f[5]).items()),
                "journal evidence",
            )
            recent.setdefault(station, []).insert(0, obs["event"])
        if tool == "change_view":
            anchor = task.target["xy"] if task.target else None
            task.target = None
            task.inspected.discard(task.at)
            task.observations.append("New viewpoint. Reacquire target.")
            task.rescanned = False
        else:
            if tool != "inspect":
                anchor = None
            task.update(tool, obs)
        last = obs if tool == "inspect" else None
    if task.status == "active":
        task.options({name: 1 for name in STATIONS})
    require(
        task.status == r["status"]
        and task.replans == r["replans"] <= MAX_REPLANS
        and picks == len(r["grasps"])
        and paths == len(t["paths"]) == len(r["routes"])
        and chooses == t["choices"] <= MAX_CHOICES,
        "terminal or budget mismatch",
    )
    return source


def verify(
    z,
    mode,
    scenarios,
    detector=None,
    model=None,
    *,
    policy="Qwen2.5-0.5B-Instruct/ONNX-int8",
):
    memory = mode in ("C", "D")
    journal = json.loads(z.read("world.json")) if memory else None
    history = []
    weights = None
    results = {}
    for num, (name, case) in enumerate(scenarios.items(), 1):
        r = json.loads(z.read(name + "/result.json"))
        t = r["team"]
        require(
            t["mode"] == mode
            and r["scenario"] == name
            and r["fixture"] == asdict(case)
            and r["goal"] == DEFAULT_GOAL
            and r["policy"] == policy,
            "protocol mismatch",
        )
        prior = next((x for x in reversed(history[-2:]) if x), None) if memory else None
        require(
            t["hint"] == prior and t["world_episode"] == (num if memory else None),
            "search prior",
        )
        rows = [json.loads(s) for s in z.read(name + "/trace.jsonl").splitlines()]
        plans = json.loads(z.read(name + "/plans.json"))["segments"]
        motion(r, rows, plans)
        facts = [x for x in journal["facts"] if x[0] == num] if memory else None
        source = replay(r, rows, facts, model, native=detector is not None)
        history.append(source if r["delivered"] else None)
        if memory:
            require(
                len(facts) == len(r["events"])
                and journal["episodes"][num - 1]
                == [
                    num,
                    hashlib.sha256(r["goal"].encode()).hexdigest(),
                    r["status"],
                    history[-1],
                ],
                "episode journal",
            )
        for j, f in enumerate(r["perception"], 1):
            weights = weights or f["checkpoint"]
            require(f["checkpoint"] == weights, "changed model")
            check_frame(z, f"{name}-{j}", f, detector)
        results[name] = r
    if memory:
        require(len(journal["episodes"]) == len(results), "extra memory")
    return results
