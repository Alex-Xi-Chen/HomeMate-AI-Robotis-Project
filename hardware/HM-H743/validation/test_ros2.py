"""Run the real rclpy bridge and ROS client against the native C core via a Linux PTY."""

import json
import os


def main():
    # Keep pytest collection independent of ROS and avoid changing discovery on import.
    import pty
    import time

    from plant import Plant, compile_core, DT

    # Restrict bench traffic to the machine, with a per-process ROS namespace.
    os.environ.setdefault("ROS_DOMAIN_ID", "88")
    os.environ.pop("ROS_LOCALHOST_ONLY", None)
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    import rclpy
    from rclpy.executors import SingleThreadedExecutor
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from std_msgs.msg import Float32, UInt32MultiArray
    from std_srvs.srv import Trigger
    from bridge import HMBridge
    from protocol import IDLE, ARMED, READY, FAULT

    if not __debug__:
        raise RuntimeError("Assertions required")
    master, slave = pty.openpty()
    os.set_blocking(master, False)
    plant = Plant(compile_core(), (0.12, 0.28))
    ns = f"/hm_test_{os.getpid()}"
    rclpy.init(
        args=["--ros-args", "-p", "port:=" + os.ttyname(slave), "-r", "__ns:=" + ns]
    )
    executor = SingleThreadedExecutor()
    bridge = HMBridge()
    probe = rclpy.create_node("client")
    assert probe.get_namespace() == ns == bridge.get_namespace()
    for n in [bridge, probe]:
        executor.add_node(n)
    vel = probe.create_publisher(Twist, "cmd_vel", 1)
    jaw = probe.create_publisher(Float32, "gripper/gap_mm", 1)
    status = []
    odom = []
    gap = []
    probe.create_subscription(
        UInt32MultiArray, "h743/status", lambda m: status.append(list(m.data)), 10
    )
    probe.create_subscription(Odometry, "odom", lambda m: odom.append(m), 10)
    probe.create_subscription(
        Float32, "gripper/measured_mm", lambda m: gap.append(m.data), 10
    )
    clients = {
        n: probe.create_client(Trigger, "h743/" + n)
        for n in ("arm", "home", "stop", "reset")
    }
    deadline = time.monotonic()
    accepted = 0
    sent = 0
    drop = False
    bad = False

    def pump(duration, done=None, stream=None):
        nonlocal deadline, accepted, sent, bad
        start = time.monotonic()
        next_out = start
        while time.monotonic() - start < duration:
            now = time.monotonic()
            if stream and now >= next_out:
                msg = Twist()
                msg.linear.x, msg.angular.z = stream[:2]
                vel.publish(msg)
                jaw.publish(Float32(data=stream[2]))
                next_out = now + 0.02
            try:
                data = os.read(master, 4096)
            except BlockingIOError:
                data = None
            if data and not drop:
                accepted += plant.feed(data)
            if now >= deadline:
                deadline = max(deadline + DT, now)
                plant.step()
                if plant.report[2] % 4 == 0:
                    packet = bytearray(plant.frame)
                    if bad:
                        packet[22] ^= 1
                        bad = False
                    assert os.write(master, packet) == 54
                    sent += 1
            executor.spin_once(timeout_sec=0.001)
            if done and done():
                return
        if done:
            raise AssertionError(("Timeout", status[-2:], plant.report, bridge.op))

    def service(name, mode):
        future = clients[name].call_async(Trigger.Request())
        pump(2.0, future.done)
        assert future.result().success, (name, future.result().message)
        pump(2.0, lambda: status[-1][0] == mode and plant.report[0] == mode)

    try:
        pump(
            4.0,
            lambda: (
                status
                and odom
                and all(c.service_is_ready() for c in clients.values())
                and vel.get_subscription_count() > 0
                and jaw.get_subscription_count() > 0
            ),
        )
        assert status[-1][0] == IDLE and not any(plant.u)
        service("arm", ARMED)
        service("home", READY)
        pump(0.3, lambda: gap and gap[-1] > 125.9)
        bad = True
        pump(1.1, stream=(0.18, 0.4, 123.0))
        peak_speed = max(m.twist.twist.linear.x for m in odom)
        peak_turn = max(m.twist.twist.angular.z for m in odom)
        assert 0.15 < peak_speed < 0.3 and 0.30 < peak_turn < 0.9
        assert odom[-1].pose.pose.position.x > 0.10 and abs(gap[-1] - 123.0) < 0.2
        assert status[-1][5] == 1
        measured = gap[-1]
        distance = odom[-1].pose.pose.position.x
        pump(0.32)
        assert not any(plant.u) and status[-1][0] == READY
        service("stop", IDLE)
        service("arm", ARMED)
        pump(0.30, stream=(0.1, 0.0, 123.0))
        assert any(plant.u)
        drop = True
        pump(0.26, stream=(0.1, 0.0, 123.0))
        assert not any(plant.u) and status[-1][0] == FAULT and status[-1][3] & 1
        drop = False
        pump(0.12)
        assert status[-1][0] == FAULT and not any(plant.u)
        service("reset", IDLE)
        pump(0.12)
        assert not any(plant.u) and status[-1][0] == IDLE
        print(
            json.dumps(
                dict(
                    transport="Linux PTY, rclpy, C99 controller",
                    status_received=len(status),
                    odometry_received=len(odom),
                    reports_sent=sent,
                    accepted=accepted,
                    crc_errors=status[-1][5],
                    goal_mm=123.0,
                    gap_mm=round(measured, 4),
                    distance_x_m=round(distance, 4),
                    peak_speed_m_s=round(peak_speed, 4),
                    peak_yaw_rad_s=round(peak_turn, 4),
                    services=list(clients),
                    topic_expiry=True,
                    link_timeout_latched=True,
                    reset_stays_disabled=True,
                ),
                indent=2,
            )
        )
    finally:
        executor.shutdown()
        probe.destroy_node()
        bridge.destroy_node()
        rclpy.try_shutdown()
        os.close(master)
        os.close(slave)


if __name__ == "__main__":
    main()
