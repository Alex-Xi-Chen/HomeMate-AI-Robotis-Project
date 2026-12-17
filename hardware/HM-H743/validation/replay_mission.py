"""Send a recorded MuJoCo mission through the real ROS 2 bridge to a Linux PTY.

The only port is allocated inside this process. No path or external ROS remap
is accepted. This is an open-loop transport regression, not a second simulation.
"""

import argparse
import json
import os
import pty
import time
import zipfile
from pathlib import Path

from plant import DT, Plant, compile_core


def read_commands(archive):
    with zipfile.ZipFile(archive) as z:
        result = json.loads(z.read("recovery/result.json"))
        trace = [json.loads(line) for line in z.open("recovery/trace.jsonl")]
    if not result["delivered"] or len(trace) != result["ros2"]["cmd_vel"] + 1:
        raise ValueError("Expected complete recovery recording")
    # Earlier fixed-width recordings used 84 mm on every close.
    targets = iter(pick.get("gap_mm", 84.0) for pick in result["grasps"])
    goal = 126.0
    for i, row in enumerate(trace[1:], 1):
        if abs(row["time_s"] - trace[0]["time_s"] - 0.05 * i) > 1e-5:
            raise ValueError("Unexpected sampling period")
        if row["phase"] == "close" and trace[i - 1]["phase"] != "close":
            goal = next(targets, None)
            if goal is None or not 84.0 <= goal <= 100.0:
                raise ValueError("Unexpected gripper setpoint")
        elif row["phase"] == "release":
            goal = 126.0
        cmd = row["cmd_vel"]
        yield cmd["linear"], cmd["angular"], goal


def replay(commands):
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "OFF"
    os.environ.pop("ROS_STATIC_PEERS", None)
    os.environ.pop("ROS_LOCALHOST_ONLY", None)
    import rclpy
    from bridge import HMBridge
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from protocol import ARMED, IDLE, READY
    from rclpy.executors import SingleThreadedExecutor
    from std_msgs.msg import Float32, UInt32MultiArray
    from std_srvs.srv import Trigger

    master, slave = pty.openpty()
    os.set_blocking(master, False)
    plant = Plant(compile_core())
    ns = f"/hm_replay_{os.getpid()}"
    rclpy.init(
        args=["--ros-args", "-p", "port:=" + os.ttyname(slave), "-r", "__ns:=" + ns]
    )
    executor = SingleThreadedExecutor()
    bridge = HMBridge()
    probe = rclpy.create_node("autonomy_probe")
    executor.add_node(bridge)
    executor.add_node(probe)
    velocity = probe.create_publisher(Twist, "cmd_vel", 1)
    jaw = probe.create_publisher(Float32, "gripper/gap_mm", 1)
    status, odom, gaps = [], [], []
    probe.create_subscription(
        UInt32MultiArray, "h743/status", lambda m: status.append(list(m.data)), 10
    )
    probe.create_subscription(
        Float32, "gripper/measured_mm", lambda m: gaps.append(m.data), 10
    )
    probe.create_subscription(
        Odometry, "odom", lambda m: odom.append(m.twist.twist.linear.x), 10
    )
    services = {
        k: probe.create_client(Trigger, "h743/" + k) for k in ("arm", "home", "stop")
    }
    accepted = 0
    deadline = time.monotonic()

    def pump():
        nonlocal deadline, accepted
        try:
            accepted += plant.feed(os.read(master, 4096))
        except BlockingIOError:
            pass
        if time.monotonic() >= deadline:
            deadline += DT
            plant.step()
            if plant.report[2] % 4 == 0 and os.write(master, plant.frame) != 54:
                raise OSError("Partial feedback write")
        executor.spin_once(timeout_sec=0.001)

    def wait(done):
        limit = time.monotonic() + 4
        while not done():
            pump()
            if time.monotonic() > limit:
                raise TimeoutError("Timeout on private graph")

    def transition(name, mode):
        future = services[name].call_async(Trigger.Request())
        wait(future.done)
        if not future.result().success:
            raise RuntimeError(future.result().message)
        wait(lambda: status[-1][0] == mode and plant.report[0] == mode)

    try:
        wait(
            lambda: (
                status
                and odom
                and velocity.get_subscription_count()
                and jaw.get_subscription_count()
                and all(s.service_is_ready() for s in services.values())
            )
        )
        if (
            bridge.get_namespace() != ns
            or probe.get_namespace() != ns
            or status[-1][0] != IDLE
        ):
            raise RuntimeError("Unexpected starting state")
        transition("arm", ARMED)
        transition("home", READY)
        wait(lambda: gaps and gaps[-1] > 125.9)
        start = time.monotonic()
        target = 126.0
        changes = []
        lag = 0
        for i, (v, w, gap) in enumerate(commands):
            due = start + 0.05 * i
            while time.monotonic() < due:
                pump()
            lag = max(lag, time.monotonic() - due)
            if status[-1][0] != READY or status[-1][3] or lag > 0.10:
                raise RuntimeError(
                    f"Lost control at sample {i}, status={status[-1]}, lag={lag}"
                )
            if gap != target:
                if changes:
                    changes[-1]["reached_mm"] = gaps[-1]
                target = gap
                changes.append({"start_sample": i, "target_mm": gap})
            msg = Twist()
            msg.linear.x, msg.angular.z = float(v), float(w)
            velocity.publish(msg)
            # The serial bridge expires each channel after 150 ms. Renew both.
            jaw.publish(Float32(data=gap))
        wait(lambda: time.monotonic() >= start + 0.05 * len(commands))
        changes[-1]["reached_mm"] = gaps[-1]
        transition("stop", IDLE)
        if (
            len(changes) != 4
            or any(abs(c["target_mm"] - c["reached_mm"]) > 0.20 for c in changes)
            or any(plant.u)
            or any(x[3] or x[5] for x in status)
            or max(odom) < 0.25
        ):
            raise RuntimeError(
                f"Mission replay failed, status={status[-1]}, jaw={changes}"
            )
        return {
            "transport": "ROS 2 Jazzy / HMBridge / Linux PTY / C control.c + wire.c",
            "source": "recovery/trace.jsonl",
            "samples_20hz": len(commands),
            "elapsed_s": round(time.monotonic() - start, 3),
            "max_publisher_lag_ms": round(1000 * lag, 3),
            "accepted_frames": accepted,
            "status_received": len(status),
            "odom_received": len(odom),
            "peak_speed_m_s": max(odom),
            "jaw_transitions": changes,
            "crc_errors": status[-1][5],
            "faults": status[-1][3],
            "idle_zero_output": True,
        }
    finally:
        executor.shutdown()
        probe.destroy_node()
        bridge.destroy_node()
        rclpy.try_shutdown()
        os.close(master)
        os.close(slave)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    result = replay(list(read_commands(parser.parse_args().archive)))
    print(json.dumps(result, indent=2))
