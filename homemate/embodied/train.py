"""Train a local waypoint controller on the actual differential drive in MuJoCo."""

from __future__ import annotations

import argparse
from pathlib import Path

import gymnasium as gym
import mujoco
import numpy as np
import torch
from stable_baselines3 import PPO

from ..control.drive import BRAKE_AT_M, STOP_M, tile_xy
from ..control.mujoco_base import MujocoBase
from ..world.apartment import Apartment
from .policy import ACTIONS, WaypointPolicy, features, goal_error


class WaypointEnv(gym.Env):
    """Start from a random pose in the living room and drive to a single waypoint."""

    goal = (10, 3)

    def __init__(self):
        self.base = MujocoBase(Apartment(), (5, 3))
        self.observation_space = gym.spaces.Box(-1.0, 1.0, (3,), dtype=np.float32)
        self.action_space = gym.spaces.Discrete(len(ACTIONS))

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        data, model = self.base.data, self.base.model
        mujoco.mj_resetData(model, data)
        # Only the episode reset sets the pose. All motion comes from wheel torques.
        yaw = self.np_random.uniform(-np.pi, np.pi)
        x, y = tile_xy(self.goal)
        data.qpos[:2] = (x - self.np_random.uniform(0.12, 2.9), y)
        data.qpos[3:7] = (np.cos(yaw / 2), 0, 0, np.sin(yaw / 2))
        mujoco.mj_step(model, data, nstep=100)
        self.steps = 0
        self.error = goal_error(self.base.observe(), self.goal)
        return features(*self.error), {}

    def step(self, action):
        old_d, old_angle = self.error
        state = self.base.step(ACTIONS[action])
        self.steps += 1
        d, angle = self.error = goal_error(state, self.goal)
        success = d <= BRAKE_AT_M
        blocked = state.front_m <= STOP_M
        # Reward progress and alignment, charge for time and wandering off course.
        progress = 40 * (old_d - d)
        alignment = 10 * (abs(old_angle) - abs(angle)) * min(1.0, d / 0.25)
        reward = progress + alignment - 0.1 - 0.25 * min(1.0, abs(angle) / 0.1)
        if success:
            reward += 7
        if blocked:
            reward -= 7
        return (
            features(d, angle),
            reward,
            success or blocked,
            self.steps >= 240,
            {"is_success": success and not blocked},
        )


def export(model: PPO, path: Path) -> None:
    """Save just the actor arrays and check parity with SB3 greedy predictions."""
    net = model.policy.mlp_extractor.policy_net
    weights = {}
    for i, layer in enumerate((net[0], net[2], model.policy.action_net)):
        weights[f"w{i}"] = layer.weight.detach().cpu().numpy()
        weights[f"b{i}"] = layer.bias.detach().cpu().numpy()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as output:
        np.savez_compressed(output, version=1, **weights)
    actor = WaypointPolicy(path)
    inputs = np.stack(
        [features(d, angle) for d in (0.03, 0.3, 2.0) for angle in np.linspace(-np.pi, np.pi, 257)]
    )
    expected, _ = model.predict(inputs, deterministic=True)
    np.testing.assert_array_equal([actor.action(x) for x in inputs], expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=65536)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("runs/waypoint.npz"))
    args = parser.parse_args()
    if args.steps < 1:
        parser.error("--steps must be positive")
    torch.set_num_threads(1)
    env = WaypointEnv()
    model = PPO(
        "MlpPolicy",
        env,
        policy_kwargs={"net_arch": [32, 32]},
        learning_rate=0.001,
        n_steps=1024,
        batch_size=128,
        n_epochs=8,
        gamma=0.975,
        seed=args.seed,
        device="cpu",
        verbose=1,
    )
    model.learn(args.steps, log_interval=4)
    export(model, args.out)
    print(f"Exported {args.out} after {model.num_timesteps} steps, seed {args.seed}")


if __name__ == "__main__":
    main()
