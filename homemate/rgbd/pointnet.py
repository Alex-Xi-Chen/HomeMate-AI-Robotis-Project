"""CPU-sized classifiers for single-view tabletop scans. See PROVENANCE.md."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn

from .abstraction import PointNetSetAbstraction as SA
from .abstraction import PointNetSetAbstractionMsg as MSG

WEIGHTS = Path(__file__).parent / "weights"


class PointNet2(nn.Module):
    def __init__(self, variant="msg"):
        super().__init__()
        if variant == "msg":
            self.sa1 = MSG(
                40,
                [0.15, 0.32, 0.55],
                [8, 16, 24],
                0,
                [[8, 8, 16], [8, 12, 16], [8, 16, 24]],
                deepen=1,
                widen=1,
                residual=False,
            )
            self.sa2 = MSG(
                10,
                [0.32, 0.62, 0.95],
                [8, 12, 20],
                56,
                [[16, 16, 24], [16, 24, 32], [24, 24, 40]],
                deepen=1,
                widen=1,
                residual=False,
            )
            self.skip = None
        elif variant == "ssg":
            self.sa1 = SA(40, 0.36, 20, 3, [16, 24, 40], False, deepen=1)
            self.sa2 = SA(10, 0.72, 16, 43, [48, 64, 96], False, deepen=1)
            self.skip = nn.Linear(40, 192)
        else:
            raise ValueError("Choose msg or ssg")
        self.global_sa = SA(None, None, None, 99, [96, 128, 192], True)
        self.head = nn.Sequential(
            nn.Linear(192, 96),
            nn.BatchNorm1d(96),
            nn.ReLU(),
            nn.Dropout(0.35),
            nn.Linear(96, 48),
            nn.BatchNorm1d(48),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(48, 3),
        )

    def features(self, points):
        """Return normalized centroids, local descriptors and the global feature."""
        if (
            points.ndim != 3
            or points.shape[1:] != (256, 3)
            or not torch.isfinite(points).all()
        ):
            raise ValueError("Expected finite B x 256 x 3 XYZ")
        # Keep metric coordinates in the original instance for downstream pose estimation.
        x = points - points.mean(1, keepdim=True)
        x = x / x.norm(dim=-1).amax(1).clamp_min(1e-6)[:, None, None]
        xyz1, f1 = self.sa1(x.transpose(1, 2), None)
        xyz2, f2 = self.sa2(xyz1, f1)
        _, f3 = self.global_sa(xyz2, f2)
        pooled = f3.squeeze(-1)
        if self.skip is not None:
            pooled = pooled + self.skip(f1.amax(-1))
        return xyz2, f2, pooled

    def forward(self, points):
        return self.head(self.features(points)[2])


def load_model(variant="msg", folder=WEIGHTS):
    torch.set_num_threads(1)
    model = PointNet2(variant)
    with np.load(Path(folder) / f"{variant}.npz", allow_pickle=False) as weights:
        model.load_state_dict(
            {k: torch.from_numpy(v) for k, v in weights.items()}, strict=True
        )
    return model.eval()


@torch.inference_mode()
def predict(model, xyz):
    scores = model(torch.as_tensor(xyz, dtype=torch.float32).unsqueeze(0))
    return scores.softmax(-1)[0].numpy()
