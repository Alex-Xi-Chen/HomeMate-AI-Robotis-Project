"""Re-train both heads with matched initialization, minibatches and stopping rule."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from ..cross.features import backbones, sha
from ..cross.protocol import CLASSES
from ..cross.train import BATCH, load_folds
from .model import SIGMA, AlignedFusion, load, save
from .protocol import (
    CONDITIONS,
    EPOCHS,
    FEATURES,
    MODES,
    PAIRS,
    REPORT,
    SEEDS,
    SPLITS,
    VIEWS,
    WEIGHTS,
)


def folds(data, cache):
    sets = load_folds(data, cache)
    with np.load(data, allow_pickle=False) as pairs:
        groups, splits = pairs["group"], pairs["split"]
        matrix = pairs["matrix"]
        if not np.isfinite(matrix).all():
            raise ValueError("Invalid projection")
        for i, (features, labels) in enumerate(sets):
            mask = splits == i
            if len(set(groups[mask])) != SPLITS[i] or len(labels) != SPLITS[
                i
            ] * VIEWS * len(CLASSES) * len(CONDITIONS):
                raise ValueError("Unexpected geometry count")
            features.append(torch.from_numpy(matrix[mask]))
        conditions = pairs["condition"][splits == 2]
    return sets, conditions


@torch.inference_mode()
def predict(net, data):
    inputs, labels = data
    net.eval()
    return torch.cat(
        [
            net([x[i : i + BATCH] for x in inputs])[0]
            for i in range(0, len(labels), BATCH)
        ]
    )


def stats(prob, labels):
    pred = prob.argmax(-1)
    n = len(CLASSES)
    return {
        "n": len(labels),
        "correct": int((pred == labels).sum()),
        "loss": float(F.nll_loss(prob.clamp_min(1e-12).log(), labels)),
        "confusion": torch.bincount(labels * n + pred, minlength=n * n)
        .reshape(n, n)
        .tolist(),
    }


def test_metrics(prob, data, conditions):
    labels = data[1]
    return {
        **stats(prob, labels),
        "conditions": {
            c: stats(prob[conditions == c], labels[conditions == c]) for c in CONDITIONS
        },
    }


def fit(mode, seed, sets, conditions, folder):
    torch.manual_seed(seed)
    generator = torch.Generator().manual_seed(seed)
    net = AlignedFusion(mode)
    (inputs, labels), val, test = sets
    net.fit_normalization(inputs[:4])
    init = hashlib.sha256(
        b"".join(p.detach().numpy().tobytes() for p in net.parameters())
    ).hexdigest()
    path = folder / f"{mode}-{seed}.npz"
    opt = torch.optim.AdamW(net.parameters(), lr=8e-4, weight_decay=0.01)
    decay = torch.optim.lr_scheduler.CosineAnnealingLR(opt, EPOCHS, eta_min=2e-5)
    history = []
    best = (-1, -float("inf"))
    batches = hashlib.sha256()
    for epoch in range(1, EPOCHS + 1):
        net.train()
        start = time.perf_counter()
        hits = total = 0
        for idx in torch.randperm(len(labels), generator=generator).split(BATCH):
            batches.update(idx.numpy().tobytes())
            opt.zero_grad(set_to_none=True)
            logits, _ = net([x[idx] for x in inputs])
            loss = F.cross_entropy(logits, labels[idx], label_smoothing=0.03)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                net.parameters(), 1.0, error_if_nonfinite=True
            )
            opt.step()
            hits += int((logits.detach().argmax(-1) == labels[idx]).sum())
            total += float(loss.detach()) * len(idx)
        metrics = stats(predict(net, val).softmax(-1), val[1])
        history.append(
            {
                "epoch": epoch,
                "train_loss": total / len(labels),
                "train_correct": hits,
                "val_loss": metrics["loss"],
                "val_correct": metrics["correct"],
                "lr": opt.param_groups[0]["lr"],
                "seconds": time.perf_counter() - start,
            }
        )
        key = (metrics["correct"], -metrics["loss"])
        if key > best:
            best = key
            selected = epoch
            save(net, path, seed)
        decay.step()
        print(
            mode,
            seed,
            epoch,
            hits,
            metrics["correct"],
            round(metrics["loss"], 5),
            flush=True,
        )
    prob = predict(load(mode, seed, folder), test).softmax(-1)
    return {
        "mode": mode,
        "seed": seed,
        "init_sha256": init,
        "order_sha256": batches.hexdigest(),
        "parameters": sum(p.numel() for p in net.parameters()),
        "epochs": history,
        "selected_epoch": selected,
        "weights_sha256": sha(path),
        "test": test_metrics(prob, test, conditions),
    }, prob


def train(data=PAIRS, cache=FEATURES, folder=WEIGHTS, report=REPORT):
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    folder.mkdir(exist_ok=True, parents=True)
    report.mkdir(exist_ok=True, parents=True)
    sets, conditions = folds(data, cache)
    results = {
        "classes": CLASSES,
        "torch": torch.__version__,
        "encoders": backbones(),
        "data_sha256": sha(data),
        "counts": [len(y) for _, y in sets],
        "sigma": SIGMA,
        "batch": BATCH,
        "runs": [],
        "ensemble": {},
    }
    probs = {}
    for seed in SEEDS:
        for mode in MODES:
            run, prob = fit(mode, seed, sets, conditions, folder)
            results["runs"].append(run)
            probs[f"{mode}_{seed}"] = prob.numpy()
        for k in ("parameters", "init_sha256", "order_sha256"):
            if results["runs"][-2][k] != results["runs"][-1][k]:
                raise RuntimeError("Unmatched training runs")
    for mode in MODES:
        mean = np.mean([probs[f"{mode}_{s}"] for s in SEEDS], axis=0)
        results["ensemble"][mode] = test_metrics(
            torch.from_numpy(mean), sets[-1], conditions
        )
    np.savez_compressed(report / "predictions.npz", **probs)
    (report / "training.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n"
    )
    print(results["ensemble"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=PAIRS)
    p.add_argument("--features", type=Path, default=FEATURES)
    p.add_argument("--weights", type=Path, default=WEIGHTS)
    p.add_argument("--report", type=Path, default=REPORT)
    a = p.parse_args()
    train(a.data, a.features, a.weights, a.report)
