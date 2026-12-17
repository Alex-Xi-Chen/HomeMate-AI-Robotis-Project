"""Train both classifiers, select checkpoints only on validation, then test once."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from .pointnet import PointNet2, load_model


@torch.inference_mode()
def evaluate(model, x, y):
    model.eval()
    logits = torch.cat([model(batch) for batch in x.split(24)])
    pred = logits.argmax(1)
    return {
        "accuracy": (pred == y).float().mean().item(),
        "loss": F.cross_entropy(logits, y).item(),
        "confusion": torch.bincount(y * 3 + pred, minlength=9).reshape(3, 3).tolist(),
    }


def train(data, out, variant, epochs, seed):
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    with np.load(data, allow_pickle=False) as ds:
        sets = [
            (
                torch.from_numpy(ds["xyz"][ds["split"] == i]),
                torch.from_numpy(ds["label"][ds["split"] == i]),
            )
            for i in range(3)
        ]
    model = PointNet2(variant)
    opt = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.0001)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs, eta_min=0.00015)
    out.mkdir(parents=True, exist_ok=True)
    weights = out / f"{variant}.npz"
    log = {
        "variant": variant,
        "labels": ["mug", "apple", "can"],
        "parameters": sum(p.numel() for p in model.parameters()),
        "counts": [len(x) for x, y in sets],
        "seed": seed,
        "torch": torch.__version__,
        "data_sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
        "epochs": [],
    }
    best = (-1.0, -float("inf"))
    x, y = sets[0]
    for epoch in range(1, epochs + 1):
        start = time.perf_counter()
        model.train()
        correct, total_loss = 0, 0.0
        for idx in torch.randperm(len(x)).split(24):
            batch = x[idx] + torch.randn_like(x[idx]) * 0.00045
            opt.zero_grad(set_to_none=True)
            logits = model(batch)
            loss = F.cross_entropy(logits, y[idx])
            loss.backward()
            opt.step()
            correct += int((logits.detach().argmax(1) == y[idx]).sum())
            total_loss += float(loss.detach()) * len(idx)
        val = evaluate(model, *sets[1])
        row = {
            "epoch": epoch,
            "lr": opt.param_groups[0]["lr"],
            "train_accuracy": correct / len(x),
            "train_loss": total_loss / len(x),
            "val_accuracy": val["accuracy"],
            "val_loss": val["loss"],
            "seconds": time.perf_counter() - start,
        }
        if (val["accuracy"], -val["loss"]) > best:
            best = (val["accuracy"], -val["loss"])
            log["selected_epoch"] = epoch
            np.savez_compressed(
                weights, **{k: v.cpu().numpy() for k, v in model.state_dict().items()}
            )
        scheduler.step()
        log["epochs"].append(row)
        print(
            variant,
            epoch,
            "train",
            round(correct / len(x), 3),
            "val",
            round(val["accuracy"], 3),
            "sec",
            round(row["seconds"], 2),
            flush=True,
        )
    log["test"] = evaluate(load_model(variant, out), *sets[2])
    log["weights_sha256"] = hashlib.sha256(weights.read_bytes()).hexdigest()
    (out / f"{variant}.json").write_text(json.dumps(log, indent=2) + "\n")
    print(variant, log["test"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("runs/rgbd/visible.npz"))
    p.add_argument("--out", type=Path, default=Path("runs/rgbd/models"))
    p.add_argument("--epochs", type=int, default=24)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--variant", choices=["msg", "ssg", "both"], default="both")
    args = p.parse_args()
    for v in ("msg", "ssg") if args.variant == "both" else [args.variant]:
        train(args.data, args.out, v, args.epochs, args.seed)
