"""Hold every observation fixed and exchange both option descriptions and letters."""

from __future__ import annotations

import json
from typing import ClassVar
from zipfile import ZipFile

from ..imitation.assets import sha
from ..rgbd.audit import require
from .manager import PREFIX, Manager, select
from .profile import calls
from .scenes import ROOT


def reversed_prompt():
    lines = PREFIX.splitlines(keepends=True)
    a, b = [i for i, line in enumerate(lines) if line.startswith(("A = ", "B = "))]
    lines[a], lines[b] = "A" + lines[b][1:], "B" + lines[a][1:]
    return "".join(lines)


class ReversedManager(Manager):
    instructions = reversed_prompt()
    letters: ClassVar[dict[str, str]] = {"smolvla": "A", "diffusion": "B"}


def experiment(scores):
    archive = ROOT / "auto.zip"
    cases = []
    with ZipFile(archive) as z:
        for name, i, _, _, choice in calls(z):
            content = choice["content"]
            second = select(scores[content])
            cases.append(
                {
                    "scenario": name,
                    "attempt": i,
                    "original": choice["selected"],
                    "reversed": second,
                    "changed": second != choice["selected"],
                }
            )
    require(set(scores) == set(questions()), "order test coverage")
    return {
        "archive_sha256": sha(archive),
        "original_prompt": PREFIX,
        "reversed_prompt": reversed_prompt(),
        "scores": scores,
        "cases": cases,
        "changed": sum(c["changed"] for c in cases),
    }


def questions():
    with ZipFile(ROOT / "auto.zip") as z:
        return list(dict.fromkeys(d["content"] for *_, d in calls(z)))


def verify_order(data):
    require(data == experiment(data["scores"]), "option order replay")


def run():
    manager = ReversedManager()
    try:
        scores = {content: manager.score(content)[0] for content in questions()}
    finally:
        manager.close()
    data = experiment(scores)
    verify_order(data)
    (ROOT / "order.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(
        "Swapped options:",
        len(scores),
        "distinct prompts,",
        data["changed"],
        "changes /",
        len(data["cases"]),
    )


if __name__ == "__main__":
    run()
