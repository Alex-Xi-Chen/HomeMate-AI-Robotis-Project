"""Compile only the raw Yes/No logits for the entire bounded prompt grammar."""

from __future__ import annotations

import argparse
import json
import math
from itertools import product
from time import perf_counter

from ..adaptive.manager import INSTRUCTIONS, SemanticManager
from ..dispatch.manager import SUFFIX
from ..imitation.assets import FILES
from ..rgbd.audit import require
from . import ROOT

PROMPTS = {
    "care": INSTRUCTIONS,
    "quick": INSTRUCTIONS.replace(
        "Does picking this cup need extra care?",
        "Can this cup be picked quickly without extra care?",
    ).replace("answer Yes, otherwise No.", "answer No, otherwise Yes."),
}
BANK = ROOT / "logits.json"


def grammar():
    for light, items, view, pos, task in product(
        ("bright", "dark", "uneven"),
        ("single", "pair", "crowded"),
        ("direct", "review"),
        ("center", "offset"),
        ("Urgent", "Fragile"),
    ):
        yield f"{light} {items} {view} {pos}. {task}"


def meta():
    return {
        "model_sha256": FILES["llama.gguf"][1],
        "prompts": PROMPTS,
        "suffix": SUFFIX,
    }


def verify(data):
    require(
        data["spec"] == meta() and set(data["rows"]) == set(grammar()),
        "stale semantic bank",
    )
    for entry in data["rows"].values():
        require(set(entry) == set(PROMPTS), "unpaired question")
        for pair in entry.values():
            require(
                set(pair) == {"Yes", "No"}
                and all(math.isfinite(v) for v in pair.values()),
                "invalid logits",
            )
    return data["rows"]


def difference(logits):
    return logits["Yes"] - logits["No"]


def margin(entry):
    return (difference(entry["care"]) - difference(entry["quick"])) / 2


def score(manager, content):
    raw, _, _ = manager.score(content)
    return {"Yes": raw["smolvla"], "No": raw["diffusion"]}


def build(check):
    start = perf_counter()
    data = {"spec": meta(), "rows": {s: {} for s in grammar()}}
    net = SemanticManager()
    try:
        for key, prompt in PROMPTS.items():
            net.instructions = prompt
            net.prefix = net._encode(prompt)
            for i, (content, entry) in enumerate(data["rows"].items()):
                entry[key] = score(net, content)
                if (i + 1) % 6 == 0:
                    print(
                        "scored",
                        key,
                        i + 1,
                        round(perf_counter() - start, 2),
                        flush=True,
                    )
    finally:
        net.close()
    data["build_s"] = round(perf_counter() - start, 4)
    rows = verify(data)
    if check:
        old = verify(json.loads(BANK.read_text()))
        require(
            all(
                abs(old[k][q][a] - v) < 0.005
                for k, r in rows.items()
                for q, p in r.items()
                for a, v in p.items()
            ),
            "Llama scores changed",
        )
    else:
        BANK.parent.mkdir(parents=True, exist_ok=True)
        BANK.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(parser.parse_args().check)
