"""Primitive skills the LLM can call.

Each method returns a JSON-serialisable dict that goes back to the LLM as a
``tool_result``. Skills are intentionally small — the LLM composes them into
behaviors.

Navigation is planned via A* and executed through :class:`homemate.robot.RobotController`.
Pygame queues a path for animation. Passing a Drive instead waits for actual
base feedback before reporting arrival to the agent.
"""

from __future__ import annotations

from typing import Any, Callable

from ..control import Drive
from ..manipulation import CupHandler
from ..perception.emotion import EmotionDetector
from ..robot.controller import RobotController
from ..world.apartment import Apartment
from ..world.entities import Owner, Robot
from ..world.iot import IoTNetwork


class Skills:
    def __init__(
        self,
        apt: Apartment,
        robot: Robot,
        owner: Owner,
        iot: IoTNetwork,
        emotion: EmotionDetector,
        tts: Callable[[str], None] | None = None,
        *,
        drive: Drive | None = None,
        arm: CupHandler | None = None,
    ) -> None:
        self.apt = apt
        self.robot = robot
        self.owner = owner
        self.iot = iot
        self.emotion = emotion
        self._tts = tts
        self.arm = arm
        self.robot_ctrl = RobotController(apt, robot, owner, iot, drive=drive)
        self.pending_path: list[tuple[int, int]] = []
        self.dialogue: list[tuple[str, str]] = []
        self.owner_found = False
        self.inventory: list[str] = []  # items the robot is currently carrying

    # ---------------------------------------------------------------- navigation

    def navigate_to_room(self, room: str) -> dict[str, Any]:
        out = self.robot_ctrl.navigate_to_room_center(room, self.pending_path)
        if out.get("ok") and out.get("owner_visible_here"):
            self.owner_found = True
        return out

    def navigate_to_device(self, device_id: str) -> dict[str, Any]:
        dev = self.iot.get(device_id)
        if dev is None:
            return {"ok": False, "error": f"unknown device {device_id}"}
        return self.robot_ctrl.navigate_to_device(dev, self.pending_path)

    # ---------------------------------------------------------------- search

    def find_owner(self) -> dict[str, Any]:
        out = self.robot_ctrl.find_owner_plan(
            self.pending_path,
            owner_check=self._owner_in_current_room,
        )
        if out.get("ok"):
            self.owner_found = True
        else:
            self.owner_found = False
        return out

    def scan_room(self, room: str) -> dict[str, Any]:
        out = self.robot_ctrl.scan_room(
            room, self.pending_path, owner_check=self._owner_in_current_room,
        )
        if out.get("owner_found"):
            self.owner_found = True
        return out

    def clean_room(self, room: str) -> dict[str, Any]:
        """Boustrophedon sweep of a room for cleaning/tidying purposes."""
        out = self.robot_ctrl.scan_room(
            room, self.pending_path, owner_check=self._owner_in_current_room,
        )
        if not out["ok"]:
            return out
        if out.get("owner_found"):
            self.owner_found = True
        return {
            "ok": out.get("ok", True),
            "room": room,
            "tiles_covered": out.get("tiles_scanned", 0),
            "message": f"Cleaning sweep of {room} complete.",
        }

    def explore_frontier(self, max_hops: int = 3) -> dict[str, Any]:
        out = self.robot_ctrl.explore_frontier(
            self.pending_path,
            owner_check=self._owner_in_current_room,
            max_hops=max_hops,
        )
        if out.get("owner_found"):
            self.owner_found = True
        return out

    def plan_device_route(self, device_ids: list[str]) -> dict[str, Any]:
        return self.robot_ctrl.plan_device_route(device_ids)

    def visit_devices(self, device_ids: list[str]) -> dict[str, Any]:
        return self.robot_ctrl.execute_device_route(device_ids, self.pending_path)

    # ---------------------------------------------------------------- sensors

    def look_around(self) -> dict[str, Any]:
        obs = self.robot_ctrl.observe_current_room()
        room = obs.get("room")
        return {
            "ok": True,
            "robot_room": room,
            "owner_in_this_room": obs.get("owner_visible", False),
            "devices_here": [d.snapshot() for d in self.iot.find(room=room)] if room else [],
            "owner_belief": self.robot_ctrl.belief.snapshot(),
        }

    def get_robot_state(self) -> dict[str, Any]:
        return {"ok": True, **self.robot_ctrl.telemetry()}

    def read_emotion(self) -> dict[str, Any]:
        if not self._owner_in_current_room():
            return {"ok": False, "error": "owner is not in the same room — cannot read emotion"}
        reading = self.emotion.poll()
        if reading is None:
            return {"ok": False, "error": "no emotion reading yet (webcam warming up?)"}
        return {"ok": True, "emotion": reading.label, "confidence": round(reading.confidence, 3),
                "distribution": {k: round(v, 3) for k, v in reading.raw.items()}}

    # ---------------------------------------------------------------- dialogue

    def speak(self, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return {"ok": False, "error": "empty speech"}
        self.dialogue.append(("robot", text))
        if self._tts is not None:
            self._tts(text)
        return {"ok": True, "spoken": text}

    # ---------------------------------------------------------------- IoT

    def _reach_device(self, device_id: str) -> dict[str, Any]:
        dev = self.iot.get(device_id)
        if dev is None:
            return {"ok": False, "error": f"unknown device {device_id}"}
        reach = self.robot_ctrl.check_device_reach(dev)
        if reach["ok"]:
            return reach
        nav = self.robot_ctrl.navigate_to_device(dev, self.pending_path)
        if not nav["ok"]:
            return nav
        return self.robot_ctrl.check_device_reach(dev)

    def set_device(self, device_id: str, action: str, **kwargs: Any) -> dict[str, Any]:
        reach = self._reach_device(device_id)
        if not reach["ok"]:
            return reach
        result = self.iot.act(device_id, action, **kwargs)
        if result.get("ok"):
            self.robot_ctrl.mode = "actuating"
        return result

    def pickup_item(self, device_id: str) -> dict[str, Any]:
        """Pick up a ready item (coffee, toast) from a device and add to inventory."""
        reach = self._reach_device(device_id)
        if not reach["ok"]:
            return reach
        if self.arm is not None:
            if device_id != "coffee.kitchen" or self.iot.get(device_id).state["cups"] < 1:
                return {"ok": False, "error": "The arm requires a ready kitchen cup"}
            self.arm.pickup()
        result = self.iot.act(device_id, "pick_up")
        if result.get("ok"):
            item = result.get("item", "item")
            self.inventory.append(item)
            return {"ok": True, "picked_up": item, "inventory": list(self.inventory)}
        return result

    def deliver_item(self) -> dict[str, Any]:
        """Walk to the owner and hand over everything in the robot's inventory."""
        if not self.inventory:
            return {"ok": False, "error": "robot is not carrying anything"}
        out = self.robot_ctrl.find_owner_plan(
            self.pending_path, owner_check=self._owner_in_current_room,
        )
        if not out.get("ok"):
            return {
                "ok": False,
                "error": "could not reach owner to deliver",
                "inventory": list(self.inventory),
                "find_owner": out,
            }
        self.owner_found = True
        if self.arm is not None:
            self.arm.place()
        delivered = list(self.inventory)
        self.inventory.clear()
        if self.arm is not None:
            return {"ok": True, "delivered": delivered,
                    "message": "Placed the cup on the delivery table near the owner."}
        return {"ok": True, "delivered": delivered,
                "message": f"Handed {', '.join(delivered)} to the owner."}

    def list_devices(self) -> dict[str, Any]:
        return {"ok": True, "devices": self.iot.snapshot()}

    def replan_if_needed(self, *, teleport: bool = False) -> dict[str, Any] | None:
        reason = self.robot_ctrl.check_replan_reason(self.pending_path)
        if reason is None:
            return None
        return self.robot_ctrl.try_replan(self.pending_path, reason=reason, teleport=teleport)

    # ---------------------------------------------------------------- helpers

    def robot_room(self) -> str | None:
        return self.robot_ctrl.robot_room()

    def owner_room(self) -> str | None:
        return self.robot_ctrl.owner_room()

    def _owner_in_current_room(self) -> bool:
        return self.robot_ctrl.owner_visible()

    # Legacy helper used by gif_demo script
    def _closest_walkable(self, x: int, y: int) -> tuple[int, int]:
        return self.robot_ctrl._closest_walkable(x, y)
