"""Normalization is fit exclusively on successful training episodes."""

from __future__ import annotations

import torch

from .data import arrays
from .protocol import SEEDS


def load_groups():
    seen = set()
    ids = {}
    groups = {}
    for split in SEEDS:
        keys, rgb, state, actions, hashes = arrays(split)
        if seen.intersection(hashes) or len(set(hashes)) != len(keys):
            raise ValueError("Train/validation overlap")
        seen.update(hashes)
        ids[split] = keys
        y = torch.from_numpy(actions)
        if split == "train":
            center = y.mean(0)
            scale = y.std(0).maximum(torch.tensor([0.002] * 6 + [0.2]))
        groups[split] = (
            torch.from_numpy(rgb).permute(0, 3, 1, 2).float() / 255,
            torch.from_numpy(state),
            (y - center) / scale,
        )
    return {"ids": ids, "groups": groups, "center": center, "scale": scale}
