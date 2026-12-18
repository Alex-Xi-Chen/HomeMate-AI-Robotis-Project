"""Verify the new clearance check, including the original unsuccessful rear-edge picks."""

from __future__ import annotations

import json
import math
from zipfile import ZipFile

import numpy as np

from ..ablation.archive import decode
from ..imitation.archive import records
from ..imitation.motion import PAD_MARGIN_M, pad_clearance, spline
from ..rgbd.audit import require
from .scenes import MODES, REQUESTS, ROOT, trials

REAR = tuple("back-" + k for k in REQUESTS)


def check_logs(r, plans):
    calls = r["team"]["inferences"]
    for call in calls:
        trace = call.get("pad_clearance_mm", [])
        executed = plans[call["first_segment"] : call["last_segment"]]
        require(all(math.isfinite(v) for v in trace), "invalid clearance")
        if r["status"] == "unsafe_endpoint":
            require(not trace and not executed, "spline after endpoint veto")
        elif r["status"] == "forearm_pad_clearance":
            require(
                len(trace) == 1
                and trace[0] < 1000 * PAD_MARGIN_M
                and not executed
                and not plans
                and not r["grasps"],
                "missing clearance veto",
            )
        else:
            require(
                len(trace) == len(executed) > 0 and min(trace) >= 1000 * PAD_MARGIN_M,
                "unverified movement",
            )


def verify_distances(sim, r, rows, plans):
    check_logs(r, plans)
    for c in r["team"]["inferences"]:
        segments = plans[c["first_segment"] : c["last_segment"]]
        for j, logged in enumerate(c.get("pad_clearance_mm", [])):
            if j >= len(segments):
                # An approach blocked before publication leaves no trajectory in ROS.
                before = rows[-1]
                _, positions = spline(
                    np.asarray(c["joints"][:6]), np.asarray(c["prediction"][0][:6])
                )
            else:
                plan = segments[j]
                i = next(
                    i for i, row in enumerate(rows) if row["phase"] == plan["phase"]
                )
                before = rows[i - 1]
                positions = plan["positions"]
            sim.data.qpos[:] = before["arm"]["qpos"]
            if before["cart"] is not None:
                sim.data.mocap_pos[0] = before["cart"]
            value = 1000 * pad_clearance(sim, positions)
            require(abs(value - logged) < 1e-5, "replayed pad distance")


def compare(before, after, name, mode):
    old, rows, plans = records(before, name)
    current, _, commands = records(after, name)
    for i in range(1, len(old["perception"]) + 1):
        require(
            decode(before, f"{name}-{i}")[3] == decode(after, f"{name}-{i}")[3],
            "changed camera",
        )
    for r in (old, current):
        require(
            r["mcu"]["stop_confirmed"]
            and not r["delivered"]
            and not r["grasps"]
            and r["team"]["controller"] == mode
            and r["fixture"] == old["fixture"]
            and r["goal"] == old["goal"]
            and r["status"] == r["events"][-1]["observation"]["detail"]
            and r["events"][-1]["observation"]["event"] == "halt",
            "unexpected rear trial",
        )
    oldcall = old["team"]["inferences"][0]
    call = current["team"]["inferences"][0]
    skill = current["team"]["dispatches"][0]["selected"]
    require(
        skill == old["team"]["dispatches"][0]["selected"]
        and np.allclose(call["prediction"], oldcall["prediction"], atol=1e-6, rtol=0)
        and not commands
        and not current["ros2"]["arm/joint_trajectory"],
        "unpaired rear trial",
    )
    tracking = None
    if skill == "smolvla":
        require(
            old["status"] == "joint_tracking_error"
            and len(plans) == 1
            and current["status"] == "forearm_pad_clearance",
            "old tracking failure",
        )
        tracking = max(
            abs(np.asarray(rows[-1]["arm"]["qpos"][9:15]) - plans[0]["positions"][-1])
        )
        require(
            tracking > 0.015
            and math.isclose(plans[0]["final_error_rad"], tracking)
            and plans[0]["phase"] == "approach"
            and rows[-1]["phase"] == "approach",
            "final joint mismatch",
        )
        _, knots = spline(
            np.asarray(call["joints"][:6]), np.asarray(call["prediction"][0][:6])
        )
        require(np.allclose(knots, plans[0]["positions"]), "different approach")
    else:
        require(
            not plans and old["status"] == current["status"] == "unsafe_endpoint",
            "endpoint stop",
        )
    return {
        "mode": mode,
        "scenario": name,
        "skill": skill,
        "original_stop": old["status"],
        "old_segments": len(plans),
        "tracking_error_rad": float(tracking) if tracking is not None else None,
        "new_stop": current["status"],
        "new_segments": len(commands),
        "approach_clearance_mm": call.get("pad_clearance_mm", [None])[0],
    }


def compare_all():
    results = []
    for mode in MODES:
        with (
            ZipFile(ROOT / "before" / (mode + ".zip")) as orig,
            ZipFile(ROOT / (mode + ".zip")) as now,
        ):
            results.extend(compare(orig, now, k, mode) for k in REAR)
    return results


def physics():
    import mujoco as mj

    from ..autonomy.scene import Twin

    count = 0
    for mode in MODES:
        with (
            ZipFile(ROOT / (mode + ".zip")) as z,
            ZipFile(ROOT / "before" / (mode + ".zip")) as old,
        ):
            for name, (case, _) in trials().items():
                r, rows, plans = records(z, name)
                if not r["team"]["inferences"]:
                    continue
                sim = Twin(case)
                verify_distances(sim, r, rows, plans)
                count += sum(
                    len(c.get("pad_clearance_mm", [])) for c in r["team"]["inferences"]
                )
                if r["status"] == "forearm_pad_clearance":
                    _, prior, _ = records(old, name)
                    sim.data.qpos[:] = prior[-1]["arm"]["qpos"]
                    sim.data.mocap_pos[0] = prior[-1]["cart"]
                    mj.mj_fwdPosition(sim.model, sim.data)
                    pairs = [
                        {sim.model.body(sim.model.geom_bodyid[i]).name for i in c.geom}
                        for c in sim.data.contact
                        if c.dist < 0
                    ]
                    require({"forearm", "pad_b"} in pairs, "old contact not reproduced")
                    print(
                        "Reproduced original forearm / pad_b contact",
                        mode,
                        name,
                        flush=True,
                    )
    print("MuJoCo segment sweeps", count, flush=True)


if __name__ == "__main__":
    print(json.dumps(compare_all(), indent=2))
    physics()
