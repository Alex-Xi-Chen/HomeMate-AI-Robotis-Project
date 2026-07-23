"""Semantic retrieval over episodes.

``EpisodeIndex`` embeds each episode's text and supports similarity search
so ``MemoryStore.memory_brief()`` can inject the episodes most relevant to
the *current* request instead of just the most recent ones — this is what
keeps the prompt small as the episode log grows unbounded.

Two backends, same interface:

- **Chroma** (preferred): a persistent on-disk vector database
  (``<memory_dir>/chroma/``) using Chroma's built-in sentence-embedding
  function. Used automatically when the optional ``chromadb`` package is
  installed.
- **Hashed bag-of-words** (fallback): a dependency-free, deterministic
  cosine-similarity index kept in memory. Used when ``chromadb`` is not
  installed, so headless smoke tests and offline demo machines still get
  semantic (if cruder) retrieval instead of an import error. Rebuilt from
  ``episodes.jsonl`` on every process start since it isn't persisted.

Per project convention, ``chromadb`` is imported lazily (only inside
``EpisodeIndex``) so nothing outside this module needs it installed.
"""

from __future__ import annotations

import hashlib
import math
import re
import shutil
from pathlib import Path

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_HASH_DIM = 256


def _tokenize(text: str) -> list[str]:
    """Word tokens plus canonical device-domain tags (tv/television both
    yield a ``kind:tv`` tag, brew/coffee both yield ``kind:coffee_maker``,
    ...) so the fallback embedder can match a query against an episode that
    used a different synonym for the same device. Reuses the planner's
    keyword table — the single source of truth for this domain vocabulary
    (see ``planning/react.py::KIND_KEYWORDS``) — rather than duplicating it.
    """
    tokens = _TOKEN_RE.findall(text.lower())
    try:
        from ..planning.react import KIND_KEYWORDS
    except ImportError:
        return tokens
    tagged = list(tokens)
    for tok in tokens:
        kind = KIND_KEYWORDS.get(tok)
        if kind:
            tagged.append(f"kind:{kind}")
    return tagged


def _hash_embed(text: str, dim: int = _HASH_DIM) -> list[float]:
    """Deterministic stdlib-only embedding: hashed bag-of-words, L2-normalised."""
    vec = [0.0] * dim
    for tok in _tokenize(text):
        idx = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % dim
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class EpisodeIndex:
    """Vector index over episode texts, keyed by a stable episode id."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._collection = None
        self.backend = "fallback"
        self._fallback_vecs: dict[str, list[float]] = {}
        self._init_chroma()

    def _init_chroma(self) -> None:
        try:
            import chromadb
        except ImportError:
            return
        try:
            client = chromadb.PersistentClient(path=str(self.root / "chroma"))
            self._collection = client.get_or_create_collection("episodes")
            self.backend = "chroma"
        except Exception:
            # Corrupt on-disk index, sqlite lock, onnxruntime missing, etc. —
            # degrade to the stdlib fallback rather than crash the agent.
            self._collection = None
            self.backend = "fallback"

    def add(self, episode_id: str, text: str, metadata: dict[str, str]) -> None:
        if self._collection is not None:
            try:
                self._collection.upsert(ids=[episode_id], documents=[text], metadatas=[metadata])
                return
            except Exception:
                self._collection = None
                self.backend = "fallback"
        self._fallback_vecs[episode_id] = _hash_embed(text)

    def query(self, text: str, k: int) -> list[str]:
        if not text or k <= 0:
            return []
        if self._collection is not None:
            try:
                n = min(k, self._collection.count())
                if n == 0:
                    return []
                res = self._collection.query(query_texts=[text], n_results=n)
                return list(res.get("ids", [[]])[0])
            except Exception:
                self._collection = None
                self.backend = "fallback"
        if not self._fallback_vecs:
            return []
        qvec = _hash_embed(text)
        ranked = sorted(self._fallback_vecs.items(), key=lambda kv: -_cosine(qvec, kv[1]))
        return [episode_id for episode_id, _ in ranked[:k]]

    def count(self) -> int:
        if self._collection is not None:
            try:
                return self._collection.count()
            except Exception:
                self._collection = None
                self.backend = "fallback"
        return len(self._fallback_vecs)

    def reset(self) -> None:
        self._fallback_vecs.clear()
        self._collection = None
        shutil.rmtree(self.root / "chroma", ignore_errors=True)
        self._init_chroma()
