"""Long-term memory for HomeMate.

JSON-on-disk store of past episodes (one per user turn) and a profile
rollup, backed by a vector index (Chroma when installed, stdlib
cosine-similarity fallback otherwise — see ``retrieval.py``) for semantic
retrieval. A short ``memory_brief`` is injected into the LLM system prompt
each turn, built from the episodes most relevant to the current request
(falling back to most-recent when no request text is given) so the agent
can personalise its replies without the prompt growing with every episode
ever recorded.
"""

from __future__ import annotations

from .retrieval import EpisodeIndex
from .store import (
    Episode,
    MemoryStore,
    Profile,
    build_episode_from_turn,
    default_memory_dir,
)

__all__ = [
    "Episode",
    "EpisodeIndex",
    "MemoryStore",
    "Profile",
    "build_episode_from_turn",
    "default_memory_dir",
]
