"""Use each positive worktop once, with two matched physical outcomes."""

from __future__ import annotations

import math
from collections import Counter

from ..cross.protocol import THRESHOLD
from .protocol import CONDITIONS, MODES, SEEDS


def upper(k, n, tail=0.0125):
    """One-sided Clopper-Pearson upper limit, including k=0."""
    if k == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        cdf = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        if cdf > tail:
            lo = p
        else:
            hi = p
    return hi


def paired(pairs):
    n = len(pairs)
    if not n:
        raise ValueError("No matched trials")
    wins = sum(b and not a for a, b in pairs)
    losses = sum(a and not b for a, b in pairs)
    same = sum(a and b for a, b in pairs)
    d = wins + losses
    # Exact conditional, two-sided McNemar, including all concordant pairs.
    p = min(1.0, 2 * sum(math.comb(d, k) for k in range(min(wins, losses) + 1)) / 2**d)
    # Simultaneous 97.5% exact intervals for P(win) and P(loss).
    # Bonferroni keeps this conservative even when zero pairs disagree.
    low = 1 - upper(n - wins, n) - upper(losses, n)
    high = upper(wins, n) - (1 - upper(n - losses, n))
    return {
        "n": n,
        "both_held": same,
        "both_failed": n - same - d,
        "cross_only": wins,
        "self_only": losses,
        "delta_pp": 100 * (wins - losses) / n,
        "ci95_pp": [100 * low, 100 * high],
        "mcnemar_exact_p": p,
    }


def geometry(c):
    return bool(c["pose"] and c["pose"]["yaw_rad"] is not None)


def eligibility(c):
    return geometry(c) and c["white_fraction"] >= 0.60


def reason(row):
    obs = row["observation"]
    if obs["ok"]:
        return "held" if row["outcome"] == "held" else "motion"
    candidates = obs["instances"]
    if not any(geometry(c) for c in candidates):
        return "geometry"
    if not any(eligibility(c) for c in candidates):
        return "color"
    return "ambiguous" if any(c["accepted"] for c in candidates) else "semantic"


def summarize(records):
    result = {}
    for group in ("overall", *CONDITIONS):
        matched = [
            item
            for item in records
            if group == "overall" or item["self"]["fixture"]["condition"] == group
        ]
        pos = [item for item in matched if item["self"]["target"]]
        neg = [item for item in matched if not item["self"]["target"]]
        summary = {
            "paired": paired(
                [
                    (r["self"]["outcome"] == "held", r["cross"]["outcome"] == "held")
                    for r in pos
                ]
            )
        }
        for mode in MODES:

            def decisions(items, seed, mode=mode):
                return sum(
                    sum(
                        eligibility(c)
                        and c["members"][str(seed)]["white_mug"] >= THRESHOLD
                        for c in item[mode]["observation"]["instances"]
                    )
                    == 1
                    for item in items
                )

            summary[mode] = {
                "targets": len(pos),
                "held": sum(r[mode]["outcome"] == "held" for r in pos),
                "accepted": sum(r[mode]["observation"]["ok"] for r in pos),
                "positive_outcomes": dict(Counter(reason(r[mode]) for r in pos)),
                "negatives": len(neg),
                "false_commands": sum(r[mode]["observation"]["ok"] for r in neg),
                "false_held": sum(r[mode]["outcome"] == "held" for r in neg),
                "per_seed_decisions": {
                    str(s): [decisions(pos, s), decisions(neg, s)] for s in SEEDS
                },
            }
        result[group] = summary
    return result
