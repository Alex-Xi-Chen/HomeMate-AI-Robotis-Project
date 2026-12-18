"""Train one action policy at a time. Test scenarios are never loaded here."""

from __future__ import annotations

import argparse
import copy
import json
import time

import torch
from safetensors.torch import save_file
from torch.nn import functional as F

from .assets import sha
from .dataset import load_groups
from .learning import model_for, resize
from .protocol import OUT, ROOT

SEED = 48271
STEPS = 1800


def metrics(pred, target, scale):
    delta = (pred - target) * scale
    return {
        "normalized_mse": float(F.mse_loss(pred, target)),
        "joint_mae_mrad": 1000 * float(delta[:, :, :6].abs().mean()),
        "joint_p95_mrad": 1000 * float(torch.quantile(delta[:, :, :6].abs(), 0.95)),
        "gap_mae_mm": float(delta[:, 1:, 6].abs().mean()),
        "joint_max_mrad": 1000 * float(delta[:, :, :6].abs().max()),
    }


def train(name):
    torch.set_num_threads(1)
    data = load_groups()
    train_rgb, state, y = data["groups"]["train"]
    val_rgb, val_state, val_y = data["groups"]["valid"]
    if name == "smolvla":
        from .smol import SmolVLA

        net = SmolVLA()
        train_hash, cache = torch.load(OUT / "flow-cache.pt", weights_only=True)
        val_hash, valid = torch.load(OUT / "valid-prefix.pt", weights_only=True)
        if (
            not (train_hash == val_hash == sha(ROOT / "expert.zip"))
            or len(cache[0]) != 12 * len(y)
            or len(valid) != len(val_y)
        ):
            raise ValueError("regenerate cached features")
    else:
        train_rgb = resize(train_rgb)
        val_rgb = resize(val_rgb)
    torch.manual_seed(SEED)
    model = model_for(name)
    ema = copy.deepcopy(model).eval().requires_grad_(False)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.0001)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, STEPS, eta_min=0.00008
    )
    train_start = time.perf_counter()
    folder = ROOT / "weights"
    folder.mkdir(parents=True, exist_ok=True)
    curve = []
    best = float("inf")
    last = []
    for step in range(1, STEPS + 1):
        optimizer.zero_grad(set_to_none=True)
        if name == "smolvla":
            ix = torch.randint(len(cache[0]), (48,))
            hidden, base, x, t, u = (v[ix] for v in cache)
            velocity = model(hidden, base, x, t, state[ix % len(y)])
            loss = ((velocity - u[:, :, :7]) * t[:, None, None]).square().mean()
        else:
            ix = torch.randint(len(y), (24,))
            loss = model.train_loss(train_rgb[ix], state[ix], y[ix])
        if not torch.isfinite(loss):
            raise ValueError("non-finite loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        schedule.step()
        last.append(float(loss.detach()))
        with torch.no_grad():
            for avg, raw in zip(ema.parameters(), model.parameters(), strict=True):
                avg.lerp_(raw, 0.03)
            if step % 150:
                continue
            pred = (
                ema.sample(net, valid, val_state)
                if name == "smolvla"
                else ema.sample(val_rgb, val_state)
            )
            item = {
                "step": step,
                "train_loss": sum(last) / len(last),
                **metrics(pred, val_y, data["scale"]),
            }
            print(
                name,
                step,
                *(
                    round(item[k], 5)
                    for k in (
                        "train_loss",
                        "normalized_mse",
                        "joint_mae_mrad",
                        "gap_mae_mm",
                    )
                ),
                flush=True,
            )
            curve.append(item)
            last = []
            if item["normalized_mse"] < best:
                best = item["normalized_mse"]
                selected = step
                selected_pred = pred.clone()
                save_file(
                    {
                        **ema.state_dict(),
                        "center": data["center"],
                        "scale": data["scale"],
                    },
                    folder / (name + ".safetensors"),
                )
    log = {
        "name": name,
        "seed": SEED,
        "demo_sha256": sha(ROOT / "expert.zip"),
        "splits": data["ids"],
        "steps": STEPS,
        "weight_sha256": sha(folder / (name + ".safetensors")),
        "trained": sum(p.numel() for p in model.parameters()),
        "seconds": time.perf_counter() - train_start,
        "curve": curve,
        "selected": selected,
        "predicted": (selected_pred * data["scale"] + data["center"]).tolist(),
    }
    (ROOT / (name + ".json")).write_text(
        json.dumps(log, allow_nan=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("smolvla", "diffusion"))
    train(parser.parse_args().name)
