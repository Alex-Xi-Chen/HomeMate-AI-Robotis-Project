"""Re-evaluate both reversed registrations, using the same published RGB-D inputs."""

from __future__ import annotations

import json
from zipfile import ZipFile

from ..dispatch.manager import LETTERS
from ..dispatch.manager import dispatch as old_dispatch
from ..dispatch.order import ReversedManager
from ..dispatch.profile import calls
from ..dispatch.scenes import ROOT as PREVIOUS
from ..imitation.archive import pick_input
from ..imitation.assets import sha
from ..rgbd.audit import require
from .manager import SemanticManager, dispatch
from .scenes import ROOT

ORIGINAL = PREVIOUS / "auto.zip"
REVERSED = tuple(reversed(LETTERS))


def run():
    items = []
    for legacy in (True, False):
        net = ReversedManager() if legacy else SemanticManager()
        try:
            with ZipFile(ORIGINAL) as z:
                for name, index, r, call, _ in calls(z):
                    rgb, frame, _ = pick_input(z, name, r, call)
                    if legacy:
                        decision = old_dispatch("auto", net, r["goal"], frame, rgb)
                    else:
                        decision = dispatch(
                            "auto", net, r["goal"], frame, rgb, candidates=REVERSED
                        )
                    items.append(
                        {
                            "name": name,
                            "index": index,
                            "legacy": legacy,
                            "decision": decision,
                        }
                    )
                    print("REVERSE", legacy, name, decision["selected"], flush=True)
        finally:
            net.close()
    data = {"archive": sha(ORIGINAL), "order": list(REVERSED), "items": items}
    (ROOT / "order.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def verify(data, timing):
    from ..dispatch.report import check_choice
    from .report import check_new

    require(
        data["archive"] == sha(ORIGINAL) and data["order"] == list(REVERSED),
        "order source",
    )
    rows = {(i["name"], i["index"], i["legacy"]): i["decision"] for i in data["items"]}
    result = {"before": [], "after": []}
    with ZipFile(ORIGINAL) as z:
        count = 0
        for name, index, r, call, original in calls(z):
            rgb, frame, _ = pick_input(z, name, r, call)
            for legacy in (True, False):
                count += 1
                match = rows[name, index, legacy]
                if legacy:
                    check_choice("auto", r["goal"], rgb, frame, match)
                    primary = timing[name, "before"]["decision"]
                    require(
                        primary["selected"] == original["selected"]
                        and primary["content"] == match["content"],
                        "legacy input drift",
                    )
                else:
                    check_new("auto", r["goal"], rgb, frame, match, order=REVERSED)
                    primary = timing[name, "matched"]["decision"]
                    require(
                        primary["content"] == match["content"]
                        and all(
                            abs(primary["logits"][k] - match["logits"][k]) < 0.005
                            for k in LETTERS
                        ),
                        "reordered semantic scores",
                    )
                if match["selected"] != primary["selected"]:
                    result["before" if legacy else "after"].append(name)
    require(count == len(rows) == len(data["items"]), "order coverage")
    return {"n": count // 2, "changed": result}


if __name__ == "__main__":
    run()
