"""MoveIt 2 KDL inverse kinematics and OMPL planning in the parked base frame."""

from __future__ import annotations

import math

import numpy as np

from . import ManipulationError
from .model import NAMES, SRDF, urdf, vertical_seed


def configuration():
    return {
        "moveit_controller_manager": "moveit_simple_controller_manager/MoveItSimpleControllerManager",
        "moveit_simple_controller_manager": {
            "controller_names": ["homemate_sim_arm"],
            "homemate_sim_arm": {
                "type": "FollowJointTrajectory",
                "action_ns": "follow_joint_trajectory",
                "joints": NAMES,
                "default": True,
            },
        },
        "octomap_resolution": 0.03,
        # Explicit collision objects supply geometry. MoveIt skips the depth-map updater.
        "sensors": ["static_scene"],
        "static_scene": {"sensor_plugin": "~"},
        "moveit_manage_controllers": False,
        "robot_description": urdf(),
        "robot_description_semantic": SRDF,
        "robot_description_kinematics": {
            "arm": {
                "kinematics_solver": "kdl_kinematics_plugin/KDLKinematicsPlugin",
                "kinematics_solver_timeout": 0.08,
            }
        },
        "robot_description_planning": {
            "joint_limits": {
                name: {"has_acceleration_limits": True, "max_acceleration": 2.0} for name in NAMES
            }
        },
        "planning_pipelines": {"pipeline_names": ["ompl"]},
        "plan_request_params": {
            "planning_pipeline": "ompl",
            "planner_id": "RRTConnectkConfigDefault",
            "planning_time": 1.0,
            "planning_attempts": 1,
            "max_velocity_scaling_factor": 0.48,
            "max_acceleration_scaling_factor": 0.5,
        },
        "ompl": {
            "planning_plugins": ["ompl_interface/OMPLPlanner"],
            "request_adapters": [
                "default_planning_request_adapters/ValidateWorkspaceBounds",
                "default_planning_request_adapters/CheckStartStateBounds",
                "default_planning_request_adapters/CheckStartStateCollision",
            ],
            "response_adapters": [
                "default_planning_response_adapters/AddTimeOptimalParameterization",
                "default_planning_response_adapters/ValidateSolution",
            ],
            "planner_configs": {
                "RRTConnectkConfigDefault": {"type": "geometric::RRTConnect", "range": 0.12}
            },
            "arm": {
                "planner_configs": ["RRTConnectkConfigDefault"],
                "longest_valid_segment_fraction": 0.003,
            },
        },
        "planning_scene_monitor_options": {
            "name": "homemate_scene",
            "robot_description": "robot_description",
            "joint_state_topic": "/homemate_sim/joint_states",
            "wait_for_initial_state_timeout": 0.0,
        },
    }


class Planner:
    def __init__(self):
        from moveit.planning import MoveItPy

        self.node = MoveItPy(
            node_name="homemate_arm", config_dict=configuration(), provide_planning_service=False
        )
        self.model = self.node.get_robot_model()
        self.scene_solids = set()
        self.arm = self.node.get_planning_component("arm")
        self.arm.set_workspace(-1.0, -1.0, -0.1, 1.0, 1.0, 1.2)

    def state(self, angles):
        from moveit.core.robot_state import RobotState

        state = RobotState(self.model)
        state.set_joint_group_positions("arm", np.asarray(angles, dtype=float))
        state.update()
        return state

    def solve(self, x, y, z, rotation):
        import mujoco
        from geometry_msgs.msg import Pose

        goal = Pose()
        goal.position.x, goal.position.y, goal.position.z = map(float, (x, y, z))
        q = np.empty(4)
        mujoco.mju_mat2Quat(q, rotation.flatten())
        goal.orientation.w, goal.orientation.x, goal.orientation.y, goal.orientation.z = q.tolist()
        # Select the elbow-up branch in the horizontal approximation. KDL solves
        # the full pose, compensating for chassis roll and pitch under load.
        yaw = math.atan2(rotation[1, 0], rotation[0, 0])
        seed = vertical_seed(x, y, z, yaw)
        target = self.state(seed)
        if not target.set_from_ik("arm", goal, "grasp", 0.08):
            raise ManipulationError("inverse_kinematics_failed")
        target.update()
        return target

    def plan(self, angles, goal):
        start = self.state(angles)
        with self.node.get_planning_scene_monitor().read_only() as world:
            for state in (start, goal):
                if world.is_state_colliding(state, "arm", False):
                    raise ManipulationError("arm_collision")
        self.arm.set_start_state(robot_state=start)
        self.arm.set_goal_state(robot_state=goal)
        response = self.arm.plan()
        if not response or response.trajectory is None:
            raise ManipulationError("planning_failed")
        trajectory = response.trajectory.get_robot_trajectory_msg().joint_trajectory
        return trajectory

    def close(self):
        self.node.shutdown()

    def update_scene(self, sim):
        """Refresh this scene’s collision boxes in the measured base frame."""
        import mujoco
        from geometry_msgs.msg import Pose
        from moveit_msgs.msg import CollisionObject
        from shape_msgs.msg import SolidPrimitive

        base = sim.data.body("base")
        inv = base.xmat.reshape(3, 3).T
        solids = ("kitchen_top", "delivery_top", "backboard", *getattr(sim, "extra_solids", ()))
        with self.node.get_planning_scene_monitor().read_write() as world:
            # A shared planner may be reused in a later scene without the cart.
            for name in self.scene_solids.difference(solids):
                stale = CollisionObject(id=name, operation=CollisionObject.REMOVE)
                stale.header.frame_id = "base"
                world.apply_collision_object(stale)
            self.scene_solids = set(solids)
            for name in solids:
                geom = sim.data.geom(name)
                box = SolidPrimitive(
                    type=SolidPrimitive.BOX, dimensions=(sim.model.geom(name).size * 2).tolist()
                )
                pose = Pose()
                pose.position.x, pose.position.y, pose.position.z = (
                    inv @ (geom.xpos - base.xpos)
                ).tolist()
                q = np.empty(4)
                mujoco.mju_mat2Quat(q, (inv @ geom.xmat.reshape(3, 3)).flatten())
                pose.orientation.w, pose.orientation.x, pose.orientation.y, pose.orientation.z = (
                    q.tolist()
                )
                obj = CollisionObject(
                    id=name, operation=CollisionObject.ADD, primitives=[box], primitive_poses=[pose]
                )
                obj.header.frame_id = "base"
                obj.pose.orientation.w = 1.0
                world.apply_collision_object(obj)
