"""Independent six-axis rigid-body verification with MuJoCo, using SI units."""

import argparse
import csv
from pathlib import Path
from xml.etree import ElementTree as ET

import mujoco
import numpy as np

BASE = Path(__file__).parent / "parameters"


def vector(values):
    return " ".join(str(float(x)) for x in values)


def model(kg):
    drives = np.loadtxt(BASE / "drives.csv", delimiter=",", skiprows=1)
    bodies = np.loadtxt(BASE / "bodies.csv", delimiter=",", skiprows=1)
    root = ET.Element("mujoco", model="HomeMate S4R calibration")
    ET.SubElement(root, "compiler", angle="radian", inertiafromgeom="false")
    ET.SubElement(root, "option", gravity="0 0 -9.80665", timestep=".005")
    parent = ET.SubElement(root, "worldbody")
    for j, row in enumerate(bodies):
        if j == 6 and kg == 0:
            break
        pos = drives[j, 1:4].copy() if j < 6 else np.zeros(3)
        if j == 0:
            pos[2] += 0.070
        parent = ET.SubElement(parent, "body", name=f"link{j + 1}", pos=vector(pos))
        factor = 1 if j < 6 else kg / row[2]
        inertia = row[6:].reshape(3, 3) * factor
        ET.SubElement(
            parent,
            "inertial",
            mass=str(row[2] * factor),
            pos=vector(row[3:6]),
            fullinertia=vector(inertia[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]]),
        )
        if j < 6:
            ET.SubElement(
                parent,
                "joint",
                axis=vector(drives[j, 4:7]),
                type="hinge",
                armature=str(drives[j, 9]),
                damping=str([0.08, 0.16, 0.12, 0.03, 0.03, 0.02][j]),
            )
        if j == 5:
            ET.SubElement(parent, "site", pos="0 0 -.152", name="tcp")
    return mujoco.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))


def check(folder, out):
    rows = []
    for j, kg in enumerate([0, 0.16, 0.4], 1):
        m = model(kg)
        d = mujoco.MjData(m)
        ref = np.loadtxt(folder / f"inverse_{j}.csv", delimiter=",", skiprows=1)
        expected = np.zeros((len(ref), 3))
        err = np.zeros((len(ref), 6))
        for k, row in enumerate(ref):
            d.qpos[:], d.qvel[:], d.qacc[:] = row[1:7], row[7:13], row[13:19]
            mujoco.mj_inverse(m, d)
            expected[k] = d.site_xpos[0]
            err[k] = row[19:25] - d.qfrc_inverse
        print("inverse", kg, abs(err).max(), flush=True)
        assert abs(err).max() < 1e-5
        for control in ("PID", "LQR", "MPC"):
            trace = np.loadtxt(folder / f"{control}_{j}.csv", delimiter=",", skiprows=1)
            np.testing.assert_array_equal(trace[:, 0], ref[:, 0])
            dt = m.opt.timestep
            errors = []
            for k, row in enumerate(trace):
                d.qpos[:], d.qvel[:] = row[1:7], row[7:13]
                d.qfrc_applied[:] = row[13:19]
                if 4.45 <= row[0] < 4.70:
                    d.qfrc_applied[1] -= 5.5
                mujoco.mj_forward(m, d)
                pos = np.linalg.norm(d.site_xpos[0] - row[44:47])
                e = abs(1000 * np.linalg.norm(d.site_xpos[0] - expected[k]) - row[47])
                if k == len(trace) - 1:
                    errors.append([pos, e, 0.0, 0.0])
                    continue
                v = np.max(abs(d.qvel + dt * d.qacc - trace[k + 1, 7:13]))
                q = np.max(abs(d.qpos + dt * d.qvel + 0.5 * dt * dt * d.qacc - trace[k + 1, 1:7]))
                errors.append([pos, e, q, v])
            maxima = np.max(errors, axis=0)
            print(control, kg, maxima, flush=True)
            assert np.all(maxima < [1e-8, 1e-5, 1e-7, 1e-6])
            rows.append([mujoco.__version__, control, kg, len(ref), abs(err).max(), *maxima])
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "mujoco",
                "method",
                "kg",
                "samples",
                "tau_error_Nm",
                "xyz_error_m",
                "tcp_error_mm",
                "step_q_rad",
                "step_v_rad_s",
            ]
        )
        w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, default=Path("runs/mujoco-check.csv"))
    args = p.parse_args()
    check(args.folder, args.out)
