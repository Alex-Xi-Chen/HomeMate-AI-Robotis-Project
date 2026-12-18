"""Run the learned white-mug classifier before the existing pose and jaw limits."""

from __future__ import annotations

import time

import numpy as np
import torch

from ..rgbd.cloud import split_instances
from ..rgbd.perception import crop
from ..rgbd.pose import estimate
from .features import Encoders, sha
from .model import DEFAULT, load_model
from .protocol import CLASSES, THRESHOLD


def attention_summary(maps):
    # Average heads and local queries. Key zero is the global token, kept separately.
    return {k: v[0, :, 1:, :].mean(dim=(0, 1)).tolist() for k, v in maps.items()}


class InstanceDetector:
    """Shared motion gates for learned instance classifiers."""

    def score_instance(self, rgb, item, count, odom):
        raise NotImplementedError

    def detect(self, rgb, xyz, colors, odom, station):
        start = time.perf_counter()
        objects = split_instances(xyz, colors, odom, station)
        candidates = []
        for item in objects:
            c = item.rgb.astype(np.int16)
            white = float(((np.ptp(c, axis=1) < 40) & (c.min(1) > 92)).mean())
            pose = estimate(item.xyz, station)
            prediction = self.score_instance(rgb, item, len(objects), odom)
            score = prediction["probabilities"]["white_mug"]
            accepted = bool(
                pose
                and pose["yaw_rad"] is not None
                and white >= 0.60
                and score >= THRESHOLD
            )
            candidates.append(
                {
                    "bbox": list(item.bbox),
                    "points": len(item.xyz),
                    "white_fraction": white,
                    "pose": pose,
                    **prediction,
                    "score": score,
                    "accepted": accepted,
                }
            )
        valid = [item for item in candidates if item["accepted"]]
        ok = len(valid) == 1
        top = (
            valid[0] if ok else max(candidates, key=lambda c: c["score"], default=None)
        )
        if not candidates:
            label = "empty"
        elif len(valid) > 1:
            label = "ambiguous"
        elif ok:
            label = "mug"
        else:
            probs = top["probabilities"]
            label = max(probs, key=probs.get)
        return {
            "mode": self.mode,
            "variant": "msg",
            "checkpoint": self.checkpoint,
            "label": label,
            "ok": ok,
            "pose": top["pose"] if ok else None,
            "instances": candidates,
            "scores": {"mug": top["score"] if top else 0.0},
            "latency_ms": (time.perf_counter() - start) * 1000,
        }


class CrossDetector(InstanceDetector):
    mode = "cross"

    def __init__(self, weights=None):
        self.encoders = Encoders()
        self.head = load_model(weights)
        self.checkpoint = sha(weights or DEFAULT)

    @torch.inference_mode()
    def classify(self, rgb, points):
        return self.forward_features(self.encoders(rgb, points))

    @torch.inference_mode()
    def forward_features(self, features):
        tensors = [torch.from_numpy(a).unsqueeze(0) for a in features]
        logits, maps = self.head(tensors)
        if not torch.isfinite(logits).all():
            raise ValueError("Invalid fusion output")
        return dict(
            zip(CLASSES, logits[0].softmax(-1).tolist(), strict=True)
        ), attention_summary(maps)

    def score_instance(self, rgb, item, count, odom):
        pixels = rgb if count == 1 else crop(rgb, item.bbox)
        probs, maps = self.classify(pixels, item.sample())
        return {"probabilities": probs, "attention": maps}
