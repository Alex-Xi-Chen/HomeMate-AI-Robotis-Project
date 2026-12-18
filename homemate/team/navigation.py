"""A four-connected Nav2 ComputePathToPose action with a native NavFn reachability check."""

from __future__ import annotations

import ctypes as ct
import math
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from ..autonomy.navigation import FURNITURE, Navigator, route
from ..autonomy.scene import DROP, STATIONS
from ..control.drive import TILE_M, tile_xy


@lru_cache(maxsize=1)
def navfn():
    prefix = Path(sys.prefix)
    lib = prefix / "lib"
    with tempfile.TemporaryDirectory() as folder:
        so = Path(folder) / "navfn.so"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O2",
                "-shared",
                "-fPIC",
                f"-I{prefix}/include",
                str(Path(__file__).with_name("navfn.cpp")),
                f"-L{lib}",
                f"-Wl,-rpath,{lib}",
                "-lnav2_navfn_planner",
                "-o",
                str(so),
            ],
            check=True,
        )
        f = ct.CDLL(str(so)).reachable
    f.argtypes = [ct.c_int, ct.c_int, ct.c_char_p] + [ct.c_int] * 4
    f.restype = ct.c_float
    return f


def cost(home, start, goal, blocked):
    forbidden = FURNITURE | frozenset(blocked)
    grid = bytes(
        0 if home.is_walkable(x, y) and (x, y) not in forbidden else 254
        for y in range(-1, home.rows + 1)
        for x in range(-1, home.cols + 1)
    )
    return navfn()(
        home.cols + 2,
        home.rows + 2,
        grid,
        start[0] + 1,
        start[1] + 1,
        goal[0] + 1,
        goal[1] + 1,
    )


def pose(cell):
    from geometry_msgs.msg import PoseStamped

    msg = PoseStamped()
    msg.header.frame_id = "map"
    msg.pose.position.x, msg.pose.position.y = tile_xy(cell)
    msg.pose.orientation.w = 1.0
    return msg


def cell(msg):
    x, y = msg.pose.position.x, msg.pose.position.y
    v = (round(x / TILE_M), round(-y / TILE_M))
    if msg.header.frame_id != "map" or math.dist((x, y), tile_xy(v)) > 1e-5:
        raise ValueError("Invalid Nav2 grid coordinate")
    return v


class ActionNavigator(Navigator):
    def __init__(self, base, phase, server):
        from nav2_msgs.action import ComputePathToPose
        from rclpy.action import ActionClient, ActionServer

        super().__init__(base, phase)
        self.kind = ComputePathToPose
        self.calls = []
        self.action = ActionServer(
            server, self.kind, "compute_path_to_pose", self._compute
        )
        self.client = ActionClient(base.node, self.kind, "compute_path_to_pose")
        if not self.client.wait_for_server(timeout_sec=5.0):
            raise TimeoutError("Nav2 action discovery")

    def _compute(self, handle):
        req = handle.request
        result = self.kind.Result()
        try:
            start, goal = cell(req.start), cell(req.goal)
            docks = {v[0] for v in STATIONS.values()} | {DROP}
            if (
                not req.use_start
                or goal not in docks
                or req.planner_id != "HomeMateGrid"
                or start != self.base.observe().tile
            ):
                raise ValueError("Unsupported route")
            path = route(self.home, start, goal, self.blocked)
            native_cost = cost(self.home, start, goal, self.blocked)
            self.calls.append(
                {
                    "from": start,
                    "to": goal,
                    "navfn": native_cost,
                    "blocked": sorted(self.blocked),
                    "path": path,
                }
            )
            if not path or native_cost < 0:
                raise ValueError("No feasible path")
            result.path.header.frame_id = "map"
            result.path.poses = [pose(c) for c in path]
            handle.succeed()
        except ValueError as e:
            result.error_code = self.kind.Result.NO_VALID_PATH
            result.error_msg = str(e)
            handle.abort()
        return result

    def plan(self, name):
        goal = DROP if name == "drop" else STATIONS[name][0]
        start = self.base.observe().tile
        request = self.kind.Goal(
            start=pose(start),
            goal=pose(goal),
            use_start=True,
            planner_id="HomeMateGrid",
        )
        sent = self.client.send_goal_async(request)
        self.base.wait(sent.done, 5.0)
        handle = sent.result()
        if not handle.accepted:
            raise ValueError("Plan rejected")
        future = handle.get_result_async()
        self.base.wait(future.done, 10.0)
        response = future.result()
        if response.result.error_code:
            return []
        from action_msgs.msg import GoalStatus

        path = [cell(msg) for msg in response.result.path.poses]
        if (
            response.status != GoalStatus.STATUS_SUCCEEDED
            or not path
            or path != route(self.home, start, goal, self.blocked)
        ):
            raise ValueError("Untrusted route")
        return path

    def close(self):
        self.client.destroy()
        self.action.destroy()
