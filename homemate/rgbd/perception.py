"""Ablations share the same observations. No simulator handles enter detection."""

from __future__ import annotations

import math
import time

import numpy as np

from ..autonomy.perception import locate
from .cloud import LABELS, split_instances
from .pose import estimate

MODES = ("mono", "depth", "pointnet", "fusion")


def crop_bounds(bbox):
    x0, y0, x1, y1 = bbox
    half = min(224, max(65, round(0.80 * max(x1 - x0, y1 - y0))))
    x, y = np.clip([(x0 + x1) // 2, (y0 + y1) // 2], half, 448 - half)
    return int(x - half), int(y - half), 2 * half


def crop(rgb, bbox):
    left, top, size = crop_bounds(bbox)
    return rgb[top : top + size, left : left + size]


class Detector:
    def __init__(self, mode="fusion", *, variant="msg", weights=None):
        if mode not in MODES:
            raise ValueError("Unknown perception mode")
        self.mode = mode
        self.variant = variant
        self.clip = self.net = None
        if mode in ("mono", "fusion"):
            from ..embodied.vision import CupVerifier

            self.clip = CupVerifier()
        if mode in ("pointnet", "fusion"):
            from .pointnet import WEIGHTS, load_model

            self.net = load_model(variant, weights or WEIGHTS)

    def detect(self, rgb, xyz, colors, odom, station):
        start = time.perf_counter()
        if self.mode == "mono":
            result = self.clip(rgb)
            pose = locate(rgb, odom, station) if result["ok"] else None
            if pose:
                pose.update(gap_mm=84.0, yaw_rad=0.0, diameter_mm=84.0)
            result.update(pose=pose, instances=[], ok=bool(pose))
        else:
            result = self.spatial(rgb, xyz, colors, odom, station)
        result.update(mode=self.mode, latency_ms=(time.perf_counter() - start) * 1000)
        return result

    def spatial(self, rgb, xyz, colors, odom, station):
        objects = split_instances(xyz, colors, odom, station)
        candidates = []
        for item in objects:
            c = item.rgb.astype(np.int16)
            neutral = float(((np.ptp(c, axis=1) < 40) & (c.min(1) > 92)).mean())
            body = estimate(item.xyz, station)
            pn = {}
            visual = {}
            if self.net is not None:
                from .pointnet import predict

                pn = dict(
                    zip(
                        LABELS,
                        predict(self.net, item.sample()).astype(float).tolist(),
                        strict=True,
                    )
                )
            if self.clip is not None:
                visual = self.clip(rgb if len(objects) == 1 else crop(rgb, item.bbox))[
                    "scores"
                ]
            geometry = bool(body)
            if self.mode == "depth":
                score = float(geometry)
                allow = geometry
            elif self.mode == "pointnet":
                score = pn["mug"]
                allow = geometry and score >= 0.65
            else:
                score = math.sqrt(pn["mug"] * visual["mug"])
                allow = (
                    geometry
                    and body["yaw_rad"] is not None
                    and neutral >= 0.60
                    and min(visual["mug"], pn["mug"]) >= 0.60
                    and score >= 0.80
                )
            candidates.append(
                {
                    "bbox": list(item.bbox),
                    "points": len(item.xyz),
                    "white_fraction": neutral,
                    "pose": body,
                    "clip": visual,
                    "pointnet": pn,
                    "score": score,
                    "accepted": bool(allow),
                }
            )
        valid = sorted(
            [i for i in candidates if i["accepted"]], key=lambda v: -v["score"]
        )
        ok = len(valid) == 1
        winner = valid[0] if ok else None
        fallback = max(candidates, key=lambda v: v["score"], default=None)
        if not candidates:
            label = "empty"
        elif len(valid) > 1:
            label = "ambiguous"
        elif ok:
            label = "mug"
        else:
            guesses = fallback["pointnet"] or fallback["clip"]
            label = max(guesses, key=guesses.get) if guesses else "unknown"
        return {
            "pose": winner["pose"] if ok else None,
            "ok": ok,
            "label": label,
            "instances": candidates,
            "scores": {"mug": (winner or fallback or {}).get("score", 0.0)},
            "variant": self.variant if self.net else None,
        }
