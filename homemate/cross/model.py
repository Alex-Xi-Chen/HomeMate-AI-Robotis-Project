"""Two-stream cross-attention on CLIP image tokens and PointNet++ surface descriptors."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn

from .features import DIMS, KEYS, backbones
from .protocol import CLASSES

DEFAULT = Path(__file__).with_name("attention.npz")
WIDTH = 64
HEADS = 4


class Projection(nn.Module):
    def __init__(self, size):
        super().__init__()
        self.register_buffer("mu", torch.zeros(size))
        self.register_buffer("sigma", torch.ones(size))
        self.project = nn.Linear(size, WIDTH)

    @torch.no_grad()
    def fit(self, batch):
        # Only the training fold contributes to normalization.
        data = batch.reshape(-1, batch.shape[-1])
        self.mu.copy_(data.mean(0))
        self.sigma.copy_(data.std(0, correction=0).clamp_min(0.005))

    def forward(self, x):
        return self.project(((x - self.mu) / self.sigma).clamp(-6, 6))


class CrossBlock(nn.Module):
    """Queries stay in one stream and keys and values come from the other."""

    def __init__(self):
        super().__init__()
        self.norm_q = nn.LayerNorm(WIDTH)
        self.norm_kv = nn.LayerNorm(WIDTH)
        self.attention = nn.MultiheadAttention(WIDTH, HEADS, batch_first=True)
        self.dropout = nn.Dropout(0.1)
        self.ffn = nn.Sequential(
            nn.LayerNorm(WIDTH),
            nn.Linear(WIDTH, 2 * WIDTH),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(2 * WIDTH, WIDTH),
        )

    def forward(self, queries, memory, *, bias=None):
        kv = self.norm_kv(memory)
        delta, weights = self.attention(
            self.norm_q(queries),
            kv,
            kv,
            need_weights=True,
            average_attn_weights=False,
            attn_mask=bias,
        )
        x = queries + self.dropout(delta)
        return x + self.dropout(self.ffn(x)), weights


class CrossFusion(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.ModuleList(Projection(d[-1]) for d in DIMS)
        self.image_reads_cloud = CrossBlock()
        self.cloud_reads_image = CrossBlock()
        self.classifier = nn.Sequential(
            nn.LayerNorm(WIDTH * 4),
            nn.Linear(WIDTH * 4, 96),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(96, len(CLASSES)),
        )

    def fit_normalization(self, inputs):
        for proj, tensor in zip(self.embed, inputs, strict=True):
            proj.fit(tensor)

    def forward(self, inputs, *, bypass=False):
        if len(inputs) != len(KEYS) or any(
            x.shape[1:] != shape or x.shape[0] != inputs[0].shape[0]
            for x, shape in zip(inputs, DIMS, strict=True)
        ):
            raise ValueError("Invalid CLIP and PointNet++ feature dimensions")
        image, patches, shape, groups = [
            proj(x) for proj, x in zip(self.embed, inputs, strict=True)
        ]
        # CLIP already includes learned 2D positions. Each local point feature includes XYZ.
        v = torch.cat((image[:, None], patches), 1)
        p = torch.cat((shape[:, None], groups), 1)
        maps = {}
        if not bypass:
            v2, maps["image_to_cloud"] = self.image_reads_cloud(v, p)
            p2, maps["cloud_to_image"] = self.cloud_reads_image(p, v)
            v, p = v2, p2
        both = torch.cat((v[:, 0], v[:, 1:].mean(1), p[:, 0], p[:, 1:].mean(1)), 1)
        return self.classifier(both), maps


def save_model(path, model):
    np.savez_compressed(
        path,
        **backbones(),
        classes=CLASSES,
        **{k: v.detach().cpu().numpy() for k, v in model.state_dict().items()},
    )


def load_model(path=None):
    model = CrossFusion()
    with np.load(path or DEFAULT, allow_pickle=False) as data:
        if tuple(data["classes"]) != CLASSES or any(
            str(data[k]) != h for k, h in backbones().items()
        ):
            raise ValueError("Checkpoint does not match the frozen encoders")
        state = {
            k: torch.from_numpy(data[k])
            for k in data.files
            if k not in ("classes", "clip", "msg")
        }
    model.load_state_dict(state, strict=True)
    if any(not torch.isfinite(v).all() for v in state.values()):
        raise ValueError("Invalid checkpoint")
    return model.eval().requires_grad_(False)
