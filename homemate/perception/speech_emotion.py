"""Speech-emotion perception — classifies recorded voice audio instead of a
webcam frame.

Unlike ``DeepFaceEmotionDetector`` (which samples a live camera stream on
its own clock), speech has no continuous signal to poll: there is only
audio when the owner is actually talking. So ``poll()`` here is passive —
it just returns whatever the last ``analyze()`` call produced — and the
caller (the voice-input handler in ``main.py``) is responsible for calling
``analyze()`` with the same audio buffer it already captured for
speech-to-text, right after a recording finishes.

Model is imported lazily (``transformers`` + ``torch``) so the rest of the
project keeps working without them installed, matching the DeepFace path.
"""

from __future__ import annotations

from typing import Any, Optional

from ..config import EMOTIONS
from .emotion import EmotionReading

DEFAULT_MODEL = "superb/wav2vec2-base-superb-er"

# ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition (the previous
# default) was trained with a custom classification head whose parameter
# names (classifier.dense.*, classifier.output.*) don't match the standard
# Wav2Vec2ForSequenceClassification the transformers pipeline loads it as —
# the head comes back MISSING/randomly initialized, so its predictions are
# noise. superb/wav2vec2-base-superb-er is the SUPERB benchmark's official
# IEMOCAP-finetuned model, saved in the standard architecture, so it loads
# with no missing/unexpected keys. Trade-off: only 4 classes (no
# disgust/fearful/surprised/calm), so we can never predict "surprised" from
# speech alone. No open SER model outputs "tired" either, so — same trick as
# the DeepFace path — synthesize it from low-energy cues (neutral/sad blend,
# low happy).
_SER_TO_OURS = {
    "ang": "angry",
    "hap": "happy",
    "neu": "neutral",
    "sad": "sad",
}


def remap_ser_scores(raw: dict[str, float]) -> dict[str, float]:
    """Map raw SER label -> score onto our ``EMOTIONS`` vocabulary.

    Pure function (no model calls) so it is unit-testable without torch
    installed.
    """
    mapped: dict[str, float] = {e: 0.0 for e in EMOTIONS}
    for src, val in raw.items():
        tgt = _SER_TO_OURS.get(src.lower())
        if tgt is not None:
            mapped[tgt] += val
    mapped["tired"] = min(1.0, 0.5 * mapped["neutral"] + 0.5 * mapped["sad"]) * \
                      max(0.0, 1.0 - mapped["happy"])
    total = sum(mapped.values()) or 1.0
    return {k: v / total for k, v in mapped.items()}


class SpeechEmotionDetector:
    """Classifies emotion from recorded speech audio via a HuggingFace
    audio-classification pipeline. Conforms to the same ``EmotionDetector``
    protocol as ``DeepFaceEmotionDetector`` / ``MockEmotionDetector``.
    """

    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        self.model_name = model_name
        self._pipeline: Any = None
        self._latest: Optional[EmotionReading] = None
        self._running = False

    def start(self) -> None:
        try:
            from transformers import pipeline
        except Exception as exc:
            raise RuntimeError(
                "transformers/torch unavailable. Install via "
                "`pip install transformers torch`, or press 'w' to use "
                "another emotion mode."
            ) from exc
        self._pipeline = pipeline(
            "audio-classification", model=self.model_name,
        )
        self._running = True

    def stop(self) -> None:
        self._running = False

    def poll(self) -> Optional[EmotionReading]:
        if not self._running:
            return None
        return self._latest

    def analyze(self, audio: Any, samplerate: int) -> Optional[EmotionReading]:
        """Classify one recorded utterance and store it as the latest reading.

        ``audio`` is a 1-D (or (n, 1)) float32 numpy array at ``samplerate``
        Hz — the same buffer already captured for Whisper transcription.
        """
        if not self._running or self._pipeline is None:
            return None
        import numpy as np

        arr = np.asarray(audio, dtype="float32").reshape(-1)
        if arr.size == 0:
            return None
        try:
            results = self._pipeline({"raw": arr, "sampling_rate": samplerate})
        except Exception:
            return self._latest
        raw_scores = {r["label"]: float(r["score"]) for r in results}
        mapped = remap_ser_scores(raw_scores)
        label = max(mapped, key=mapped.get)
        self._latest = EmotionReading(label=label, confidence=mapped[label], raw=mapped)
        return self._latest
