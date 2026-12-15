"""Shared coffee mission for classical and learned simulation controllers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..action.skills import Skills
from ..cognition.tools import dispatch_tool
from .drive import MAX_SAMPLE_GAP_S, Velocity

COFFEE = "coffee.kitchen"


def run_mission(
    skills: Skills,
    device: str | None = None,
    on_phase: Callable[[str], None] | None = None,
    inspect_cup: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the existing tool stack. Only the offline demo advances the IoT clock."""
    drive = skills.robot_ctrl.drive
    if drive is None:
        raise ValueError("A closed-loop drive is required for this mission")
    events = []

    def call(tool: str, **args: str) -> bool:
        if on_phase:
            on_phase(tool)
        result = dispatch_tool(skills, tool, args)
        events.append({"tool": tool, "output": result})
        return result["ok"]

    ok = call("navigate_to_device", device_id=device or COFFEE)
    if ok and device is None:
        ok = call("set_device", device_id=COFFEE, action="brew")
        if ok:
            # Use actual simulated time and the coffee maker's readiness signal.
            if on_phase:
                on_phase("brewing")
            state = drive.base.observe()
            deadline = state.time_s + 8
            while skills.iot.get(COFFEE).state["brewing"]:
                if state.time_s >= deadline:
                    drive.base.stop()
                    raise TimeoutError("Coffee maker did not report ready")
                prev = state
                state = drive.base.step(Velocity())
                elapsed = state.time_s - prev.time_s
                if not 0 < elapsed <= MAX_SAMPLE_GAP_S:
                    drive.base.stop()
                    raise TimeoutError("Stale base feedback while waiting for coffee")
                skills.iot.tick(elapsed)
                if drive.on_sample:
                    drive.on_sample(state, Velocity())
            if inspect_cup is not None:
                if on_phase:
                    on_phase("inspect_cup")
                try:
                    inspection = inspect_cup()
                finally:
                    drive.base.stop()
                events.append({"tool": "inspect_cup", "output": inspection})
                ok = inspection["ok"]
            if ok:
                ok = call("pickup_item", device_id=COFFEE) and call("deliver_item")
    return {
        "ok": ok,
        "tile": skills.robot.pos,
        "events": events,
        "last_drive": skills.robot_ctrl.last_drive,
    }
