"""Recompute vision, decisions, route feasibility and learned actions from the archives."""

from __future__ import annotations

import json
from zipfile import ZipFile

import numpy as np

from ..autonomy.qwen import Qwen
from ..rgbd.audit import require
from ..team.audit import replay
from ..team.inputs import check_frame
from ..team.perception import Sensors
from .archive import GROUPS, pick_input, records
from .data import examples
from .protocol import COUNTS, ROOT, SEEDS, tests
from .report import checked_widths
from .supervisor import LlamaSupervisor


class Cached:
    def __init__(self, model):
        self.model = model
        self.cache = {}

    def choose(self, goal, context, options):
        key = (goal, context, tuple(options.items()))
        if key not in self.cache:
            self.cache[key] = self.model.choose(goal, context, options)
        return self.cache[key]


def recheck():
    import torch

    from .learning import Picker

    torch.set_num_threads(1)
    detector = Sensors()
    for split in SEEDS:
        n = sum(1 for _ in examples(split, detector=detector))
        print(split, COUNTS[split], "images checked", n, "held", flush=True)
    agents = {
        "llama": Cached(LlamaSupervisor(threads=1)),
        "qwen": Cached(Qwen(threads=1)),
    }
    models = {arm: Picker(arm) for arm in ("smolvla", "diffusion")}
    try:
        for g in GROUPS:
            head, arm = g.split("-")
            nf = na = nr = 0
            with ZipFile(ROOT / (g + ".zip")) as z:
                for name in tests():
                    r, rows, plans = records(z, name)
                    gaps = checked_widths(r, rows, plans, arm)
                    facts = json.loads(z.read(name + "/world.json"))["facts"]
                    replay(
                        r, rows, facts, agents[head], native=True, predicted_gaps=gaps
                    )
                    nr += len(r["routes"])
                    for i, frame in enumerate(r["perception"], 1):
                        check_frame(z, f"{name}-{i}", frame, detector)
                        nf += 1
                    if arm == "moveit":
                        continue
                    for call in r["team"]["inferences"]:
                        pred = models[arm].predict(*pick_input(z, name, r, call))
                        require(
                            np.allclose(call["prediction"], pred, atol=1e-5, rtol=1e-6),
                            "action replay",
                        )
                        na += 1
            print(g, nf, "images", nr, "routes", na, "chunks", flush=True)
        for name, m in agents.items():
            print(name, "unique prompts", len(m.cache))
    finally:
        agents["llama"].model.close()


if __name__ == "__main__":
    recheck()
