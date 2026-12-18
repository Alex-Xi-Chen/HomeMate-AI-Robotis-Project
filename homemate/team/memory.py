"""Durable observation journal. Prior locations may order searches, never command a grasp."""

from __future__ import annotations

import hashlib
import json
import sqlite3


class World:
    def __init__(self, path, goal):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS episodes(
                id INTEGER PRIMARY KEY, goal TEXT NOT NULL, result TEXT, source TEXT);
            CREATE TABLE IF NOT EXISTS facts(
                episode INTEGER, step INTEGER, author TEXT, station TEXT, event TEXT, evidence TEXT,
                PRIMARY KEY(episode,step));
        """)
        self.goal = hashlib.sha256(goal.encode()).hexdigest()
        with self.db:
            self.id = self.db.execute(
                "INSERT INTO episodes(goal) VALUES(?)", (self.goal,)
            ).lastrowid

    def hint(self):
        # A recently delivered object is a search prior, not a live observation.
        item = self.db.execute(
            """SELECT source FROM episodes
            WHERE goal=? AND id BETWEEN ? AND ? AND result='delivered' AND source IS NOT NULL
            ORDER BY id DESC LIMIT 1""",
            (self.goal, self.id - 2, self.id - 1),
        ).fetchone()
        return item[0] if item else None

    def record(self, step, author, station, obs):
        payload = {
            k: obs[k]
            for k in (
                "stamp",
                "view",
                "scores",
                "shape_check",
                "vlm",
                "cell",
                "detail",
                "range_m",
            )
            if k in obs
        }
        with self.db:
            self.db.execute(
                "INSERT INTO facts VALUES(?,?,?,?,?,?)",
                (
                    self.id,
                    step,
                    author,
                    station,
                    obs["event"],
                    json.dumps(payload, allow_nan=False),
                ),
            )

    def recent(self, station):
        return [
            r[0]
            for r in self.db.execute(
                """SELECT event FROM facts WHERE
            episode=? AND station=? ORDER BY step DESC LIMIT 6""",
                (self.id, station),
            )
        ]

    def finish(self, status, source):
        with self.db:
            self.db.execute(
                "UPDATE episodes SET result=?,source=? WHERE id=?",
                (status, source if status == "delivered" else None, self.id),
            )

    def close(self):
        self.db.close()
