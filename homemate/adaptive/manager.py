"""Select by semantics. Neither an ordered list nor a model ID enters Llama."""

from __future__ import annotations

import math
from time import perf_counter
from typing import ClassVar

from ..dispatch.manager import LETTERS, Manager, observe, select
from ..dispatch.manager import dispatch as fixed
from ..dispatch.scenes import GOALS

INSTRUCTIONS = """<|begin_of_text|><|start_header_id|>system<|end_header_id|>

Does picking this cup need extra care? If the order is fragile or the scene is crowded answer Yes, otherwise No.<|eot_id|><|start_header_id|>user<|end_header_id|>

"""
ANSWERS = {"diffusion": "No", "smolvla": "Yes"}


def compact(goal, evidence):
    if goal not in GOALS.values():
        raise ValueError("unsupported_request")
    priority = "Urgent" if goal == GOALS["express"] else "Fragile"
    light = (
        "dark"
        if evidence["brightness"] < 105
        else "uneven"
        if evidence["contrast"] > 65
        else "bright"
    )
    objects = {1: "single", 2: "pair"}.get(evidence["instances"], "crowded")
    view = "direct" if evidence["view"] == "front_rgb" else "review"
    position = "offset" if abs(evidence["lateral_mm"]) > 18 else "center"
    return f"{light} {objects} {view} {position}. {priority}"


class SemanticManager(Manager):
    instructions = INSTRUCTIONS
    letters: ClassVar[dict[str, str]] = ANSWERS

    def __init__(self):
        super().__init__()
        for word in self.letters.values():
            ids = self._encode(word)
            if len(ids) != 1:
                self.close()
                raise ValueError("invalid_answer_token")
            self.tokens[word] = ids[0]


# Fixed preference for the less expensive expert when the semantic vote is weak.
# This prior is independent of the request, candidate order and scene.
EXTRA_COST = math.log(2)


def adjusted(logits):
    select(logits)  # Validate identities, finite scores and raw ties before any bias.
    return {"diffusion": logits["diffusion"], "smolvla": logits["smolvla"] - EXTRA_COST}


def dispatch(mode, manager, goal, frame, rgb, *, candidates=tuple(LETTERS)):
    if mode != "auto":
        return fixed(mode, manager, goal, frame, rgb)
    start = perf_counter()
    if len(candidates) != 2 or set(candidates) != set(ANSWERS):
        raise ValueError("unknown_candidates")
    evidence = observe(frame, rgb)
    content = compact(goal, evidence)
    raw, hit, n = manager.score(content)
    scores = adjusted(raw)
    # Bind by persistent skill ID, never by the index at registration.
    ordered = {name: scores[name] for name in candidates}
    chosen = select(ordered)
    return {
        "selected": chosen,
        "route_ms": 1000 * (perf_counter() - start),
        "scan": frame["scan"],
        "logits": raw,
        "candidates": list(candidates),
        "answer": ANSWERS[chosen],
        "evidence": evidence,
        "content": content,
        "scores": ordered,
        "prefix_hit": hit,
        "dynamic_tokens": n,
    }
