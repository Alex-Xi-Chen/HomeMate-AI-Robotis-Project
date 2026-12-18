"""Calibrated active RGB-D perception, independent CLIP text scores and shape evidence."""

from __future__ import annotations

import math
import time

import numpy as np

from ..rgbd.cloud import to_world
from .scenes import SIDE_PITCH, SIDE_POSITION, SIDE_YAW


class ReviewPose:
    """Analytical extrinsics of the oblique camera. No simulator pose access."""

    def __init__(self, state):
        self.x, self.y, self.yaw = state.x, state.y, state.yaw

    def optical_to_world(self, xyz):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        dx, dy, dz = SIDE_POSITION
        origin = np.array(
            [self.x + c * dx - s * dy, self.y + s * dx + c * dy, 0.070 + dz]
        )
        a = self.yaw + SIDE_YAW
        sa, ca = math.sin(a), math.cos(a)
        sp, cp = math.sin(SIDE_PITCH), math.cos(SIDE_PITCH)
        axes = np.array(
            [[sa, -ca, 0.0], [-sp * ca, -sp * sa, -cp], [cp * ca, cp * sa, -sp]]
        )
        return xyz @ axes + origin


def shape_evidence(points, colors, pose):
    """Measure protrusion height and dark interior from the observed surface."""
    if not pose:
        return None
    local = (points - np.asarray(pose["xyz"])) @ np.asarray(pose["rotation"])
    r = pose["diameter_mm"] / 2000
    mask = (
        (local[:, 0] < -r - 0.012)
        & (local[:, 0] > -r - 0.055)
        & (abs(local[:, 1]) < 0.021)
        & (abs(local[:, 2]) < 0.048)
    )
    edge = local[mask, 2]
    span = (
        float(np.ptp(np.quantile(edge, [0.05, 0.95])) * 1000)
        if len(edge) >= 8
        else None
    )
    top = (np.linalg.norm(local[:, :2], axis=1) < 0.72 * r) & (
        abs(local[:, 2] - 0.055) < 0.005
    )
    return {
        "protrusion_mm": span,
        "edge_points": int(mask.sum()),
        "rim_points": int(top.sum()),
        "dark_ratio": float((colors[top].max(axis=1) < 110).mean())
        if top.sum() >= 20
        else None,
    }


class Sensors:
    def __init__(self):
        import torch

        from ..ablation.perception import AlignedDetector
        from ..embodied.vision import CupVerifier

        torch.set_num_threads(1)
        self.fusion = AlignedDetector("cross")
        self.vlm = CupVerifier()
        self.camera = "front_rgb"

    def detect(self, rgb, xyz, colors, state, station):
        start = time.perf_counter()
        pose = state if self.camera == "front_rgb" else ReviewPose(state)
        obs = self.fusion.detect(rgb, xyz, colors, pose, station)
        obs["vlm"] = self.vlm(rgb)
        obs["view"] = self.camera
        obs["odom"] = [state.x, state.y, state.yaw]
        obs["stamp"] = state.time_s
        obs["shape_check"] = shape_evidence(to_world(xyz, pose), colors, obs["pose"])
        obs["latency_ms"] = 1000 * (time.perf_counter() - start)
        return obs
