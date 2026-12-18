"""Offline diagnostic on validation layouts, keeping measured geometry fixed."""

from __future__ import annotations

import json

import numpy as np
import torch

from ..rgbd.audit import require
from .dataset import load_groups
from .learning import Picker, resize
from .protocol import ROOT
from .train import metrics


@torch.inference_mode()
def probe():
    torch.set_num_threads(1)
    data = load_groups()
    images, state, target = data["groups"]["valid"]
    scores = {"ids": data["ids"]["valid"]}
    for policy in ("diffusion", "smolvla"):
        pick = Picker(policy)
        log = json.loads((ROOT / (policy + ".json")).read_text())
        results = {}
        for name, x in (("matched", images), ("shifted", images.roll(1, 0))):
            if policy == "smolvla":
                from .smol import cached_prefix

                net = pick.backbone
                pred = pick.model.sample(net, cached_prefix(net, x, state), state)
            else:
                pred = pick.model.sample(resize(x), state)
            results[name] = metrics(pred, target, pick.scale)
            if name == "matched":
                original = pred
                require(
                    np.allclose(
                        (pred * pick.scale + pick.center).numpy(),
                        log["predicted"],
                        rtol=1e-6,
                        atol=1e-5,
                    ),
                    "validation mismatch",
                )
            else:
                results["change"] = metrics(pred, original, pick.scale)
        scores[policy] = results
        print(policy, results, flush=True)
    (ROOT / "sensitivity.json").write_text(
        json.dumps(scores, allow_nan=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    probe()
