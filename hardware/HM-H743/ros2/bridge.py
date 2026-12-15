"""HomeMate H743 safe-default UART bridge. No auto-arming on start/reconnect."""

import math
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from serial import Serial, SerialException
from std_msgs.msg import Float32, UInt32MultiArray
from std_srvs.srv import Trigger

from protocol import (
    ARM,
    ARMED,
    FAULT,
    HOME,
    IDLE,
    READY,
    RESET,
    RUN,
    STOP,
    Receiver,
    command,
)


def signed_delta(new, prev):
    return ((new - prev + 2**31) % 2**32) - 2**31


class HMBridge(Node):
    def __init__(self):
        super().__init__("homemate_h743")
        port = self.declare_parameter("port", "").value
        if not port:
            raise ValueError("Pass --ros-args -p port:=/dev/serial/by-id/...")
        self.uart = Serial(port, 115200, timeout=0, write_timeout=0.02, exclusive=True)
        self.rx = Receiver()
        self.mode, self.ack, self.tick, self.faults, self.flags = IDLE, 0, 0, 0, 0
        self.seq = 0
        self.op = STOP
        self.t_rx, self.t_vel, self.t_jaw = -1.0, -1.0, -1.0
        self.v, self.w, self.gap = 0, 0, 0
        self.prev = None
        self.x = self.y = self.th = 0.0
        self.pending_since = 0.0
        self.stopped = False
        qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.VOLATILE,
        )
        self.create_subscription(Twist, "cmd_vel", self.velocity, qos)
        self.create_subscription(Float32, "gripper/gap_mm", self.gripper, qos)
        self.status = self.create_publisher(UInt32MultiArray, "h743/status", 10)
        self.odom = self.create_publisher(Odometry, "odom", 10)
        self.width = self.create_publisher(Float32, "gripper/measured_mm", 10)
        for name, op in [
            ("arm", ARM),
            ("reset", RESET),
            ("home", HOME),
            ("stop", STOP),
        ]:
            self.create_service(Trigger, "h743/" + name, self.service(op))
        self.create_timer(0.020, self.cycle)

    def halt(self):
        self.op = STOP
        self.t_vel = self.t_jaw = -1.0
        self.v = self.w = self.gap = 0

    def service(self, op):
        def handle(request, response):
            now = time.monotonic()
            if op == STOP:
                self.halt()
            elif now - self.t_rx > 0.1 or self.stopped:
                response.message = "No current feedback"
                return response
            elif not (
                (op == RESET and self.mode in (FAULT, IDLE))
                or (op == ARM and self.mode == IDLE and self.op == STOP)
                or (
                    op == HOME
                    and self.mode == ARMED
                    and self.op == RUN
                    and self.v == self.w == 0
                )
            ):
                response.message = "State does not permit this transition"
                return response
            elif self.flags & 3 != 1:
                response.message = "Check hardware permission and drive status"
                return response
            else:
                self.halt()
                self.op = op
                self.pending_since = now
            response.success = True
            response.message = "Scheduled. Verify h743/status for acknowledgement."
            return response

        return handle

    def velocity(self, msg):
        if self.op != RUN or self.mode not in (ARMED, READY):
            return
        v, w = msg.linear.x, msg.angular.z
        if not (abs(v) <= 0.35 and abs(w) <= 1.4):
            self.halt()
            return
        self.v, self.w, self.t_vel = round(v * 1000), round(w * 1000), time.monotonic()

    def gripper(self, msg):
        if self.op != RUN or self.mode != READY:
            return
        if not 84 <= msg.data <= 126:
            self.halt()
            return
        self.gap, self.t_jaw = round(msg.data * 1000), time.monotonic()

    def receive(self, r, now):
        mode, ack, tick, faults, flags, l, right, gl, gr, vl, vr, xl, xr = r
        if self.t_rx < 0 or now - self.t_rx > 0.1 or signed_delta(tick, self.tick) < 0:
            self.halt()
            self.seq, self.prev = ack, None
        elif tick == self.tick:
            return
        self.mode, self.ack, self.tick, self.faults, self.flags = r[:5]
        self.t_rx = now
        if mode == FAULT and self.op != RESET:
            self.halt()
        elif self.op == RESET and mode == IDLE and faults == 0:
            self.halt()
        elif (self.op == ARM and mode == ARMED) or (self.op == HOME and mode == READY):
            self.op = RUN
        elif self.op == RUN and mode not in (ARMED, READY):
            self.halt()
        self.status.publish(
            UInt32MultiArray(data=[mode, ack, tick, faults, flags, self.rx.errors])
        )
        if mode == READY:
            self.width.publish(Float32(data=126.0 - (xl + xr) / 1000.0))
        if self.prev:
            scale = math.pi * 0.140 / 4480
            dl, dr = (
                signed_delta(v, old) * scale for v, old in zip((l, right), self.prev)
            )
            angle = (dr - dl) / 0.308
            self.x += 0.5 * (dl + dr) * math.cos(self.th + angle * 0.5)
            self.y += 0.5 * (dl + dr) * math.sin(self.th + angle * 0.5)
            self.th += angle
        self.prev = l, right
        msg = Odometry()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id, msg.child_frame_id = "odom", "base_link"
        msg.pose.pose.position.x, msg.pose.pose.position.y = self.x, self.y
        msg.pose.pose.orientation.z = math.sin(self.th * 0.5)
        msg.pose.pose.orientation.w = math.cos(self.th * 0.5)
        msg.twist.twist.linear.x = (vr + vl) * 0.5e-6
        msg.twist.twist.angular.z = (vr - vl) * 1e-6 / 0.308
        self.odom.publish(msg)

    def send(self):
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        packet = command(self.op, self.seq, self.tick, self.v, self.w, self.gap)
        if self.uart.write(packet) != len(packet):
            raise SerialException("Short write")

    def cycle(self):
        if self.stopped:
            return
        now = time.monotonic()
        try:
            for frame in self.rx.feed(self.uart.read(2048)):
                self.receive(frame, now)
            if now - self.t_rx > 0.1:
                self.halt()
            if self.op in (RESET, ARM, HOME) and now - self.pending_since > (
                19 if self.op == HOME else 1
            ):
                self.halt()
            if self.op == RUN:
                if now - self.t_vel > 0.15:
                    self.v = self.w = 0
                if now - self.t_jaw > 0.15:
                    self.gap = 0
            self.send()
        except (SerialException, OSError) as exc:
            self.halt()
            self.stopped = True
            self.get_logger().error(f"UART failed, restart required: {exc}")

    def destroy_node(self):
        try:
            self.halt()
            self.send()
        except (SerialException, OSError):
            pass
        self.uart.close()
        return super().destroy_node()


def main():
    rclpy.init()
    node = None
    try:
        node = HMBridge()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
