"""Optional two-node ROS 2 test of the Octave controller and a MuJoCo plant."""

import argparse
import csv
import os
import select
import subprocess
import time
from pathlib import Path

import mujoco
import numpy as np
import rclpy
from rclpy.executors import SingleThreadedExecutor
from std_msgs.msg import Float64MultiArray

from matlab.crosscheck import model


def response(proc, timeout):
    if not select.select([proc.stdout], [], [], timeout)[0]:
        raise TimeoutError("No output from Octave")
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("Octave exited before completing the trace")
    return line.strip()


def run(folder, octave):
    trace = np.loadtxt(folder / "MPC_3.csv", delimiter=",", skiprows=1)
    m = model(0.4)
    d = mujoco.MjData(m)
    d.qpos[:] = trace[0, 1:7]
    d.qvel[:] = trace[0, 7:13]
    results = []
    step = m.opt.timestep
    rclpy.init(domain_id=73)
    client = rclpy.create_node("hm_octave")
    plant = rclpy.create_node("hm_mujoco")
    executor = SingleThreadedExecutor()
    executor.add_node(client)
    executor.add_node(plant)
    kind = Float64MultiArray
    command = "/homemate/bench/shaft_torque"
    state = "/homemate/bench/qv"
    tx = client.create_publisher(kind, command, 1)
    feedback = plant.create_publisher(kind, state, 1)
    packets = []

    def advance(msg):
        data = np.asarray(msg.data)
        k = len(results) + 1
        assert len(data) == 7 and data[0] == k and np.isfinite(data).all()
        d.qfrc_applied[:] = data[1:]
        if 4.45 <= trace[k - 1, 0] < 4.70:
            d.qfrc_applied[1] -= 5.5
        mujoco.mj_forward(m, d)
        d.qpos[:] += step * d.qvel + 0.5 * step**2 * d.qacc
        d.qvel[:] += step * d.qacc
        feedback.publish(kind(data=np.r_[k, d.qpos, d.qvel].tolist()))

    plant.create_subscription(kind, command, advance, 1)
    client.create_subscription(kind, state, packets.append, 1)
    env = dict(os.environ)
    # Keep ROS Python's libraries out of the isolated Octave process.
    for key in ["LD_LIBRARY_PATH", "PYTHONPATH"]:
        env.pop(key, None)
    try:
        with subprocess.Popen(
            [octave, "-qf", "--eval", "addpath('matlab');hm_pipe()"],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=env,
        ) as proc:
            try:
                if response(proc, 120) != f"ready {len(trace) - 1}":
                    raise RuntimeError("Octave and reference length disagree")
                if (tx.get_subscription_count(), feedback.get_subscription_count()) != (1, 1):
                    raise RuntimeError("Expect exactly two matched local ROS 2 endpoints")
                qv = trace[0, 1:13]
                for k in range(1, len(trace)):
                    print(k, *qv, file=proc.stdin, flush=True)
                    values = np.fromstring(response(proc, 5), sep=" ")
                    if values.shape != (7,) or values[0] != k:
                        raise ValueError("Controller sequence mismatch")
                    start = time.perf_counter()
                    tx.publish(kind(data=values.tolist()))
                    while not packets:
                        executor.spin_once(timeout_sec=0.5)
                        if time.perf_counter() - start > 3:
                            raise TimeoutError(f"No state for {k}")
                    ack = packets.pop(0).data
                    assert len(ack) == 13 and ack[0] == k
                    qv = np.array(ack[1:])
                    results.append(
                        [
                            k,
                            trace[k, 0],
                            (time.perf_counter() - start) * 1000,
                            abs(qv[:6] - trace[k, 1:7]).max(),
                            abs(qv[6:] - trace[k, 7:13]).max(),
                        ]
                    )
                if proc.wait(timeout=10) != 0:
                    raise RuntimeError("Octave failed")
            finally:
                if proc.poll() is None:
                    proc.terminate()
    finally:
        executor.shutdown()
        client.destroy_node()
        plant.destroy_node()
        rclpy.try_shutdown()
    assert np.max(np.array(results)[:, 3:]) < 1e-5
    with (folder / "jazzy.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["sequence", "sim_s", "roundtrip_ms", "max_q_rad", "max_v_rad_s"])
        w.writerows(results)
    print(len(results), "steps, peak errors", np.max(np.array(results)[:, 3:], axis=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--octave", default="octave-cli")
    args = parser.parse_args()
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "OFF"
    run(args.folder, args.octave)
