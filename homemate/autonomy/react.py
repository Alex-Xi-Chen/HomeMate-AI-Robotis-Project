"""Bounded ReAct tool selection with a sensor-dependent action allowlist.

Only the task goal, abstract observations and legal skill descriptions reach
the policy. The model has no actuator channel, scene ID or success shortcut.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

MAX_ACTIONS = 22
MAX_GRASPS = 2
MAX_REPLANS = 3
DEFAULT_GOAL = "请找到白色咖啡杯，送到客厅桌上。"


class Policy(Protocol):
    name: str

    def choose(
        self, goal: str, context: str, actions: dict[str, str]
    ) -> tuple[str, dict[str, float]]: ...


class Rules:
    """A reproducible comparison policy, never a silent model fallback."""

    name = "rules"

    def choose(self, goal, context, actions):
        return next(iter(actions)), {}


@dataclass
class Task:
    goal: str = DEFAULT_GOAL
    inspected: set[str] = field(default_factory=set)
    at: str | None = None
    pending: str | None = None
    target: dict | None = None
    carrying: bool = False
    missed: bool = False
    attempts: int = 0
    replans: int = 0
    waits: int = 0
    rescanned: bool = False
    status: str = "active"
    observations: list[str] = field(default_factory=list)

    def __post_init__(self):
        if (
            not 0 < len(self.goal) <= 160
            or any(x in self.goal for x in ("<", ">", "\n"))
            or not any(
                x in self.goal.lower() for x in ("咖啡杯", "白杯", "白色杯", "mug")
            )
        ):
            raise ValueError("Only the calibrated white mug delivery task is supported")

    def options(self, distances):
        if self.status != "active":
            return {}
        if self.missed:
            return {"recover": "Open, retreat and stow before checking the mug again."}
        if self.pending:
            if self.replans >= MAX_REPLANS:
                self.status = "route_limit"
                return {}
            actions = {
                "detour": "Mark the detected obstacle and compute a safe A* detour."
            }
            if not self.waits:
                actions["wait"] = "Wait one second, then check if the path is clear."
            return actions
        if self.carrying:
            if self.at == "drop":
                return {
                    "place": "Lower, release and verify the mug on the destination table."
                }
            return {"transport": "Carry the verified mug to the living room."}
        if self.target:
            actions = {"grasp": "Use the current RGB target to grasp and verify lift."}
            if not self.rescanned:
                actions["inspect"] = "Double-check the target with a fresh image."
            return actions
        if self.at and self.at not in self.inspected:
            return {"inspect": "Inspect the current worktop using the RGB camera."}
        actions = {}
        for name, cost in sorted(distances.items(), key=lambda item: item[1]):
            if name not in self.inspected and cost > 0:
                actions["visit_" + name] = (
                    f"Search the {name} table, {cost} steps away."
                )
        if not actions:
            self.status = (
                "not_found" if len(self.inspected) == len(distances) else "unreachable"
            )
        return actions

    def update(self, tool, obs):
        event = obs["event"]
        self.observations.append(
            f"{tool}: {event} {obs.get('target', '')} {obs.get('label', '')}".strip()
        )
        if tool == "detour":
            self.replans += 1
        if tool == "wait":
            self.waits += 1
        self.pending = None
        if event == "obstacle":
            self.at = self.target = None
            self.pending = obs["target"]
        elif event == "arrived":
            self.at = obs["target"]
            self.rescanned = False
        elif event == "seen":
            self.rescanned = self.target is not None
            self.target = obs["pose"]
            self.inspected.add(self.at)
        elif event == "rejected":
            self.inspected.add(self.at)
            self.target = None
        elif event in ("lifted", "miss"):
            self.attempts += 1
            self.target = None
            self.carrying = event == "lifted"
            self.missed = event == "miss"
        elif event == "recovered":
            self.missed = False
            self.inspected.discard(self.at)
            self.rescanned = False
            if self.attempts >= MAX_GRASPS:
                self.status = "retry_limit"
        elif event == "placed":
            self.status = "delivered"
        elif event == "halt":
            self.status = obs["detail"]
        else:
            self.status = (
                "unreachable" if event == "unreachable" else "invalid_observation"
            )

    def choose(self, policy, actions):
        context = "Observation: " + (
            " | ".join(self.observations[-4:]) or "no table inspected yet."
        )
        if len(actions) == 1:
            return next(iter(actions)), {}, context
        choice, scores = policy.choose(self.goal, context, dict(actions))
        if choice not in actions:
            raise ValueError("Action rejected by the task guard")
        return choice, scores, context
