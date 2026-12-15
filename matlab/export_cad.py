"""Rebuild the rigid bodies for the MATLAB study. Run from the repo as a module."""

import csv
from dataclasses import replace
from pathlib import Path

import cadquery as cq
import numpy as np

from homemate.cad.assembly import frames
from homemate.cad.revb.arm import AXES
from homemate.cad.revb.loads import CASE, JOUT, drive_rows, level
from homemate.cad.revb.model import PITCH_WINDOW, robot
from homemate.fea.cases import components, transform
from homemate.manipulation.model import JOINTS
from homemate.shoulder.design import design


def save(folder, name, header, rows):
    with (folder / (name + ".csv")).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header.split())
        w.writerows(rows)


def composite(index, frame, parts):
    """COM and central inertia in the rotating joint frame. Units kg, m."""
    rot, origin = transform(frame)
    terms = []
    for item in parts:
        solid = item.placed
        center = rot.T @ (np.array(solid.Center().toTuple()) - origin) / 1000
        inertia = np.array(cq.Shape.matrixOfInertia(solid)) * item.mass / solid.Volume() / 1e6
        terms.append((item.mass, center, rot.T @ inertia @ rot))
    mass = sum(m for m, _, _ in terms)
    com = sum(m * p for m, p, _ in terms) / mass
    tensor = np.zeros((3, 3))
    for m, p, mat in terms:
        d = p - com
        tensor += mat + m * ((d @ d) * np.eye(3) - np.outer(d, d))
    assert np.linalg.eigvalsh(tensor).min() > 0
    return [index, len(terms), mass, *com, *tensor.flatten()]


def export(folder):
    folder.mkdir(parents=True, exist_ok=True)
    ref = design(components(["L01"])["L01"], "S4R").part

    def assemble(q):
        return [replace(p, solid=ref.solid) if p.code == "L01" else p for p in robot(q, 84, True)]

    q = CASE["LIFT"]
    parts = assemble(q)
    pose = frames(q)
    rows, drives = [], []
    for i, (joint, motor) in enumerate(zip(JOINTS, AXES.values(), strict=True), 1):
        name, _, offset, axis, lo, hi = joint
        if i == 5:
            lo, hi = PITCH_WINDOW
        rows.append(
            composite(i, pose[name], [p for p in parts if level(p) == i + 1 and p.group != "REF"])
        )
        drives.append(
            [
                i,
                *offset,
                *axis,
                lo,
                hi,
                JOUT[motor],
                motor.stall,
                motor.peak,
                motor.current,
                motor.peak_current,
            ]
        )
    rows.append(composite(7, pose["wrist"], [p for p in parts if p.group == "REF"]))
    save(folder, "bodies", "id count kg cx cy cz Ixx Ixy Ixz Iyx Iyy Iyz Izx Izy Izz", rows)
    save(
        folder, "drives", "id dx dy dz ax ay az lo hi Jrot stall peak current peak_current", drives
    )
    cases = []
    for i, (label, angles) in enumerate(CASE.items()):
        # Closed jaws and a 400 g calibration load even at the first posture.
        axes, _ = drive_rows(assemble(angles), angles, label)
        r, pos = transform(frames(angles)["tcp"])
        cases.append(
            [
                i,
                *angles,
                *(pos / 1000),
                *r.flatten(),
                *(a["Tg"] for a in axes),
                *(a["Tneed"] for a in axes),
            ]
        )
    save(
        folder,
        "poses",
        "id q1 q2 q3 q4 q5 q6 x y z r11 r12 r13 r21 r22 r23 r31 r32 r33 "
        "g1 g2 g3 g4 g5 g6 need1 need2 need3 need4 need5 need6",
        cases,
    )
    print("CAD check in REACH, J2", cases[2][-5], "Nm")


if __name__ == "__main__":
    export(Path(__file__).parent / "parameters")
