"""Independently replay wrist positions from qpos, without loading the simulator."""

from __future__ import annotations

import math

import numpy as np

from ..imitation.motion import validated
from ..manipulation.model import JOINTS, TOOL
from ..manipulation.servo import CLEARANCE_Z
from ..rgbd.audit import require


def cross_matrix(v):
    x, y, z = v
    return np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])


def wrist(base, angles):
    position = np.array(base[:3], dtype=float)
    w = base[3]
    k = cross_matrix(base[4:7])
    rotation = np.eye(3) + 2 * w * k + 2 * k @ k
    for (_, _, offset, axis, _, _), theta in zip(JOINTS, angles, strict=True):
        position += rotation @ offset
        k = cross_matrix(axis)
        rotation = rotation @ (
            np.eye(3) + math.sin(theta) * k + (1 - math.cos(theta)) * k @ k
        )
    return position - TOOL * rotation[:, 2], rotation[2, 2]


def endpoints(r, rows):
    picks = [(i, e) for i, e in enumerate(r["events"]) if e["tool"] == "grasp"]
    distances = []
    for (i, e), c in zip(picks, r["team"]["inferences"], strict=True):
        before = next(x for x in reversed(rows) if x["step"] <= i)
        qpos = before["arm"]["qpos"]
        p = r["events"][i - 1]["observation"]["pose"]
        require(
            np.allclose(c["joints"], qpos[9:17], atol=1e-6, rtol=0),
            "different joint input",
        )
        q, _ = validated(c["prediction"], p["gap_mm"])
        errors = []
        unsafe = False
        for j, pose in enumerate(q[:3]):
            tcp, vertical = wrist(qpos, pose)
            target = [*p["xy"], p["xyz"][2] if j == 1 else CLEARANCE_Z]
            errors.append(math.dist(tcp, target))
            unsafe |= bool(errors[-1] > 0.012 or vertical < math.cos(math.radians(6)))
        if unsafe:
            require(
                e["observation"] == {"event": "halt", "detail": "unsafe_endpoint"}
                and c["first_segment"] == c["last_segment"],
                "endpoint veto",
            )
        else:
            require(
                np.allclose(errors, c["endpoint_error_m"], atol=1e-7, rtol=0),
                "endpoint evidence",
            )
        distances.extend(errors)
    return round(1000 * max(distances), 4) if distances else None
