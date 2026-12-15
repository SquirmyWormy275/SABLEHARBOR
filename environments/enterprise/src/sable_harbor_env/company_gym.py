"""Gymnasium and vector execution for the shared company world."""

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .company import OPS, TASKS, CompanyEpisode


class CompanyWorkflowEnv(gym.Env):
    metadata = {"render_modes": ["ansi"]}

    def __init__(self, task="company_close", split="train", render_mode=None):
        self.task, self.split, self.render_mode = task, split, render_mode
        self.action_space = spaces.Discrete(len(OPS))
        self.observation_space = spaces.MultiDiscrete(
            [len(TASKS), 2, *([2] * 7), 3, 3, *([2] * 13), 41]
        )
        self.world = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        chosen = seed if seed is not None else int(self.np_random.integers(0, 2**31))
        self.world = CompanyEpisode(chosen, self.split, self.task)
        obs = self.world.observation()
        return np.array(obs["features"], dtype=np.int64), {"action_mask": obs["action_mask"]}

    def step(self, action):
        if self.world is None:
            raise ValueError("reset before step")
        if isinstance(action, bool) or not isinstance(action, (int, np.integer)):
            raise ValueError("action must be a discrete integer")
        result = self.world.step(int(action))
        return (
            np.array(result["observation"]["features"], dtype=np.int64),
            result["reward"],
            result["terminated"],
            False,
            {**result["info"], "action_mask": result["observation"]["action_mask"]},
        )

    def render(self):
        return str(self.world.observation() if self.world else "Not reset")
