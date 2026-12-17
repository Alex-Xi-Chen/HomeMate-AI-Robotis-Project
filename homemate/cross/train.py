"""Train only the fusion head. Keep paired colours and repeated views in one fold."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from .features import KEYS, backbones, sha
from .model import CrossFusion, load_model, save_model
from .protocol import CLASSES

ROOT = Path("runs/cross")
SEED = 377
BATCH = 32


def load_folds(data, cache):
    with np.load(data, allow_pickle=False) as ds:
        labels = ds["label"]
        splits = ds["split"]
        groups = ds["group"]
    if set(splits) != {0, 1, 2} or any(
        len(set(splits[groups == k])) != 1 for k in set(groups)
    ):
        raise ValueError("Geometry crossed splits")
    with np.load(cache, allow_pickle=False) as ds:
        if str(ds["data_sha"]) != sha(data) or any(
            str(ds[k]) != h for k, h in backbones().items()
        ):
            raise ValueError("Regenerate the frozen feature cache")
        inputs = [torch.from_numpy(ds[k]) for k in KEYS]
    if any(len(t) != len(labels) or not torch.isfinite(t).all() for t in inputs):
        raise ValueError("Invalid feature cache")
    return [
        ([t[splits == k] for t in inputs], torch.from_numpy(labels[splits == k]))
        for k in range(3)
    ]


@torch.inference_mode()
def evaluate(model, data, *, blank=None, bypass=False):
    model.eval()
    features, labels = data
    if blank is not None:
        features = [
            p.mu.expand_as(x) if i // 2 == blank else x
            for i, (p, x) in enumerate(zip(model.embed, features, strict=True))
        ]
    scores = torch.cat(
        [
            model([x[i : i + BATCH] for x in features], bypass=bypass)[0]
            for i in range(0, len(labels), BATCH)
        ]
    )
    pred = scores.argmax(-1)
    n = len(CLASSES)
    return {
        "correct": int((pred == labels).sum()),
        "n": len(labels),
        "loss": F.cross_entropy(scores, labels).item(),
        "confusion": torch.bincount(labels * n + pred, minlength=n * n)
        .reshape(n, n)
        .tolist(),
    }


def train(data, cache, out, epochs, seed):
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    out.mkdir(exist_ok=True, parents=True)
    train_set, val, test = load_folds(data, cache)
    features, labels = train_set
    net = CrossFusion()
    net.fit_normalization(features)
    optimizer = torch.optim.AdamW(net.parameters(), lr=8e-4, weight_decay=0.01)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, epochs, eta_min=2e-5
    )
    history = []
    log = {
        "classes": CLASSES,
        "torch": torch.__version__,
        "encoders": backbones(),
        "data_sha256": sha(data),
        "counts": [len(y) for _, y in (train_set, val, test)],
        "parameters": sum(p.numel() for p in net.parameters()),
        "seed": seed,
        "batch": BATCH,
        "epochs": history,
    }
    best = (-1, -float("inf"))
    path = out / "attention.npz"
    for epoch in range(1, epochs + 1):
        net.train()
        start = time.perf_counter()
        total = hits = 0
        for idx in torch.randperm(len(labels)).split(BATCH):
            optimizer.zero_grad(set_to_none=True)
            logits, _ = net([x[idx] for x in features])
            loss = F.cross_entropy(logits, labels[idx], label_smoothing=0.03)
            if not torch.isfinite(loss):
                raise ValueError("Invalid training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                net.parameters(), 1.0, error_if_nonfinite=True
            )
            optimizer.step()
            hits += int((logits.detach().argmax(-1) == labels[idx]).sum())
            total += float(loss.detach()) * len(idx)
        check = evaluate(net, val)
        row = {
            "epoch": epoch,
            "lr": optimizer.param_groups[0]["lr"],
            "train_correct": hits,
            "val_correct": check["correct"],
            "train_loss": total / len(labels),
            "val_loss": check["loss"],
            "seconds": time.perf_counter() - start,
        }
        history.append(row)
        key = (check["correct"], -check["loss"])
        if key > best:
            best = key
            log["selected_epoch"] = epoch
            save_model(path, net)
        scheduler.step()
        print(epoch, hits, check["correct"], round(check["loss"], 5), flush=True)
    saved = load_model(path)
    log.update(
        weights_sha256=sha(path),
        test=evaluate(saved, test),
        diagnostics={
            "without_rgb": evaluate(saved, test, blank=0),
            "without_xyz": evaluate(saved, test, blank=1),
            "bypass_attention": evaluate(saved, test, bypass=True),
        },
    )
    (out / "training.json").write_text(json.dumps(log, indent=2) + "\n")
    print(log["test"], log["diagnostics"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "pairs.npz")
    p.add_argument("--cache", type=Path, default=ROOT / "features.npz")
    p.add_argument("--out", type=Path, default=ROOT / "trained")
    p.add_argument("--epochs", type=int, default=24)
    p.add_argument("--seed", type=int, default=SEED)
    args = p.parse_args()
    train(args.data, args.cache, args.out, args.epochs, args.seed)
