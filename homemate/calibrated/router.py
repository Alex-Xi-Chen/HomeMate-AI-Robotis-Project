"""Stable skill identities, counterbalanced Llama replies and a fitted decision boundary."""

from __future__ import annotations

import json
from time import perf_counter

from ..adaptive.manager import SemanticManager, compact
from ..dispatch.manager import LETTERS, observe
from ..dispatch.manager import dispatch as fixed
from ..imitation.assets import sha
from ..rgbd.audit import require
from .bank import BANK, PROMPTS, margin, score, verify
from .fit import MODEL, fit, predict


class Calibration:
    """Read-only score features. No examples or final skill choices in the runtime map."""

    def __init__(self):
        data = json.loads(MODEL.read_text())
        require(sha(BANK) == data["sources"][str(BANK)], "changed score bank")
        self.bank = verify(json.loads(BANK.read_text()))
        require(
            data["model"] == fit(data["rows"])
            and all(
                margin(self.bank[r["content"]]) == r["margin"] for r in data["rows"]
            ),
            "changed calibration",
        )
        self.cut = data["model"]["cut"]


class CalibratedManager(SemanticManager):
    # Llama still handles the navigation supervisor. The bounded skill grammar
    # can use raw precomputed logits or two genuine online evaluations.
    live = False

    def __init__(self):
        self.calibration = Calibration()
        super().__init__()


class OnlineManager(CalibratedManager):
    live = True


def online(manager, content):
    entry = {}
    old = manager.instructions, manager.prefix
    try:
        for key, prompt in PROMPTS.items():
            manager.instructions = prompt
            manager.prefix = manager._encode(prompt)
            entry[key] = score(manager, content)
    finally:
        manager.instructions, manager.prefix = old
    return entry


def choose(entry, cut, candidates):
    if len(candidates) != len(LETTERS) or set(candidates) != set(LETTERS):
        raise ValueError("unknown_candidates")
    x = margin(entry)
    chosen = predict(x, cut)
    values = {"diffusion": cut, "smolvla": x}
    return {
        "selected": chosen,
        "margin": x,
        "cut": cut,
        "scores": {k: values[k] for k in candidates},
    }


def dispatch(mode, manager, goal, frame, rgb, *, candidates=tuple(LETTERS)):
    if mode != "auto":
        return fixed(mode, manager, goal, frame, rgb)
    start = perf_counter()
    evidence = observe(frame, rgb)
    content = compact(goal, evidence)
    cal = manager.calibration
    if content not in cal.bank:
        raise ValueError("unregistered_prompt")
    entry = online(manager, content) if manager.live else cal.bank[content]
    result = choose(entry, cal.cut, candidates)
    return {
        **result,
        "evidence": evidence,
        "content": content,
        "scan": frame["scan"],
        "candidates": list(candidates),
        "logits": entry,
        "source": "live" if manager.live else "compiled",
        "route_ms": 1000 * (perf_counter() - start),
    }
