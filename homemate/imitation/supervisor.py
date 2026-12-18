"""A single-token, closed vocabulary Llama 3.2 tool selector. Built with Llama."""

from __future__ import annotations

import math

import numpy as np

from .assets import ensure
from .protocol import MODELS


class LlamaSupervisor:
    name = "Llama-3.2-3B-Instruct/GGUF-Q4_K_M"

    def __init__(self, threads=3):
        from llama_cpp import Llama

        ensure("llama")
        self.engine = Llama(
            model_path=str(MODELS / "llama.gguf"),
            n_ctx=512,
            n_batch=512,
            n_threads=threads,
            n_threads_batch=threads,
            n_gpu_layers=0,
            seed=41,
            verbose=False,
        )
        self.tokens = {}
        for letter in "ABCDEFGH":
            ids = self.engine.tokenize(letter.encode(), add_bos=False)
            if len(ids) != 1:
                raise ValueError("Invalid tool token")
            self.tokens[letter] = ids[0]

    @staticmethod
    def prompt(goal, context, actions):
        if not 1 <= len(actions) <= 8:
            raise ValueError("Invalid option count")
        if any("<|" in s for s in [goal, context, *actions.values()]):
            raise ValueError("Unexpected control token")
        choices = "\n".join(
            f"{letter}. {desc}"
            for letter, desc in zip("ABCDEFGH", actions.values(), strict=False)
        )
        return (
            "<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
            "You select the next tool for a mobile robot. "
            "Prefer the nearest unchecked table unless the user specifies an order. "
            "Use new sensor observations. Avoid obstacles. Reply with one letter.<|eot_id|>"
            "<|start_header_id|>user<|end_header_id|>\n\n"
            f"Task: {goal}\n{context}\n{choices}\nBest action?<|eot_id|>"
            "<|start_header_id|>assistant<|end_header_id|>\n\n"
        )

    def choose(self, goal, context, actions):
        model = self.engine
        tokens = model.tokenize(
            self.prompt(goal, context, actions).encode(), add_bos=False, special=True
        )
        if len(tokens) >= model.n_ctx():
            raise ValueError("Context exceeds the tool budget")
        model.reset()
        model.eval(tokens)
        # llama-cpp-python 0.3.38 retains the last row in the native context.
        logits = np.ctypeslib.as_array(
            model._ctx.get_logits(), shape=(model.n_vocab(),)
        )
        scores = {
            k: round(float(logits[self.tokens[c]]), 5)
            for c, k in zip("ABCDEFGH", actions, strict=False)
        }
        if not all(math.isfinite(v) for v in scores.values()):
            raise ValueError("Invalid action scores")
        return max(scores, key=scores.get), scores

    def close(self):
        self.engine.close()
