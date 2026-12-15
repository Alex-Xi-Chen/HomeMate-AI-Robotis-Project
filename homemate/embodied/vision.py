"""Match an RGB frame against text descriptions using CLIP ViT-B/32 on CPU."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .fetch import DEFAULT_DIR, ensure_model

PROMPTS = {
    "mug": "a white coffee mug with a handle on a wooden countertop",
    "apple": "a red apple on a wooden countertop",
    "empty": "an empty wooden countertop with nothing on it",
}
MIN_MUG_SCORE = 0.80


def preprocess(rgb: np.ndarray) -> np.ndarray:
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8 or not rgb.size:
        raise ValueError("Expected an RGB8 camera frame")
    if not np.any(rgb != rgb[0, 0]):
        raise ValueError("No signal from RGB camera")
    square = ImageOps.fit(Image.fromarray(rgb), (224, 224), method=Image.Resampling.BICUBIC)
    pixels = np.asarray(square, dtype=np.float32) / 255.0
    pixels -= np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
    pixels /= np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
    return pixels.transpose(2, 0, 1)[None, ...]


def decide(logits: np.ndarray) -> dict:
    if logits.shape != (len(PROMPTS),) or not np.isfinite(logits).all():
        raise ValueError("Invalid CLIP output")
    weights = np.exp(logits - logits.max())
    scores = dict(zip(PROMPTS, (weights / weights.sum()).tolist(), strict=True))
    label = max(scores, key=scores.get)
    return {
        "ok": label == "mug" and scores["mug"] >= MIN_MUG_SCORE,
        "label": label,
        "scores": scores,
        "threshold": MIN_MUG_SCORE,
    }


class CupVerifier:
    """The verifier only receives pixels. Relative scores are not calibrated probabilities."""

    def __init__(self, directory: Path = DEFAULT_DIR):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ensure_model(directory)
        ort.disable_telemetry_events()
        tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        tokenizer.enable_padding(pad_id=49407, pad_token="<|endoftext|>")
        tokens = tokenizer.encode_batch(list(PROMPTS.values()))
        self.text = {
            "input_ids": np.asarray([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": np.asarray([t.attention_mask for t in tokens], dtype=np.int64),
        }
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(directory / "model_quantized.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def __call__(self, rgb: np.ndarray) -> dict:
        inputs = {**self.text, "pixel_values": preprocess(rgb)}
        (logits,) = self.session.run(["logits_per_image"], inputs)
        return decide(logits[0])
