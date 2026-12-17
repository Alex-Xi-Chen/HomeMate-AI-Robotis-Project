"""Software-in-the-loop H743. Uses the production wire parser and C controller.

No serial device or hardware namespace is opened. The simulated drives are
velocity sources with first-order motor dynamics and measured axle feedback.
"""

from __future__ import annotations

from importlib import import_module

from ..manipulation import ManipulationError

# Keep executable board artifacts and the host compiler harness together.
wire = import_module("hardware.HM-H743.ros2.protocol")
plant = import_module("hardware.HM-H743.validation.plant")


class Interlock(ManipulationError):
    """A latched controller fault, never eligible for an automatic retry."""


class H743:
    def __init__(self):
        self.drive = plant.Plant(plant.compile_core())
        self.sent = 0
        self.gap_um = 126000
        self.stopped = False
        self.faults = 0
        self.send(wire.ARM)
        self.drive.step()
        self.send(wire.HOME)
        for _ in range(8):
            self.drive.step()
            if self.drive.report[0] == wire.READY:
                break
        self.check()

    def send(self, op, v=0, w=0):
        self.sent += 1
        packet = wire.command(
            op,
            self.sent,
            self.drive.report[2],
            v,
            w,
            self.gap_um if op == wire.RUN else 0,
        )
        if not self.drive.feed(packet):
            raise Interlock("h743_command_rejected")

    def check(self):
        mode, _, _, fault, flags = self.drive.report[:5]
        self.faults |= fault
        if mode != wire.READY or fault or flags & 3 != 1 or self.drive.rx.errors:
            raise Interlock("h743_interlock")

    @property
    def measured(self):
        return 126.0 - sum(self.drive.report[-2:]) / 1000

    def tick(self, wheel_mm):
        self.drive.step(wheel_mm=wheel_mm)
        self.check()
        if self.drive.report[1] != self.sent:
            raise Interlock("h743_unacknowledged")
        return self.drive.vel[:2], self.drive.q[2:]

    def stop(self):
        if not self.stopped:
            self.send(wire.STOP)
            self.drive.step()
            self.stopped = True
            if any(self.drive.u) or self.drive.report[0] not in (wire.IDLE, wire.FAULT):
                raise Interlock("h743_stop_failed")

    def summary(self):
        return {
            "mode": "SIL",
            "packets": self.sent,
            "ticks": self.drive.report[2],
            "crc_errors": self.drive.rx.errors,
            "faults": self.faults,
            "final_state": self.drive.report[0],
            "stop_confirmed": self.stopped,
        }


class JawTopics:
    """Private versions of the existing H743 gap and feedback topics."""

    def __init__(self, physics, base):
        from std_msgs.msg import Float32, UInt32MultiArray

        self.base = base
        self.controller = physics.sim.mcu
        self.width = None
        self.status = None
        self.request = base.node.create_publisher(Float32, "gripper/gap_mm", 1)
        self.gauge = physics.node.create_publisher(Float32, "gripper/measured_mm", 1)
        self.health = physics.node.create_publisher(UInt32MultiArray, "h743/status", 1)
        physics.node.create_subscription(Float32, "gripper/gap_mm", self.command, 1)
        base.node.create_subscription(Float32, "gripper/measured_mm", self.measure, 1)
        base.node.create_subscription(UInt32MultiArray, "h743/status", self.receive, 1)
        base.counts.update(
            {"gripper/gap_mm": 0, "gripper/measured_mm": 0, "h743/status": 0}
        )
        base.wait(
            lambda: all(
                p.get_subscription_count()
                for p in (self.request, self.gauge, self.health)
            ),
            5,
        )

    def command(self, msg):
        if not 84 <= msg.data <= 126:
            raise Interlock("bad_gap")
        self.controller.gap_um = round(msg.data * 1000)
        self.base.counts["gripper/gap_mm"] += 1

    def receive(self, msg):
        self.status = list(msg.data)
        self.base.counts["h743/status"] += 1

    def measure(self, msg):
        self.width = msg.data
        self.base.counts["gripper/measured_mm"] += 1

    def set_gap(self, gap_mm):
        from std_msgs.msg import Float32

        before = self.base.counts["gripper/gap_mm"]
        self.request.publish(Float32(data=float(gap_mm)))
        self.base.wait(lambda: self.base.counts["gripper/gap_mm"] > before)

    def feedback(self):
        from std_msgs.msg import Float32, UInt32MultiArray

        ctrl = self.controller
        if self.status is not None and self.status[2] == ctrl.drive.report[2]:
            return self.width
        self.status = self.width = None
        self.gauge.publish(Float32(data=ctrl.measured))
        self.health.publish(
            UInt32MultiArray(data=[*ctrl.drive.report[:5], ctrl.drive.rx.errors])
        )
        self.base.wait(lambda: self.status is not None and self.width is not None)
        mode, ack, tick, faults, flags, errors = self.status
        if (
            mode != wire.READY
            or ack != ctrl.sent
            or tick != ctrl.drive.report[2]
            or faults
            or flags & 3 != 1
            or errors
            or not 83 <= self.width <= 127
        ):
            raise Interlock("bad_driver_feedback")
        return self.width
