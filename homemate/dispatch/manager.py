"""Use one Llama 3.2 instance for navigation and a closed two-token grasp selector."""

from __future__ import annotations

import math
from time import perf_counter

import numpy as np

from ..imitation.supervisor import LlamaSupervisor
from .scenes import GOALS, REQUESTS

LETTERS = {"diffusion": "A", "smolvla": "B"}
PREFIX = """<|begin_of_text|><|start_header_id|>system<|end_header_id|>

Choose ONE robot grasp skill to deliver a white mug. Reply A or B.
A = Diffusion Policy. Fast for familiar clear views.
B = SmolVLA. Slower, less sensitive to RGB changes. Prefer this for challenging visuals or delicate handling.
Choose for the request and live scene evidence. Never compromise safety.<|eot_id|><|start_header_id|>user<|end_header_id|>

"""
SUFFIX = """<|eot_id|><|start_header_id|>assistant<|end_header_id|>

"""


def observe(frame, rgb):
    if (
        not frame["ok"]
        or not frame["pose"]
        or frame["view"] not in {"front_rgb", "review_rgb"}
        or not frame["instances"]
        or rgb.shape != (448, 448, 3)
        or rgb.dtype != np.uint8
    ):
        raise ValueError("unverified_view")
    x, y, a = frame["odom"]
    u, v = frame["pose"]["xy"]
    lateral = 1000 * (-math.sin(a) * (u - x) + math.cos(a) * (v - y))
    if not math.isfinite(lateral):
        raise ValueError("invalid_lateral")
    # Subsample the camera, never access MuJoCo, layout IDs, or either policy's output.
    gray = rgb[::4, ::4].mean(2)
    return {
        "brightness": round(float(gray.mean()), 1),
        "contrast": round(float(gray.std()), 1),
        "instances": len(frame["instances"]),
        "view": frame["view"],
        "lateral_mm": round(lateral, 1),
    }


def prompt(goal, obs):
    task = next((REQUESTS[k] for k, g in GOALS.items() if g == goal), None)
    if task is None:
        raise ValueError("unsupported_request")
    light = (
        "dark"
        if obs["brightness"] < 105
        else "uneven light"
        if obs["contrast"] > 65
        else "daylight"
    )
    objects = {1: "one object", 2: "two objects", 3: "three objects"}.get(
        obs["instances"], "crowded objects"
    )
    view = "direct view" if obs["view"] == "front_rgb" else "second view"
    position = "off center" if abs(obs["lateral_mm"]) > 18 else "centered"
    return f"Request: {task}\nScene: {light}, {objects}, {view}, {position}."


def select(scores):
    if set(scores) != set(LETTERS) or not all(
        math.isfinite(s) for s in scores.values()
    ):
        raise ValueError("invalid_skill_scores")
    if len(set(scores.values())) != 2:
        raise ValueError("ambiguous_skill")
    return max(scores, key=scores.get)


class Manager(LlamaSupervisor):
    instructions = PREFIX
    letters = LETTERS

    def __init__(self):
        super().__init__(threads=1)
        self.navigation = {}
        self.prefix = self._encode(self.instructions)

    def _encode(self, string):
        return self.engine.tokenize(string.encode(), add_bos=False, special=True)

    def choose(self, goal, context, actions):
        # Identical navigation inputs repeat across the benchmark. Grasp choices are never memoized.
        key = goal, context, tuple(actions.items())
        self.nav_hit = key in self.navigation
        if not self.nav_hit:
            self.navigation[key] = super().choose(goal, context, actions)
        return self.navigation[key]

    def score(self, content):
        engine = self.engine
        tokens = self._encode(self.instructions + content + SUFFIX)
        n = len(self.prefix)
        if len(tokens) >= engine.n_ctx() or tokens[:n] != self.prefix:
            raise ValueError("invalid_skill_prompt")
        reuse = engine.n_tokens >= n and np.array_equal(
            engine.input_ids[:n], self.prefix
        )
        if reuse:
            engine.n_tokens = n
        else:
            engine.reset()
            engine.eval(self.prefix)
        engine.eval(tokens[n:])
        logits = np.ctypeslib.as_array(
            engine._ctx.get_logits(), shape=(engine.n_vocab(),)
        )
        scores = {
            key: round(float(logits[self.tokens[letter]]), 6)
            for key, letter in self.letters.items()
        }
        return scores, bool(reuse), len(tokens) - n


def dispatch(mode, manager, goal, frame, rgb):
    if mode in LETTERS:
        return {"selected": mode, "route_ms": 0.0, "scan": frame["scan"]}
    if mode != "auto":
        raise ValueError("unknown_policy")
    start = perf_counter()
    evidence = observe(frame, rgb)
    content = prompt(goal, evidence)
    scores, reuse, n = manager.score(content)
    selected = select(scores)
    return {
        "selected": selected,
        "route_ms": 1000 * (perf_counter() - start),
        "scan": frame["scan"],
        "evidence": evidence,
        "content": content,
        "scores": scores,
        "prefix_hit": reuse,
        "dynamic_tokens": n,
    }
