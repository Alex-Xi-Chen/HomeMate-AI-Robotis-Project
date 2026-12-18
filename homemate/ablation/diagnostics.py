"""Offline counterfactuals on the archived observations. Never send arm commands."""

from __future__ import annotations

import json
import zipfile

from ..cross.protocol import THRESHOLD
from .protocol import MODES, REPORT, SEEDS
from .scene import fixtures
from .statistics import eligibility, reason


def diagnose():
    observations = {m: {} for m in MODES}
    with zipfile.ZipFile(REPORT / "paired.zip") as archive:
        for name in fixtures():
            for m in MODES:
                observations[m][name] = json.loads(archive.read(f"{m}/{name}.json"))
    result = {"different_commands": [], "different_outcomes": []}
    for name in fixtures():
        a, b = (observations[m][name] for m in MODES)
        if a["observation"]["pose"] != b["observation"]["pose"]:
            result["different_commands"].append(name)
        if a["outcome"] != b["outcome"]:
            result["different_outcomes"].append(name)
    for mode, rows in observations.items():
        changes = {str(k): [] for k in (*SEEDS, "omit_score")}
        eligible = {True: [], False: []}
        reasons = {}
        negative_max = 0.0
        ambiguous = []
        count = 0
        for name, row in rows.items():
            obs = row["observation"]
            items = obs["instances"]
            count += len(items)
            if row["target"]:
                if reason(row) != "held":
                    reasons[name] = [reason(row), row["outcome"]]
                if sum(c["score"] >= THRESHOLD for c in items) > 1:
                    ambiguous.append(name)
            else:
                negative_max = max([negative_max, *(c["score"] for c in items)])
            candidates = [c for c in items if eligibility(c)]
            eligible[row["target"]].extend(c["score"] for c in candidates)
            for key, ids in changes.items():
                valid = [
                    c
                    for c in candidates
                    if key == "omit_score"
                    or c["members"][key]["white_mug"] >= THRESHOLD
                ]
                pose = valid[0]["pose"] if len(valid) == 1 else None
                if pose != obs["pose"]:
                    ids.append(name)
        result[mode] = {
            "instances": count,
            "different_commands_by_seed_or_omission": changes,
            "multi_high_score_positives": ambiguous,
            "eligible_positive_candidates": len(eligible[True]),
            "eligible_negative_candidates": len(eligible[False]),
            "min_eligible_positive_score": min(eligible[True], default=None),
            "max_negative_score_before_gates": negative_max,
            "positive_failures": reasons,
        }
    return result


if __name__ == "__main__":
    detail = diagnose()
    (REPORT / "diagnostics.json").write_text(
        json.dumps(detail, indent=2, allow_nan=False) + "\n"
    )
    print(detail["different_commands"], detail["different_outcomes"])
