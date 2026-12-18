"""Run a goal with private ROS topics, physics, VLM and a bounded tool loop."""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from pathlib import Path

from PIL import Image

from ..control import Velocity
from ..manipulation import ManipulationError
from ..manipulation.model import NAMES
from .arm import Arm
from .navigation import Navigator
from .perception import locate
from .react import MAX_ACTIONS, Task
from .scene import SCENARIOS, STATIONS, Twin


def dump(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )


class Episode:
    def __init__(
        self, sim, base, physics, planner, verifier, directory, stream, *, detector=None
    ):
        self.sim, self.base, self.physics = sim, base, physics
        self.verify, self.directory, self.stream = verifier, directory, stream
        self.detector = detector
        if detector is not None:
            from ..rgbd.transport import RGBDTopics

            self.camera = RGBDTopics(base, physics)
        self.phase = "start"
        self.scans = []
        self.picks = []
        self.arm = Arm(physics, base, planner, self.sample, self.set_phase)
        self.nav = Navigator(base, self.set_phase)
        base.on_step = self.sample
        self.action = 0
        self.last_time = -1
        self.sample(base.observe(), Velocity())

    def set_phase(self, phase):
        self.phase = phase

    def sample(self, state, command):
        if state.time_s <= self.last_time:
            return
        self.arm.jaw.feedback()
        tel = self.arm.telemetry()
        ctrl = self.sim.mcu
        row = {
            "step": self.action,
            "phase": self.phase,
            **asdict(state),
            "cmd_vel": asdict(command),
            "arm": tel,
            "h743": {
                "state": ctrl.drive.report[0],
                "ack": ctrl.drive.report[1],
                "tick": ctrl.drive.report[2],
                "duty": list(ctrl.drive.u),
                "gap_mm": ctrl.measured,
                "flags": ctrl.drive.report[4],
                "faults": ctrl.drive.report[3],
            },
            "cart": self.sim.data.mocap_pos[0].tolist()
            if self.sim.model.nmocap
            else None,
        }
        self.stream.write(json.dumps(row, allow_nan=False) + "\n")
        self.last_time = state.time_s
        self.arm.monitor("deliver_item" if self.phase == "carry" else self.phase, tel)

    def inspect(self, station):
        self.set_phase("inspect")
        state = self.base.step(Velocity())
        name = f"view-{len(self.scans) + 1:02d}.png"
        centre = STATIONS[station][1]
        if self.detector is None:
            self.physics.publish_image()
            rgb = self.base.image()
            detection = self.verify(rgb)
            pose = locate(rgb, state, centre) if detection["ok"] else None
        else:
            import numpy as np

            rgb, depth, xyz, colors = self.camera.read(
                camera=getattr(self.detector, "camera", "front_rgb")
            )
            detection = self.detector.detect(rgb, xyz, colors, state, centre)
            pose = detection.pop("pose")
            scan = name.replace(".png", ".npz")
            np.savez_compressed(self.directory / scan, depth=depth, xyz=xyz, rgb=colors)
            detection.update(scan=scan, cloud_points=len(xyz))
        Image.fromarray(rgb).save(self.directory / name)
        observation = {
            "event": "seen" if pose else "rejected",
            "target": station,
            "image": name,
            "pose": pose,
            **detection,
        }
        self.scans.append(observation)
        return observation

    def execute(self, tool, task):
        if tool.startswith("visit_"):
            return self.nav.follow(tool.removeprefix("visit_"))
        if tool == "inspect":
            return self.inspect(task.at)
        if tool == "detour":
            self.nav.avoid()
            return self.nav.follow(task.pending)
        if tool == "wait":
            self.nav.wait()
            return self.nav.follow(task.pending)
        if tool == "grasp":
            bias = 0.072 if task.attempts < self.sim.case.misses else 0.0
            self.arm.jaw.feedback()
            result = self.arm.try_pick(
                task.target["xy"], task.at + "_top", bias=bias, pose=task.target
            )
            self.picks.append(
                {
                    **result,
                    "gap_mm": self.arm.gap_mm,
                    "yaw_rad": self.arm.pick_yaw,
                    "injected_offset_m": bias,
                }
            )
            return result
        if tool == "recover":
            self.arm.clear_miss()
            return {"event": "recovered"}
        if tool == "transport" and self.arm.holding:
            return self.nav.follow("drop")
        if tool == "place" and self.arm.holding:
            self.arm.place()
            return {"event": "placed", **self.arm.metrics["placement"]}
        raise ManipulationError("invalid_skill")

    def loop(self, task, policy, events):
        for self.action in range(1, MAX_ACTIONS + 1):
            costs = {name: len(self.nav.plan(name)) - 1 for name in STATIONS}
            actions = task.options(costs)
            if not actions:
                return
            try:
                tool, scores, context = task.choose(policy, actions)
            except ValueError:
                task.status = "invalid_model_action"
                return
            before = self.base.observe().time_s
            try:
                obs = self.execute(tool, task)
            except (ManipulationError, ValueError, TimeoutError) as exc:
                obs = {"event": "halt", "detail": str(exc)}
            task.update(tool, obs)
            event = {
                "step": self.action,
                "start_s": before,
                "end_s": self.sim.data.time,
                "context": context,
                "options": actions,
                "logits": scores,
                "selector": policy.name if len(actions) > 1 else "guard",
                "tool": tool,
                "observation": obs,
            }
            events.append(event)
            print(
                f"{self.action:02d} {tool} -> {obs['event']} {obs.get('detail', '')}",
                flush=True,
            )
            if task.status != "active":
                return
        task.status = "action_limit"


def run(
    name: str,
    directory: Path,
    planner,
    verify,
    policy,
    goal: str,
    *,
    case=None,
    detector=None,
    episode_factory=Episode,
):
    from ..embodied.ros2 import ros2_simulation

    task = Task(goal)
    case = case or SCENARIOS[name]
    directory.mkdir(parents=True, exist_ok=True)
    sim = Twin(case)
    events = []
    with (
        (directory / "trace.jsonl").open("w", encoding="utf-8") as stream,
        ros2_simulation(sim) as (base, physics),
    ):
        episode = episode_factory(
            sim, base, physics, planner, verify, directory, stream, detector=detector
        )
        episode.loop(task, policy, events)
    arm, nav = episode.arm, episode.nav
    # Ground truth used only AFTER shutdown for the evaluation, not for control.
    errors = []
    for frame in episode.scans:
        if frame["pose"] and frame["target"] == case.mug:
            x, y = STATIONS[case.mug][1]
            errors.append(math.dist(frame["pose"]["xy"], [x + case.offset, y]))
    result = {
        "scenario": name,
        "goal": goal,
        "policy": policy.name,
        "fixture": asdict(case),
        "status": task.status,
        "delivered": task.status == "delivered" and arm.metrics["placed"],
        "elapsed_s": sim.data.time,
        "events": events,
        "routes": nav.routes,
        "perception": episode.scans,
        "localization_errors_m": errors,
        "grasps": episode.picks,
        "replans": task.replans,
        "cart_contacts": sim.cart_contacts,
        "min_cart_to_base_center_m": sim.closest_cart,
        "mcu": sim.mcu.summary(),
        "ros2": base.counts,
        "arm": {**arm.metrics, "segments": len(arm.plans)},
    }
    dump(directory / "result.json", result)
    dump(directory / "plans.json", {"joints": NAMES, "segments": arm.plans})
    return result
