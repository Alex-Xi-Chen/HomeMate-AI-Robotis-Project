"""Matched Transformer heads. Only the attention memory routing changes."""

from __future__ import annotations

import numpy as np
import torch
from torch.nn import functional as F

from ..cross.features import DIMS, backbones
from ..cross.model import HEADS, CrossFusion
from ..cross.protocol import CLASSES
from .protocol import MODES, WEIGHTS

SIGMA = 1.5  # CLIP patch pitches


def project_groups(groups, matrix):
    homogeneous = F.pad(groups[:, :, :3], (0, 1), value=1.0)
    uvz = homogeneous @ matrix.transpose(1, 2)
    if not torch.isfinite(uvz).all() or (uvz[..., 2] <= 0).any():
        raise ValueError("Point centroid outside camera frustum")
    return uvz[:, :, :2] / uvz[:, :, 2:]


def bias(query, key):
    # Keys near the projected query get a soft prior. Keep global tokens unbiased.
    distance = (query[:, :, None, :] - key[:, None, :, :]).square().sum(-1)
    logits = F.pad(-distance / (2 * SIGMA**2), (1, 0, 1, 0))
    return logits.repeat_interleave(HEADS, dim=0)


class AlignedFusion(CrossFusion):
    def __init__(self, mode):
        if mode not in MODES:
            raise ValueError("Unknown attention mode")
        super().__init__()
        self.mode = mode
        grid = torch.arange(7, dtype=torch.float32) + 0.5
        yy, xx = torch.meshgrid(grid, grid, indexing="ij")
        self.register_buffer(
            "centers", torch.stack((xx, yy), -1).reshape(1, 49, 2), persistent=False
        )

    def forward(self, inputs):
        if len(inputs) != 5 or any(
            x.shape[1:] != d or x.shape[0] != inputs[0].shape[0]
            for x, d in zip(inputs, (*DIMS, (3, 4)), strict=True)
        ):
            raise ValueError("Invalid aligned features")
        image, patches, shape, groups = [
            proj(x) for proj, x in zip(self.embed, inputs[:4], strict=True)
        ]
        v = torch.cat((image[:, None], patches), 1)
        p = torch.cat((shape[:, None], groups), 1)
        uv = project_groups(inputs[3], inputs[4])
        grid = self.centers.expand(len(v), -1, -1)
        # Compute both directions from the same pre-block state.
        vk, pk = (p, v) if self.mode == "cross" else (v, p)
        vc, pc = (uv, grid) if self.mode == "cross" else (grid, uv)
        vr, va = self.image_reads_cloud(v, vk, bias=bias(grid, vc))
        pr, pa = self.cloud_reads_image(p, pk, bias=bias(uv, pc))
        both = torch.cat((vr[:, 0], vr[:, 1:].mean(1), pr[:, 0], pr[:, 1:].mean(1)), 1)
        return self.classifier(both), {"image_query": va, "cloud_query": pa}


def save(net, path, seed):
    np.savez_compressed(
        path,
        **backbones(),
        classes=CLASSES,
        mode=net.mode,
        seed=seed,
        sigma=SIGMA,
        **{k: v.detach().cpu().numpy() for k, v in net.state_dict().items()},
    )


def load(mode, seed, folder=WEIGHTS):
    net = AlignedFusion(mode)
    with np.load(folder / f"{mode}-{seed}.npz", allow_pickle=False) as data:
        if (
            str(data["mode"]) != mode
            or int(data["seed"]) != seed
            or float(data["sigma"]) != SIGMA
            or tuple(data["classes"]) != CLASSES
            or any(str(data[k]) != v for k, v in backbones().items())
        ):
            raise ValueError("Mismatched aligned checkpoint")
        state = {
            k: torch.from_numpy(data[k])
            for k in data.files
            if k not in {"classes", "mode", "seed", "sigma", "clip", "msg"}
        }
    net.load_state_dict(state, strict=True)
    if any(not torch.isfinite(v).all() for v in state.values()):
        raise ValueError("Non-finite parameters")
    return net.eval().requires_grad_(False)
