"""Reproducible load screens, SI units except lengths explicitly marked mm.

The extended pose is a calculation case, not an approved command sequence.
"""

from math import cos, pi, radians, sin, sqrt

import cadquery as cq
import numpy as np

from ...control.drive import MAX_ANGULAR, MAX_LINEAR
from ...control.mujoco_base import TRACK, WHEEL_RADIUS
from ...manipulation.model import HOME, JOINTS
from ..assembly import LIFT, frames
from .arm import AXES, B17, F08, F11, F14, LOC
from .common import METRIC
from .model import robot

G = 9.80665
SPEED = 0.6
ACCEL = 1.0
MARGIN = 1.10
PAYLOAD = 0.40
CASE = {
    "HOME": HOME,
    "LIFT": LIFT,
    "REACH": [0, 0, 0.05, 0, -0.05, 0],
    "TILT": [0, -1.2, 1.5, 0, -pi / 2 - 0.3, 0],
}
# Output-referred actuator inertia, kg m². Manufacturer's encoder/brake variants.
JOUT = {B17: 1.5, F14: 0.200, F11: 0.067, F08: 0.029}
DP = {B17: 0.0592, F14: 0.054, F11: 0.0425, F08: 0.035}
# Catalogue equation 5.8. A constant-speed reference, not a duty-cycle guarantee.
GEAR_RATING = {B17: 31.0, F14: 7.8, F11: 5.0, F08: 2.4}


def gear_screen(m, target=10000):
    nominal = 10000 if m.bha else 7000
    rpm = SPEED * 30 / pi * 100
    reference = GEAR_RATING[m]
    return reference, nominal, rpm, reference * (nominal * 2000 / (rpm * target)) ** (1 / 3)


# Engineering targets only. N m, nominal K=0.2. Verify threaded material and coating.
TORQUE = {
    "J1S": 3.5,
    "J1O": 4.0,
    "J2S": 1.25,
    "J2O": 2.5,
    "J3S": 1.25,
    "J3O": 2.5,
    "J4S": 1.4,
    "J4O": 1.5,
    "J5S": 1.4,
    "J5O": 1.5,
    "J6S": 0.60,
    "J6O": 0.7,
    "WM": 0.36,
    "WC": 0.70,
    "WR": 1.8,
    "WBm": 0.60,
    "WBc": 3.5,
    "BF": 5,
    "BT": 3.2,
    "BC": 1.2,
    "GM": 0.045,
    "GP": 0.65,
    "GJ": 0.12,
}


def level(p):
    if p.group.startswith("J"):
        return int(p.group[1]) + int(p.group.endswith("O") or p.code.endswith("F"))
    return 7 if p.group in ("REF", "G", "GP", "GJ", "GM") else 0


def drive_rows(items, angles, tag):
    f = frames(angles)
    props = []
    for p in items:
        s = p.placed
        mass = p.mass
        center = np.array(s.Center().toTuple()) / 1000
        inertia = np.array(cq.Shape.matrixOfInertia(s)) * mass / s.Volume() / 1e6
        props.append((level(p), mass, center, inertia))
    rows = []
    for k, ((j, m), (name, _, _, axis, _, _)) in enumerate(zip(AXES.items(), JOINTS, strict=True), 1):
        tr = f[name].wrapped.Transformation()
        rot = np.array([[tr.Value(i + 1, h + 1) for h in range(3)] for i in range(3)])
        u = rot @ axis
        pos = np.array(f[name].toTuple()[0]) / 1000
        end = pos + rot @ np.array(LOC[j].toTuple()[0]) / 1000
        # J1 mounting plane is measured from the floor.
        if k == 1:
            end = np.array([0, 0, 0.302])
        bearing = end - u * (1 if k in (1, 3, 4) else -1) * m.offset / 1000
        mass = 0
        moment = np.zeros(3)
        inertia = 0
        for idx, w, center, tensor in props:
            if idx <= k:
                continue
            mass += w
            moment += np.cross(center - bearing, [0, 0, -w * G])
            arm = np.cross(center - pos, u)
            inertia += w * (arm @ arm) + u @ tensor @ u
        grav = abs(u @ moment)
        tilt = np.linalg.norm(np.cross(u, moment))
        requested = MARGIN * (grav + ACCEL * (inertia + JOUT[m]))
        # Single-axis acceleration screen. Use 1.3 on all gravity reactions
        # for inertial, harness and operating uncertainty in bearing checks.
        fa = 1.3 * mass * G * abs(u[2])
        fr = 1.3 * mass * G * sqrt(max(0, 1 - u[2] ** 2))
        mt = 1.3 * tilt
        radial = fr + 2 * mt / DP[m]
        x, y = (1, 0.45) if fa > 1.5 * radial else (0.67, 0.67)
        pc = x * radial + y * fa
        p0 = radial + 0.44 * fa
        rows.append(
            {
                "case": tag,
                "axis": j,
                "kg": mass,
                "Tg": grav,
                "Jload": inertia,
                "Jout": JOUT[m],
                "Tneed": requested,
                "T0": m.stall,
                "Tmax": m.peak,
                "util": requested / m.stall,
                "Fr": fr,
                "Fa": fa,
                "M": mt,
                "Pc": pc,
                "P0": p0,
                "fs": m.static / max(p0, 1e-9),
                "combined": fr / m.radial + fa / m.axial + mt / m.permissible,
            }
        )
    total = sum(m for _, m, _, _ in props)
    cg = sum(m * c for _, m, c, _ in props) / total
    # Rectangle inside the four ball supports, ignoring any extra help from tyres.
    edge = min(0.171 - abs(cg[0]), 0.171 - abs(cg[1]))
    return rows, {
        "case": tag,
        "mass": total,
        "x": 1000 * cg[0],
        "y": 1000 * cg[1],
        "z": 1000 * cg[2],
        "edge": 1000 * edge,
    }


def screw_rows(items, axes):
    rows = []
    for key, t in TORQUE.items():
        bolts = [p for p in items if p.group == key and p.code.startswith("S")]
        p = bolts[0]
        d = float(p.code[1:].split("x")[0])
        n = len(bolts)
        preload = t * 1000 / (0.2 * d)
        fmin = t * 1000 / (0.24 * d)
        fmax = t * 1000 / (0.16 * d)
        proof = {"10.9": 830, "12.9": 970, "A2-70": 450}[p.material] * METRIC[d][-1]
        shear = 0
        extra = 0
        ratio = 0
        if key.startswith("J"):
            m = AXES[key[:2]]
            r = (m.out_pcd if key.endswith("O") else m.fix_pcd) / 2000
            cases = [a for a in axes if a["axis"] == key[:2]]
            extra = max((a["Fa"] + 2 * a["M"] / r) / n for a in cases)
            shear = 0.14 * n * max(fmin - extra, 0) * r
            ratio = max(a["Tneed"] for a in cases) / shear if shear > 0 else float("inf")
        if key == "GJ":
            extra = 12 * 98 / (2 * 6.5)
        rows.append(
            {
                "group": key,
                "code": p.code,
                "n": n,
                "grade": p.material,
                "torque": t,
                "f0": preload,
                "fmin": fmin,
                "fmax": fmax,
                "extra": extra,
                "proof_use": (fmax + extra) / proof,
                "slip": shear,
                "slip_use": ratio,
                "note": p.note,
            }
        )
    return rows


def wheel_case():
    mass = 26.0
    slope = radians(1)
    speed = (MAX_LINEAR + MAX_ANGULAR * TRACK / 2) / WHEEL_RADIUS * 30 / pi
    force = mass * (0.15 + G * (0.020 * cos(slope) + sin(slope)))
    torque = 1.2 * force * WHEEL_RADIUS / (2 * 0.94)
    stall = 310 * G / 1000
    current = 0.10 + (3 - 0.10) * torque / stall
    rpm = 140 * (1 - torque / stall)
    # One wheel, full half-weight with impact factor 2. Centre planes 105 / 126 / 154.
    F = mass * G
    outboard = F * (154 - 105) / (126 - 105)
    inboard = outboard - F
    life = 1e6 / (60 * speed) * (5000 / outboard) ** 3
    bending = F * 28
    # Hollow shaft Ø12/6.14. Include Kt=2 as a first shoulder estimate.
    section = pi * (12**4 - 6.14**4) / (32 * 12)
    equiv = 2 * sqrt((bending / section) ** 2 + 3 * (1200 / (2 * section)) ** 2)
    return {
        "kg": mass,
        "rpm_need": speed,
        "T": torque,
        "I": current,
        "rpm": rpm,
        "Fr_in": inboard,
        "Fr_out": outboard,
        "fs": 2300 / outboard,
        "life": life,
        "stress": equiv,
    }


def grip_case():
    N = 12.0
    # Extra screw thrust from the overturning couple at each 14 mm long slide.
    load = N * (1 + 2 * 0.075 * 98 / 12) + 2
    t = load * 0.001 / (2 * pi * 0.28)
    i = 0.080 + (0.750 - 0.080) * t / (18 * G / 1000)
    rpm = 220 * (1 - t / (18 * G / 1000))
    return {
        "N": N,
        "safety": 2 * 0.50 * N / (PAYLOAD * (G + 1)),
        "Fa": load,
        "T": t,
        "I": i,
        "rpm": rpm,
        "close_s": (126 - 84) / 2 * 60 / rpm,
        "stroke_s": 40 * 60 / rpm,
    }


def evaluate(home, lift):
    rows = []
    tips = []
    for tag, angles in CASE.items():
        items = {"HOME": home, "LIFT": lift}.get(tag) or robot(angles, 84, True)
        r, t = drive_rows(items, angles, tag)
        rows.extend(r)
        tips.append(t)
    return rows, tips, screw_rows(home, rows), wheel_case(), grip_case()
