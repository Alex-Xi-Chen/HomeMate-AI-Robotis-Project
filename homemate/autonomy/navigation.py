"""Replan from synchronized odometry and the forward sector of LaserScan."""

from __future__ import annotations

import math

from ..control.drive import TILE_M, Drive, Velocity
from ..planning.navigator import astar
from ..world.apartment import Apartment
from .scene import DROP, STATIONS

FURNITURE = frozenset({(4, 4), (8, 5), (14, 5)})
# Detect an unexpected object in the swept corridor before the hard 30 cm stop.
LOOKAHEAD = 0.54


class Obstruction(Exception):
    pass


def route(home, start, goal, occupied):
    """Approach the counters from the north. A* never crosses a worktop."""
    staging = (goal[0], goal[1] - 1) if goal != DROP else DROP
    forbidden = FURNITURE | frozenset(occupied)
    if goal in forbidden or staging in forbidden:
        return []
    path = astar(home, start, staging, blocked=forbidden)
    return path + [goal] if path and staging != goal else path


def obstruction(state, scan, remaining):
    """Reproject laser hits onto the grid. Do not query the cart pose."""
    hits = []
    for i, r in enumerate(scan.ranges):
        angle = scan.angle_min + i * scan.angle_increment
        if (
            not scan.range_min <= r <= min(LOOKAHEAD, scan.range_max)
            or abs(angle) > 0.48
        ):
            continue
        theta = state.yaw + angle
        # Shift a hit on the front face a short distance into the occupied cell.
        x = state.x + (r + 0.12) * math.cos(theta)
        y = state.y + (r + 0.12) * math.sin(theta)
        tile = (round(x / TILE_M), round(-y / TILE_M))
        if tile != state.tile and tile in remaining:
            hits.append((r, tile))
    return min(hits, default=None)


class Navigator:
    def __init__(self, base, phase):
        self.base = base
        self.phase = phase
        self.home = Apartment()
        self.blocked = set()
        self.routes = []
        self.hit = None

    def plan(self, name):
        dock = DROP if name == "drop" else STATIONS[name][0]
        return route(self.home, self.base.observe().tile, dock, self.blocked)

    def face_counter(self):
        self.phase("align")
        for _ in range(140):
            state = self.base.observe()
            angle = math.remainder(-math.pi / 2 - state.yaw, math.tau)
            if abs(angle) < 0.009:
                break
            cmd = Velocity(0, max(-1, min(1, angle * 2)))
            self.base.step(cmd)
        self.base.stop()
        return (
            abs(math.remainder(-math.pi / 2 - self.base.observe().yaw, math.tau)) < 0.04
        )

    def follow(self, name):
        path = self.plan(name)
        self.phase("carry" if name == "drop" else "travel")
        record = {"target": name, "path": path, "avoided": sorted(self.blocked)}
        self.routes.append(record)
        if not path:
            return {"event": "unreachable", "target": name}
        cursor = 0

        def sample(state, cmd):
            nonlocal cursor
            if state.tile in path[cursor:]:
                cursor = path.index(state.tile, cursor)
            if cmd.linear:
                hit = obstruction(state, self.base.messages["scan"], path[cursor + 1 :])
                if hit:
                    self.phase("brake")
                    raise Obstruction(*hit)

        try:
            result = Drive(self.base, on_sample=sample).follow(path)
        except Obstruction as exc:
            distance, cell = exc.args
            self.hit = cell
            record.update(blocked_cell=cell, range_m=distance)
            return {
                "event": "obstacle",
                "target": name,
                "cell": cell,
                "range_m": distance,
            }
        record["outcome"] = result.status
        if result.status != "arrived":
            return {"event": "halt", "detail": result.status}
        if name != "drop" and not self.face_counter():
            return {"event": "halt", "detail": "not_aligned"}
        return {"event": "arrived", "target": name}

    def avoid(self):
        if self.hit is None:
            raise ValueError("No observed obstruction")
        self.blocked.add(self.hit)
        self.hit = None

    def wait(self):
        self.phase("wait")
        for _ in range(20):
            self.base.step(Velocity())
