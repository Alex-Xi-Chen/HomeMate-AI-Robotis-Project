"""Replay the published interface equilibrium with only NumPy and SciPy."""

import argparse
import json
from pathlib import Path

import numpy as np

from .contact import Joint


def replay(folder, pose, mu, torque_factor):
    with np.load(folder / "interfaces.npz", allow_pickle=False) as data:
        for name in ("B", "S4R"):
            prefix = name + "_"
            params = {k[len(prefix) :]: data[k] for k in data.files if k.startswith(prefix)}
            joint = Joint(params, mu=mu, torque_factor=torque_factor)
            pre = joint.install()
            state = joint.ramp(pre, params["HOME"])[-1]
            if pose != "HOME":
                state = joint.ramp(state, params[pose])[-1]
            displacement = np.linalg.norm(state.motion[6:9] - pre.motion[6:9])
            tension = -state.forces[joint.n :]
            pressure = state.forces[2 : joint.n : 3] / params["area"]
            if (mu, torque_factor) == (0.14, 0.20):
                reference = json.loads((folder / "study.json").read_text(encoding="utf-8"))
                case = reference[name + "-extra"]["cases"][pose]
                np.testing.assert_allclose(displacement, case["axis_mm"], atol=1e-7)
                np.testing.assert_allclose(tension, case["tensions_N"], atol=1e-4)
            print(f"{name:4} {pose:5}    肩轴位移 {displacement:.5f} mm")
            for i in (0, 1):
                forces = tension[params["bolt_side"] == i]
                peak = pressure[params["side"] == i].max()
                print(
                    f"  J{i + 1}    轴力 {forces.min():.1f}–{forces.max():.1f} N    峰值压力 {peak:.2f} MPa"
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=Path("docs/shoulder"))
    p.add_argument("--pose", choices=("HOME", "LIFT", "REACH", "TILT"), default="REACH")
    p.add_argument("--mu", type=float, default=0.14, help="Interface friction coefficient")
    p.add_argument(
        "--torque-factor", type=float, default=0.20, help="Nut factor K, not applied torque"
    )
    args = p.parse_args()
    replay(args.folder, args.pose, args.mu, args.torque_factor)
