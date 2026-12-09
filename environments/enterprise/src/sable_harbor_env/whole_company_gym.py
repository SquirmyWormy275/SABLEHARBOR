"""Gymnasium adapter for the experimental whole-company world."""

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .whole_company import ACTIONS, WholeCompanyWorld


class WholeCompanyEnv(gym.Env):
    metadata = {"render_modes": ["ansi"]}

    def __init__(self, split="train", periods=3, render_mode=None):
        self.split, self.periods, self.render_mode = split, periods, render_mode
        self.action_space = spaces.Discrete(len(ACTIONS))
        probe = WholeCompanyWorld(0, split, periods).observation()["features"]
        self.observation_space = spaces.Box(
            low=-10**9, high=10**9, shape=(len(probe),), dtype=np.int64
        )
        self.world = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        chosen = seed if seed is not None else int(self.np_random.integers(0, 2**31))
        self.world = WholeCompanyWorld(chosen, self.split, self.periods)
        return np.asarray(self.world.observation()["features"], dtype=np.int64), {}

    def step(self, action):
        if self.world is None:
            raise ValueError("reset before step")
        if isinstance(action, bool) or not isinstance(action, (int, np.integer)):
            raise ValueError("action must be a discrete integer")
        result = self.world.step(int(action))
        return (
            np.asarray(result["observation"]["features"], dtype=np.int64),
            result["reward"], result["terminated"], result["truncated"], result["info"],
        )

    def render(self):
        return str(self.world.observation() if self.world else "Not reset")
