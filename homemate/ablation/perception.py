"""Use the same pre-processing, semantic threshold and motion gates in both arms."""

from __future__ import annotations

import torch

from ..cross.features import Encoders, sha
from ..cross.perception import InstanceDetector, attention_summary
from ..cross.protocol import CLASSES
from .dataset import registered_view
from .model import load
from .protocol import SEEDS, WEIGHTS


class AlignedDetector(InstanceDetector):
    def __init__(self, mode="cross", folder=None, *, encoders=None):
        folder = folder or WEIGHTS
        self.mode = mode
        self.encoders = encoders or Encoders()
        self.heads = [load(mode, seed, folder) for seed in SEEDS]
        self.checkpoint = {str(s): sha(folder / f"{mode}-{s}.npz") for s in SEEDS}

    @torch.inference_mode()
    def score_instance(self, rgb, item, count, odom):
        pixels, points, matrix = registered_view(rgb, item, count, odom)
        features = (*self.encoders(pixels, points), matrix)
        batch = [torch.from_numpy(x).unsqueeze(0) for x in features]
        pairs = [net(batch) for net in self.heads]
        probs = torch.cat([logits for logits, _ in pairs]).softmax(-1)
        if not torch.isfinite(probs).all():
            raise ValueError("Invalid prediction")
        names = (
            ("image_to_cloud", "cloud_to_image")
            if self.mode == "cross"
            else ("image_to_image", "cloud_to_cloud")
        )
        maps = {
            name: torch.stack([maps[k] for _, maps in pairs]).mean(0)
            for name, k in zip(names, ("image_query", "cloud_query"), strict=True)
        }
        members = {
            str(seed): dict(zip(CLASSES, p.tolist(), strict=True))
            for seed, p in zip(SEEDS, probs, strict=True)
        }
        mean = {k: sum(p[k] for p in members.values()) / len(members) for k in CLASSES}
        return {
            "probabilities": mean,
            "members": members,
            "attention": attention_summary(maps),
        }
