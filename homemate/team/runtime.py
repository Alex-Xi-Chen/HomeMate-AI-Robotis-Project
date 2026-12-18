"""A bounded LangGraph deliberation per ReAct action. One executor owns all writes."""

from __future__ import annotations

import time

from ..autonomy.mission import Episode
from ..autonomy.navigation import Navigator
from ..autonomy.react import MAX_ACTIONS
from ..autonomy.scene import STATIONS
from ..control import Velocity
from ..manipulation import ManipulationError
from .agents import graph, legal_extensions, review_need
from .navigation import ActionNavigator
from .safety import MAX_CHOICES, MAX_FRAMES, OWNERS, Arbiter, check


class TeamEpisode(Episode):
    def __init__(self, *args, mode, world, report, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.world = world
        self.report = report
        self.detector.camera = "front_rgb"
        self.anchor = None
        self.calls = 0
        self.source = None
        self.hint = world.hint() if world else None

    def change_view(self, station):
        """Use forward-only low-speed servo, then switch optical frames at rest."""
        self.set_phase("reposition")
        start = self.base.observe()
        y = STATIONS[station][1][1]
        try:
            for _ in range(18):
                state = self.base.observe()
                if (
                    state.y - y <= 0.503
                    or state.front_m <= 0.332
                    or start.y - state.y >= 0.025
                ):
                    break
                self.base.step(Velocity(0.04, 0))
        finally:
            self.base.stop()
        self.detector.camera = "review_rgb"
        end = self.base.observe()
        return {"event": "view_ready", "target": station, "advance_m": start.y - end.y}

    def supervisor(self, state):
        actions = state["options"]
        if not actions or not set(actions) <= set(legal_extensions(state, self.mode)):
            raise ValueError("invalid_proposal")
        if len(actions) > 1:
            if self.calls >= MAX_CHOICES:
                raise ValueError("choice_limit")
            self.calls += 1
        start = time.perf_counter()
        tool, scores, context = self.task.choose(self.policy, actions)
        return {
            "tool": tool,
            "scores": scores,
            "context": context,
            "selector": self.policy.name if len(actions) > 1 else "guard",
            "decision_ms": (time.perf_counter() - start) * 1000,
        }

    def safety(self, state):
        task = self.task
        tool = state["tool"]
        before = self.base.observe().time_s
        proposal = {
            "owner": OWNERS[tool],
            "tool": tool,
            "step": self.action,
            "stamp": before,
        }
        actions = legal_extensions(state, self.mode)

        def validate():
            return check(
                proposal,
                task,
                self.arm.jaw.status,
                self.base.observe().time_s,
                state["frame"],
                len(self.scans),
                self.arm.holding,
                actions,
            )

        decision_time = (time.perf_counter() - self.started) * 1000
        approved = False
        try:
            with self.gate.permit(proposal, validate):
                approved = True
                if tool == "change_view":
                    self.anchor = task.target["xy"] if task.target else None
                    task.target = None
                    obs = self.change_view(task.at)
                elif tool == "decline":
                    obs = {
                        "event": "rejected",
                        "target": task.at,
                        "detail": "failed_review",
                    }
                else:
                    obs = self.execute(tool, task)
        except (ManipulationError, ValueError, TimeoutError) as exc:
            obs = {"event": "halt", "detail": str(exc)}
        self.transition(tool, obs)
        self.events.append(
            {
                "step": self.action,
                "start_s": before,
                "end_s": self.sim.data.time,
                "context": state["context"],
                "options": state["options"],
                "logits": state["scores"],
                "selector": state["selector"],
                "tool": tool,
                "owner": proposal["owner"],
                "permit": approved,
                "hints": state["hints"],
                "observation": obs,
                "decision_ms": state["decision_ms"],
                "deliberation_ms": decision_time,
            }
        )
        print(
            f"{self.mode} {self.action} {tool} -> {obs['event']} {obs.get('detail', '')}",
            flush=True,
        )
        return {}

    def transition(self, tool, obs):
        task = self.task
        station = task.at
        event = obs["event"]
        if event == "view_ready":
            task.inspected.discard(station)
            task.observations.append("New viewpoint. Reacquire target.")
            task.rescanned = False
        else:
            task.update(tool, obs)
        if event == "lifted":
            self.source = station
        if tool != "change_view":
            self.detector.camera = "front_rgb"
            if tool != "inspect":
                self.anchor = None
        if self.world:
            self.world.record(
                self.action, OWNERS[tool], obs.get("target", station), obs
            )

    def prepare(self):
        task = self.task
        # Only the immediately preceding measurement may authorize manipulation.
        frame = None
        if self.events and self.events[-1]["tool"] == "inspect":
            frame = self.events[-1]["observation"]
        distances = {n: len(Navigator.plan(self.nav, n)) - 1 for n in STATIONS}
        legal = task.options(distances)
        review = (
            self.mode == "D"
            and frame
            and frame["view"] == "front_rgb"
            and review_need(frame)
            and len(self.scans) < MAX_FRAMES
        )
        if not legal:
            if not review or task.status not in ("not_found", "unreachable"):
                return None
            task.status = "active"
        if len(self.scans) >= MAX_FRAMES and "grasp" in legal:
            legal.pop("inspect", None)
        return {
            "legal": legal,
            "options": legal,
            "hints": [],
            "frame": frame,
            "station": task.at,
            "frames": len(self.scans),
            "anchor": self.anchor,
            "remembered": self.hint,
            "recent": self.world.recent(task.at) if self.world else [],
        }

    def loop(self, task, policy, events):
        from rclpy.node import Node

        self.task, self.policy, self.events = task, policy, events
        node = Node(
            "team_services",
            context=self.base.node.context,
            namespace=self.base.node.get_namespace(),
            use_global_arguments=False,
        )
        self.base.executor.add_node(node)
        try:
            self.nav = ActionNavigator(self.base, self.set_phase, node)
            self.gate = Arbiter(self.base, node)
            workflow = graph(self.mode, self.supervisor, self.safety)
            for self.action in range(1, MAX_ACTIONS + 1):
                state = self.prepare()
                if not state:
                    break
                try:
                    self.started = time.perf_counter()
                    workflow.invoke(state, config={"recursion_limit": 10})
                except (ValueError, TimeoutError, ManipulationError) as exc:
                    task.status = "invalid_decision"
                    self.report["error"] = str(exc)
                    break
                if task.status != "active":
                    break
            else:
                task.status = "action_limit"
            if self.world:
                self.world.finish(task.status, self.source)
            self.report.update(
                mode=self.mode,
                hint=self.hint,
                world_episode=self.world.id if self.world else None,
                choices=self.calls,
                paths=self.nav.calls,
                permissions=sum(e["permit"] for e in events),
            )
        finally:
            if isinstance(self.nav, ActionNavigator):
                self.nav.close()
            self.base.executor.remove_node(node)
            node.destroy_node()
