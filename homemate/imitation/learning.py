"""Parameter-efficient SmolVLA flow tuning and an RGB-conditioned Diffusion Policy."""

from __future__ import annotations

import math

import numpy as np
import torch
from safetensors.torch import load_file
from torch import nn
from torch.nn import functional as F

from .protocol import ROOT, features

FLOW_STEPS = 5
DDIM_STEPS = 10
NOISE_SEED = 72177


def noise(n, width):
    # Common random numbers for paired, deterministic evaluation.
    gen = torch.Generator().manual_seed(NOISE_SEED)
    return torch.randn(1, 4, width, generator=gen).expand(n, -1, -1).clone()


class Condition(nn.Module):
    """Shared design, separately trained low-dimensional conditioning branches."""

    def __init__(self):
        super().__init__()
        self.direct = nn.Linear(12, 28)
        self.mix = nn.Sequential(nn.Linear(12, 64), nn.SiLU(), nn.Linear(64, 28))

    def forward(self, q):
        return (self.direct(q) + self.mix(q)).view(-1, 4, 7)


class FlowHead(nn.Module):
    """Fine-tune the expert readout using a data-prediction parameterization of velocity."""

    def __init__(self):
        super().__init__()
        self.pose = Condition()
        self.adapt = nn.Sequential(nn.LayerNorm(720), nn.Linear(720, 48), nn.SiLU())
        self.action_out = nn.Sequential(
            nn.Linear(48 + 7 + 12 + 4 + 1, 64), nn.SiLU(), nn.Linear(64, 7)
        )

    def forward(self, hidden, base, x, t, state):
        # Fuse pre-trained expert features, its endpoint estimate and proprioception.
        time = t[:, None, None]
        original = x[:, :, :7] - time * base[:, :, :7]
        joint = torch.cat(
            [
                self.adapt(hidden),
                original,
                state[:, None].expand(-1, 4, -1),
                torch.eye(4)[None].expand(len(x), -1, -1),
                time.expand(-1, 4, 1),
            ],
            -1,
        )
        estimate = self.pose(state) + self.action_out(joint)
        return (x[:, :, :7] - estimate) / time.clamp_min(1e-5)

    @torch.no_grad()
    def sample(self, net, prefix, state):
        x = noise(len(state), 32)
        for step in range(FLOW_STEPS, 0, -1):
            t = torch.full((len(x),), step / FLOW_STEPS)
            hidden, base = net.expert(prefix, x, t)
            velocity = self(hidden, base, x, t, state)
            x = x - torch.cat([velocity, base[:, :, 7:]], 2) / FLOW_STEPS
        return x[:, :, :7]


class FiLMBlock(nn.Module):
    def __init__(self, cin, cout):
        super().__init__()
        self.proj = nn.Conv1d(cin, cout, 3, padding=1)
        self.cond = nn.Linear(60, cout * 2)
        self.out = nn.Sequential(
            nn.GroupNorm(4, cout), nn.SiLU(), nn.Conv1d(cout, cout, 3, padding=1)
        )
        self.skip = nn.Conv1d(cin, cout, 1) if cin != cout else nn.Identity()

    def forward(self, x, condition):
        scale, bias = self.cond(condition).unsqueeze(2).chunk(2, 1)
        return self.skip(x) + self.out(self.proj(x) * (1 + scale) + bias)


class DiffusionPolicy(nn.Module):
    """Temporal 1D U-Net, image encoder, cosine forward process and deterministic DDIM."""

    def __init__(self):
        super().__init__()
        self.pose = Condition()
        self.camera = nn.Sequential(
            nn.Conv2d(3, 12, 5, stride=2, padding=2),
            nn.SiLU(),
            nn.Conv2d(12, 24, 3, stride=2, padding=1),
            nn.SiLU(),
            nn.AdaptiveAvgPool2d((2, 2)),
            nn.Flatten(),
            nn.Linear(96, 32),
        )
        self.down = FiLMBlock(7, 32)
        self.core = FiLMBlock(32, 48)
        self.up = FiLMBlock(80, 32)
        self.out = nn.Conv1d(32, 7, 1)
        alpha = torch.cos(
            (torch.arange(101) / 100 + 0.008) / 1.008 * math.pi / 2
        ).square()
        self.register_buffer("alpha", (alpha / alpha[0]).clamp_min(0.0001))

    def forward(self, x, t, state, vision):
        a = t[:, None] * (2 * math.pi / 100) * torch.arange(1, 9)[None]
        cond = torch.cat([state, vision, a.sin(), a.cos()], 1)
        skip = self.down(x.transpose(1, 2), cond)
        latent = self.core(F.avg_pool1d(skip, 2), cond)
        fused = torch.cat(
            [
                skip,
                F.interpolate(
                    latent, scale_factor=2, mode="linear", align_corners=False
                ),
            ],
            1,
        )
        return self.pose(state) + self.out(self.up(fused, cond)).transpose(1, 2)

    def train_loss(self, image, state, target):
        t = torch.randint(1, 101, (len(target),))
        a = self.alpha[t, None, None]
        x = a.sqrt() * target + (1 - a).sqrt() * torch.randn_like(target)
        return F.mse_loss(self(x, t, state, self.camera(image)), target)

    @torch.no_grad()
    def sample(self, images, state):
        emb = self.camera(images)
        x = noise(len(images), 7)
        for i in range(100, 0, -100 // DDIM_STEPS):
            a, b = self.alpha[i], self.alpha[i - 100 // DDIM_STEPS]
            clean = self(x, torch.full((len(x),), i), state, emb)
            eps = (x - a.sqrt() * clean) / (1 - a).sqrt()
            x = b.sqrt() * clean + (1 - b).sqrt() * eps
        return x


def resize(images):
    return F.interpolate(images, size=(48, 48), mode="area") * 2 - 1


def model_for(name):
    return {"smolvla": FlowHead, "diffusion": DiffusionPolicy}[name]()


class Picker:
    def __init__(self, name, folder=ROOT / "weights"):
        self.name = name
        values = load_file(folder / (name + ".safetensors"))
        self.center = values.pop("center")
        self.scale = values.pop("scale")
        self.model = model_for(name).eval()
        self.model.load_state_dict(values, strict=True)
        if name == "smolvla":
            from .smol import SmolVLA

            self.backbone = SmolVLA()

    @torch.inference_mode()
    def predict(self, rgb, frame, joints):
        images = (
            torch.from_numpy(np.array(rgb, copy=True)).permute(2, 0, 1)[None].float()
            / 255
        )
        state = torch.from_numpy(features(frame, joints))[None]
        if self.name == "smolvla":
            prefix = self.backbone.prefix(images, state)
            pred = self.model.sample(self.backbone, prefix, state)
        else:
            pred = self.model.sample(resize(images), state)
        return (pred[0] * self.scale + self.center).numpy().copy()
