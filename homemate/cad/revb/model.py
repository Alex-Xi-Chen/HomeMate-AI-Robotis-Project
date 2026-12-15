"""Assembly source for both poses and the service cutaways."""

from ..assembly import CUP_H, HOME, LIFT, MM, OPEN, RADIUS, cyl, frames
from .arm import arm
from .base import base
from .common import BOUGHT, part, placed
from .grip import hand

# Geometry review window only. This does not override MoveIt or certify a path.
PITCH_WINDOW = (-1.90, 0.20)


def robot(angles=HOME, gap=2 * OPEN * MM, cup=False):
    if not PITCH_WINDOW[0] <= angles[4] <= PITCH_WINDOW[1]:
        raise ValueError("J5 pitch outside Rev B review range: wrist can hit the forearm")
    ref = frames(angles)
    items = base() + arm(angles) + placed(hand(gap), ref["wrist"])
    if cup:
        h, r = MM * CUP_H, MM * RADIUS
        if abs(gap - 2 * r) > 1e-6:
            raise ValueError("Reference object must touch both pads")
        items.extend(
            [
                part(
                    "REF",
                    "R01",
                    "参考杯",
                    cyl(r, -h, h).cut(cyl(r - 4, -h + 5, h + 1)),
                    "#faf6e9",
                    BOUGHT,
                    160,
                    ref["tcp"],
                ),
                part(
                    "REF", "R02", "参考液体", cyl(r - 4, -h + 5, h - 10), "#704020", BOUGHT, 240, ref["tcp"]
                ),
            ]
        )
    return items


def poses():
    return robot(), robot(LIFT, 84, True)
