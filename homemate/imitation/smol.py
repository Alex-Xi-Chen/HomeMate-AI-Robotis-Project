"""Run the upstream LeRobot SmolVLA backbone and action expert on a single RGB stream."""

from __future__ import annotations

import json
import math
from importlib import metadata, util

import torch
from safetensors.torch import load_file
from torch import nn
from torch.nn import functional as F

from .assets import ensure
from .protocol import MODELS, SKILL


def upstream():
    # Load the self-contained upstream layer without importing LeRobot's optional
    # hardware, dataset, RL and other unrelated policy dependencies.
    dist = metadata.distribution("lerobot")
    if dist.version != "0.4.4":
        raise RuntimeError("Use lerobot==0.4.4 for the pinned SmolVLA expert")
    path = dist.locate_file("lerobot/policies/smolvla/smolvlm_with_expert.py")
    spec = util.spec_from_file_location("smolvlm_with_expert", path)
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SmolVLMWithExpertModel


class SmolVLA(nn.Module):
    """Checkpoint-compatible prefix and flow path with a four-keyframe action horizon."""

    def __init__(self):
        super().__init__()
        from transformers.modeling_utils import no_init_weights

        ensure("smolvla")
        cfg = json.loads((MODELS / "config.json").read_text())
        fields = (
            "num_expert_layers",
            "num_vlm_layers",
            "self_attn_every_n_layers",
            "attention_mode",
            "expert_width_multiplier",
            "freeze_vision_encoder",
            "train_expert_only",
        )
        with no_init_weights():
            self.vlm_with_expert = upstream()(
                str(MODELS / "vlm"),
                load_vlm_weights=False,
                device="cpu",
                **{k: cfg[k] for k in fields},
            )
        self.state_proj = nn.Linear(32, 960)
        self.action_in_proj = nn.Linear(32, 720)
        self.action_time_mlp_in = nn.Linear(1440, 720)
        self.action_time_mlp_out = nn.Linear(720, 720)
        self.action_out_proj = nn.Linear(720, 32)
        weights = load_file(MODELS / "model.safetensors")
        self.load_state_dict(
            {k.removeprefix("model."): v for k, v in weights.items()}, strict=True
        )
        self.float().eval().requires_grad_(False)
        self.words = torch.tensor(
            self.vlm_with_expert.processor.tokenizer.encode(SKILL)
        )[None]
        periods = cfg["min_period"] * (
            cfg["max_period"] / cfg["min_period"]
        ) ** torch.linspace(0.0, 1.0, 360, dtype=torch.float64)
        self.freq = 2 * math.pi / periods

    @torch.no_grad()
    def prefix(self, pixels, state):
        n = len(state)
        image = (
            F.interpolate(pixels, size=(256, 256), mode="bilinear", align_corners=False)
            * 2
            - 1
        )
        net = self.vlm_with_expert
        img = net.embed_image(image)
        words = net.embed_language_tokens(self.words.expand(n, -1))
        # Original state slots correspond to arm and gripper, followed by metrology.
        s = torch.cat([state[:, 5:], state[:, :5]], 1)
        token = self.state_proj(F.pad(s, (0, 32 - s.size(1))))[:, None]
        tokens = torch.cat([img * math.sqrt(960), words * math.sqrt(960), token], 1)
        m = tokens.size(1)
        mask = torch.ones((n, m, m), dtype=torch.bool)
        mask[:, :-1, -1] = False
        _, kv = net(
            attention_mask=mask,
            position_ids=torch.arange(m).expand(n, -1),
            inputs_embeds=[tokens, None],
            use_cache=True,
            fill_kv_cache=True,
        )
        return torch.stack(
            [torch.stack([v["key_states"], v["value_states"]], 1) for v in kv.values()],
            1,
        )

    @torch.no_grad()
    def expert(self, cache, x, t):
        n, horizon = x.shape[:2]
        emb = self.action_in_proj(x)
        angle = t[:, None] * self.freq
        temporal = (
            torch.cat([angle.sin(), angle.cos()], 1).float()[:, None].expand_as(emb)
        )
        suffix = self.action_time_mlp_out(
            F.silu(self.action_time_mlp_in(torch.cat([emb, temporal], -1)))
        )
        length = cache.shape[3]
        mask = torch.ones(horizon, length + horizon, dtype=torch.bool).tril(
            diagonal=length
        )
        kv = {
            i: {"key_states": layer[:, 0], "value_states": layer[:, 1]}
            for i, layer in enumerate(cache.unbind(1))
        }
        (_, hidden), _ = self.vlm_with_expert(
            attention_mask=mask.expand(n, -1, -1),
            position_ids=(length + torch.arange(horizon)).expand(n, -1),
            inputs_embeds=[None, suffix],
            past_key_values=kv,
            use_cache=True,
            fill_kv_cache=False,
        )
        return hidden.float(), self.action_out_proj(hidden.float())


def cached_prefix(net, images, state):
    return torch.cat(
        [
            net.prefix(im, q)
            for im, q in zip(images.split(4), state.split(4), strict=True)
        ]
    )


def prepare():
    import time

    from .assets import sha
    from .dataset import load_groups
    from .protocol import OUT, ROOT

    torch.set_num_threads(2)
    torch.manual_seed(193)
    net = SmolVLA()
    data = load_groups()
    OUT.mkdir(parents=True, exist_ok=True)
    digest = sha(ROOT / "expert.zip")
    start = time.time()
    print("Frozen parameters", sum(p.numel() for p in net.parameters()), flush=True)
    for split, (images, state, y) in data["groups"].items():
        prefix = cached_prefix(net, images, state)
        print(split, prefix.shape, round(time.time() - start, 2), flush=True)
        if split != "train":
            torch.save((digest, prefix), OUT / "valid-prefix.pt")
            continue
        records = []
        # Stratify noise times so the clean and noisy ends both have supervision.
        for i in range(12):
            t = (i + torch.rand(len(y))) / 12
            noise = torch.randn(len(y), 4, 32)
            a = F.pad(y, (0, 25))
            x = torch.lerp(a, noise, t[:, None, None])
            hidden, velocity = net.expert(prefix, x, t)
            records.append((hidden, velocity, x, t, noise - a))
            print(
                "Flow samples",
                (i + 1) * len(y),
                round(time.time() - start, 2),
                flush=True,
            )
        torch.save(
            (digest, tuple(torch.cat(v) for v in zip(*records, strict=True))),
            OUT / "flow-cache.pt",
        )


if __name__ == "__main__":
    prepare()
