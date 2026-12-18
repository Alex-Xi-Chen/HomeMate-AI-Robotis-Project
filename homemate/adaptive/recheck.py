"""Re-run the native sensors, NavFn and MuJoCo distance checks on both releases."""

import hashlib
import json
from zipfile import ZipFile

from ..autonomy.scene import Twin
from ..dispatch.clearance import verify_distances
from ..dispatch.scenes import trials
from ..imitation.archive import records
from ..imitation.report import checked_widths
from ..team.audit import replay
from ..team.inputs import check_frame
from .profile import ARCHIVES
from .scenes import cases


def run():
    import torch

    from ..team.perception import Sensors

    torch.set_num_threads(1)
    sensor = Sensors()
    verified = set()
    for group, archive in ARCHIVES.items():
        nf = nr = nd = 0
        with ZipFile(archive) as z:
            rooms = trials() if group == "before" else cases()
            for name, (scene, _) in rooms.items():
                r, trace, plans = records(z, name)
                gaps = checked_widths(r, trace, plans, "auto")
                db = json.loads(z.read(name + "/world.json"))
                replay(r, trace, db["facts"], native=True, predicted_gaps=gaps)
                nr += len(r["routes"])
                verify_distances(Twin(scene), r, trace, plans)
                nd += sum(
                    len(c.get("pad_clearance_mm", [])) for c in r["team"]["inferences"]
                )
                for i, frame in enumerate(r["perception"], 1):
                    key = f"{name}-{i}"
                    signature = (
                        hashlib.sha256(z.read(f"inputs/{key}.npz")).digest(),
                        json.dumps(
                            {k: v for k, v in frame.items() if k != "latency_ms"},
                            sort_keys=True,
                        ),
                    )
                    if signature not in verified:
                        check_frame(z, key, frame, sensor)
                        verified.add(signature)
                    nf += 1
        print(
            group,
            len(rooms),
            "trials",
            nf,
            "frames",
            nr,
            "routes",
            nd,
            "pad distance checks",
            flush=True,
        )
    print("Distinct sensor checks", len(verified), flush=True)


if __name__ == "__main__":
    run()
