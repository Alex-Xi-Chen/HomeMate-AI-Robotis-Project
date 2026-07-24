"""Tests for the speech-emotion label remap (pure function, no torch needed)."""

from __future__ import annotations

from homemate.config import EMOTIONS
from homemate.perception.speech_emotion import remap_ser_scores


def test_remap_covers_all_our_emotions() -> None:
    raw = {"hap": 0.7, "neu": 0.2, "sad": 0.1}
    mapped = remap_ser_scores(raw)
    assert set(mapped) == set(EMOTIONS)
    assert abs(sum(mapped.values()) - 1.0) < 1e-6


def test_remap_happy_dominant() -> None:
    raw = {"hap": 0.9, "sad": 0.05, "neu": 0.05}
    mapped = remap_ser_scores(raw)
    assert max(mapped, key=mapped.get) == "happy"


def test_remap_synthesizes_tired_from_low_energy() -> None:
    low_energy = remap_ser_scores({"sad": 0.6, "neu": 0.3, "hap": 0.1})
    high_energy = remap_ser_scores({"hap": 0.9, "ang": 0.1})
    assert low_energy["tired"] > high_energy["tired"]


def test_remap_unknown_labels_ignored() -> None:
    mapped = remap_ser_scores({"unknown_label": 1.0})
    assert set(mapped) == set(EMOTIONS)
    assert all(v >= 0.0 for v in mapped.values())
