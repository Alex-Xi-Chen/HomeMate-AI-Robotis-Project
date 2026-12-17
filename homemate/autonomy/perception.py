"""Metric grounding of a CLIP-approved mug in the calibrated front camera."""

from __future__ import annotations

import math

import numpy as np


def locate(rgb, pose, centre):
    """Intersect the two silhouette tangents of an upright 84 mm cylinder.

    The horizontal strip intersects the handle too. Keep the widest white
    interval, reject clipping and geometrically implausible detections.
    """
    if rgb.shape != (448, 448, 3) or rgb.dtype != np.uint8:
        raise ValueError("Unsupported camera calibration")
    pixels = rgb[218:230].astype(np.int16)
    mask = ((pixels.min(axis=2) > 110) & (np.ptp(pixels, axis=2) < 25)).sum(axis=0) >= 9
    edges = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0])).reshape(-1, 2)
    if not len(edges):
        return None
    left, right = max(edges, key=lambda pair: pair[1] - pair[0])
    if left < 2 or right > 446 or not 120 <= right - left <= 205:
        return None
    f = 224 / math.tan(math.radians(16))
    a, b = (math.atan((224 - u) / f) for u in (left, right))
    length = 0.042 / math.sin((a - b) / 2)
    yaw = pose.yaw
    bearing = yaw - math.atan(0.24) + (a + b) / 2
    x = (
        pose.x
        + 0.12 * math.cos(yaw)
        - 0.096 * math.sin(yaw)
        + length * math.cos(bearing)
    )
    y = (
        pose.y
        + 0.12 * math.sin(yaw)
        + 0.096 * math.cos(yaw)
        + length * math.sin(bearing)
    )
    if not math.isfinite(x + y) or math.dist((x, y), centre) > 0.060:
        return None
    return {"xy": [x, y], "pixel_edges": [int(left), int(right)], "range_m": length}
