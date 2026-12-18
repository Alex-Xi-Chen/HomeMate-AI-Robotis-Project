"""Domain proposals, without any simulator or actuator handles."""

from __future__ import annotations

import math
from typing import TypedDict

from .safety import MAX_FRAMES, OWNERS


class Round(TypedDict, total=False):
    legal: dict[str, str]
    options: dict[str, str]
    hints: list[dict]
    frame: dict | None
    station: str | None
    recent: list[str]
    remembered: str | None
    anchor: list[float] | None
    frames: int
    check_reach: bool
    tool: str
    scores: dict
    context: str
    selector: str
    decision_ms: float


def recommend(state, agent, reason, options=None):
    return {
        "hints": [*state["hints"], {"agent": agent, "reason": reason}],
        "options": state["options"] if options is None else options,
    }


def navigation(state):
    options = state["options"]
    destinations = [n for n in options if n.startswith("visit_")]
    hint = state["remembered"]
    if hint and len(destinations) > 1 and "visit_" + hint in destinations:
        key = "visit_" + hint
        return recommend(state, "navigation", "recent_delivery", {key: options[key]})
    if "detour" in options:
        return recommend(
            state, "navigation", "laser_detour", {"detour": options["detour"]}
        )
    if destinations or "transport" in options:
        return recommend(state, "navigation", "route_available")
    return {}


def perception(state):
    options = state["options"]
    if "inspect" not in options:
        return {}
    frame = state["frame"]
    if "grasp" in options and frame and frame["vlm"]["ok"]:
        return recommend(
            state, "perception", "aligned_and_text_agree", {"grasp": options["grasp"]}
        )
    if "grasp" in options:
        return recommend(
            state,
            "perception",
            "check_text_disagreement",
            {"inspect": options["inspect"]},
        )
    return recommend(state, "perception", "acquire_rgbd")


def manipulation(state):
    for act, reason in [
        ("recover", "unload_and_stow"),
        ("place", "verify_support"),
        ("grasp", "fresh_pose_and_measured_width"),
    ]:
        if act in state["options"]:
            return recommend(
                state, "manipulation", reason, {act: state["options"][act]}
            )
    return {}


MAX_PICK_REACH_M = 0.55


def forward_reach(frame):
    """Project the observed cup into the forward axis of the parked base."""
    x, y, yaw = frame["odom"]
    u, v = frame["pose"]["xy"]
    reach = math.cos(yaw) * (u - x) + math.sin(yaw) * (v - y)
    if not math.isfinite(reach) or reach <= 0:
        raise ValueError("invalid_pick_range")
    return reach


def too_far(state):
    f = state["frame"]
    return bool(
        state.get("check_reach")
        and f
        and f["ok"]
        and forward_reach(f) > MAX_PICK_REACH_M
    )


def review_need(frame):
    if not frame:
        return None
    if not frame["ok"]:
        if frame["vlm"]["ok"] and frame["scores"]["mug"] >= 0.5:
            return "uncertain_geometry_or_color"
        return None
    evidence = frame["shape_check"]
    span = evidence["protrusion_mm"]
    if span is None or span < 30:
        return "short_protrusion"
    if sum(c["score"] >= 0.80 for c in frame["instances"]) > 1:
        return "competing_instances"
    if not frame["vlm"]["ok"] or frame["scores"]["mug"] < 0.95:
        return "low_confidence"
    return None


def review_failure(frame, prior):
    """Geometry checks shared by the proposer and the independent allowlist."""
    if prior is not None and not math.dist(frame["pose"]["xy"], prior) <= 0.018:
        return "different_object"
    shape = frame["shape_check"]
    if not (shape["protrusion_mm"] or 0) >= 30 or (
        shape["dark_ratio"] is not None and not shape["dark_ratio"] >= 0.5
    ):
        return "lid_or_latch"
    return None


def reflection(state):
    if "recover" in state["options"]:
        return recommend(state, "reflection", "discard_pose_after_miss")
    frame = state["frame"]
    if not frame:
        return {}
    need = "outside_pick_range" if too_far(state) else review_need(frame)
    if frame["view"] == "front_rgb":
        if need and state["frames"] < MAX_FRAMES:
            return recommend(
                state,
                "reflection",
                need,
                {"change_view": "Move to a safe second viewpoint."},
            )
        if need and frame["ok"]:
            return recommend(
                state, "reflection", "no_review_budget", {"decline": "Abstain."}
            )
        if frame["ok"] and "miss" in state["recent"]:
            return recommend(state, "reflection", "fresh_pose_after_recovery")
        return recommend(state, "reflection", "primary_checked")
    if not frame["ok"]:
        return recommend(state, "reflection", "second_view_rejected")
    reason = (
        "still_out_of_range"
        if too_far(state)
        else review_failure(frame, state.get("anchor"))
    )
    if reason:
        return recommend(
            state, "reflection", reason, {"decline": "Reject inconsistent second view."}
        )
    return recommend(
        state, "reflection", "second_view_confirmed", {"grasp": state["legal"]["grasp"]}
    )


def graph(mode, supervisor, safety):
    from langgraph.graph import END, START, StateGraph

    pipeline = StateGraph(Round)
    stages = []
    if mode != "A":
        stages.extend([navigation, perception, manipulation])
    if mode == "D":
        stages.append(reflection)
    stages.extend([supervisor, safety])
    prev = START
    for impl in stages:
        pipeline.add_node(impl.__name__, impl)
        pipeline.add_edge(prev, impl.__name__)
        prev = impl.__name__
    pipeline.add_edge(prev, END)
    return pipeline.compile()


def legal_extensions(state, mode):
    """An independent upper bound on tools a specialist may propose."""
    actions = state["legal"].copy()
    f = state["frame"]
    if mode == "D" and f:
        if f["view"] == "front_rgb" and (review_need(f) or too_far(state)):
            actions.pop("grasp", None)
            if state["frames"] < MAX_FRAMES:
                actions["change_view"] = "review"
        if (
            f["view"] == "review_rgb"
            and f["ok"]
            and (review_failure(f, state.get("anchor")) or too_far(state))
        ):
            actions.pop("grasp", None)
        if f["ok"]:
            actions["decline"] = "abstain"
    if not set(actions) <= set(OWNERS):
        raise ValueError("unknown_skill")
    return actions
