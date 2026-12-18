"""Local, action-constrained Qwen policy for the ReAct tool loop."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from ..embodied.fetch import verified

DEFAULT_DIR = Path("runs/qwen")
REVISION = "22942cb7d7ba4cc81bb4673549ca4d4614469b5e"
SOURCE = (
    "https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct/resolve/" + REVISION
)
FILES = {
    "tokenizer.json": "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
    "onnx/model_int8.onnx": "41834041ab1b29eff9fc592f1a29a1844133aea35832ea9fa91682be13016100",
}


def ensure(directory, download=False):
    import shutil
    import tempfile
    import urllib.request

    for file, digest in FILES.items():
        path = directory / Path(file).name
        if verified(path, digest):
            continue
        if not download:
            raise ValueError(
                "Missing or corrupt Qwen file. Run python -m homemate.autonomy.qwen"
            )
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            incoming = Path(temp) / path.name
            with (
                urllib.request.urlopen(SOURCE + "/" + file, timeout=180) as resp,
                incoming.open("wb") as out,
            ):
                shutil.copyfileobj(resp, out)
            if not verified(incoming, digest):
                raise ValueError(f"Qwen checksum mismatch: {file}")
            incoming.replace(path)


class Qwen:
    """Score one next-action token, with the tool names bound outside the model."""

    name = "Qwen2.5-0.5B-Instruct/ONNX-int8"

    def __init__(self, directory=DEFAULT_DIR, *, threads=3):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ensure(directory)
        ort.disable_telemetry_events()
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.session = ort.InferenceSession(
            str(directory / "model_int8.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )
        self.blank = {
            f.name: np.empty((1, 2, 0, 64), dtype=np.float32)
            for f in self.session.get_inputs()
            if f.name.startswith("past_key_values.")
        }

    def choose(self, goal, context, actions):
        letters = "ABCDEFGH"[: len(actions)]
        choices = "\n".join(
            f"{letter}. {description}"
            for letter, description in zip(letters, actions.values(), strict=True)
        )
        prompt = (
            "<|im_start|>system\nYou select the next tool for a mobile robot. "
            "Prefer the nearest unchecked table unless the user specifies an order. "
            "Use new sensor observations. Avoid obstacles. Reply with one letter.<|im_end|>\n"
            f"<|im_start|>user\nTask: {goal}\n{context}\n{choices}\nBest action?<|im_end|>\n"
            "<|im_start|>assistant\n"
        )
        ids = np.asarray(
            [self.tokenizer.encode(prompt, add_special_tokens=False).ids],
            dtype=np.int64,
        )
        inputs = {
            **self.blank,
            "input_ids": ids,
            "attention_mask": np.ones_like(ids),
            "position_ids": np.arange(ids.shape[1], dtype=np.int64)[None, :],
        }
        logits = self.session.run(["logits"], inputs)[0][0, -1]
        scores = {
            action: round(float(logits[self.tokenizer.token_to_id(letter)]), 5)
            for letter, action in zip(letters, actions, strict=True)
        }
        if not np.isfinite(list(scores.values())).all():
            raise ValueError("Non-finite action score")
        return max(scores, key=scores.get), scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    ensure(parser.parse_args().dir, download=True)
