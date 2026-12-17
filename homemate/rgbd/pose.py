"""Fit a nearly vertical cylinder in metres, with -X pointing towards the handle."""

from __future__ import annotations

import math

import numpy as np

from ..manipulation.scene import TABLE_Z


def circle(xy):
    x, y = xy.T
    lhs = np.column_stack([2 * x, 2 * y, np.ones(len(x))])
    a, b, c = np.linalg.lstsq(lhs, x * x + y * y, rcond=None)[0]
    return np.array([a, b]), math.sqrt(max(0, c + a * a + b * b))


def robust_circle(xy):
    # A handle, rim and background outliers should not widen the body.
    rng = np.random.default_rng(462)
    a, b, c = xy[
        rng.integers(
            len(xy),
            size=(
                3,
                112,
            ),
        )
    ]
    u, v = b - a, c - a
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    valid = np.abs(det) > 0.00012
    if not valid.any():
        return None
    u, v, det = u[valid], v[valid], det[valid]
    uu = (u * u).sum(1) / 2
    vv = (v * v).sum(1) / 2
    delta = (
        np.column_stack((uu * v[:, 1] - vv * u[:, 1], vv * u[:, 0] - uu * v[:, 0]))
        / det[:, None]
    )
    radius = np.linalg.norm(delta, axis=1)
    centres = delta + a[valid]
    valid = (radius > 0.031) & (radius < 0.059)
    if not valid.any():
        return None
    error = np.abs(
        np.linalg.norm(xy[None] - centres[valid, None], axis=2) - radius[valid, None]
    )
    idx = np.argmin(np.minimum(error, 0.002).sum(1))
    keep = error[idx] < 0.002
    for _ in range(3):
        if keep.mean() < 0.66:
            return None
        center, r = circle(xy[keep])
        keep = np.abs(np.linalg.norm(xy - center, axis=1) - r) < 0.002
    if keep.mean() < 0.66:
        return None
    return center, r, keep


def estimate(points, station):
    """Infer xyz and orthonormal object frame. Unknown axial yaw is explicit."""
    if len(points) < 115 or not np.isfinite(points).all():
        return None
    pts = points.copy()
    pts[:, :2] -= station
    height = float(np.quantile(pts[:, 2], 0.997) - TABLE_Z)
    if not 0.096 <= height <= 0.125:
        return None
    z = TABLE_Z + height / 2
    fit = robust_circle(pts[:, :2])
    if fit is None:
        return None
    _center, r, mask = fit
    # Use slice centres to estimate lean in both axes without reading a body pose.
    slices = []
    for low in (-0.046, -0.024, -0.002, 0.020):
        band = pts[mask & (pts[:, 2] - z > low) & (pts[:, 2] - z < low + 0.021)]
        if len(band) > 25:
            xy, rad = circle(band[:, :2])
            if abs(rad - r) < 0.004:
                slices.append([band[:, 2].mean() - z, *xy])
    if len(slices) < 3:
        return None
    slices = np.array(slices)
    slope, base = np.polyfit(slices[:, 0], slices[:, 1:], 1)
    axis = np.r_[slope, 1.0]
    axis /= np.linalg.norm(axis)
    if math.degrees(math.acos(axis[2])) > 5 or np.linalg.norm(base) > 0.060:
        return None
    rel = pts[:, :2] - base - (pts[:, 2:3] - z) * slope
    radial = np.linalg.norm(rel, axis=1)
    shell = rel[(radial > r + 0.012) & (radial < r + 0.055)]
    visible = len(shell) >= 10
    if visible:
        # Points near the outer arch constrain yaw better than the attachment points.
        shell = shell[
            np.linalg.norm(shell, axis=1)
            >= np.quantile(np.linalg.norm(shell, axis=1), 0.55)
        ]
        direction = -np.median(shell, axis=0)
        if np.linalg.norm(direction) < r:
            return None
    else:
        direction = np.array([1.0, 0.0])
    forward = np.r_[direction, 0.0]
    lateral = np.cross(axis, forward)
    lateral /= np.linalg.norm(lateral)
    forward = np.cross(lateral, axis)
    rot = np.column_stack((forward, lateral, axis))
    yaw = math.atan2(forward[1], forward[0])
    xy = (base + station).tolist()
    diameter = 2000 * r
    if not 74 <= diameter <= 100 or abs(yaw) > 0.72:
        return None
    return {
        "xy": xy,
        "xyz": xy + [z],
        "rotation": rot.tolist(),
        "yaw_rad": yaw if visible else None,
        "tilt_deg": math.degrees(math.acos(axis[2])),
        "height_mm": height * 1000,
        "diameter_mm": diameter,
        "inlier_fraction": float(mask.mean()),
        "gap_mm": max(84.0, round(diameter, 1)),
    }
