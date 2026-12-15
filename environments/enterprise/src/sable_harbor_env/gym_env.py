"""Optional Gymnasium adapter; install sable-harbor-env[gym]."""

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .engine import ACTIONS, MAX_STEPS, Episode


class InvoiceReviewEnv(gym.Env):
    metadata = {"render_modes": ["ansi"]}

    def __init__(self, split="train", render_mode=None):
        super().__init__()
        self.split = split
        if render_mode not in (None, "ansi"):
            raise ValueError("unsupported render mode")
        self.render_mode = render_mode
        self.action_space = spaces.Discrete(len(ACTIONS))
        self.observation_space = spaces.MultiDiscrete([3, 3, 3, 2, 2, 2, 2, 2, 2, MAX_STEPS + 1])
        self.episode = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if options:
            raise ValueError("reset options are not supported")
        scenario_seed = int(self.np_random.integers(0, 2**31))
        self.episode = Episode(scenario_seed, self.split)
        obs = self.episode.observation()
        return np.asarray(obs["features"], dtype=np.int64), {"action_mask": obs["action_mask"]}

    def step(self, action):
        if self.episode is None:
            raise RuntimeError("reset before step")
        if not self.action_space.contains(action):
            raise ValueError("unknown action")
        result = self.episode.step(int(action))
        obs = result["observation"]
        info = {**result["info"], "action_mask": obs["action_mask"]}
        return (
            np.asarray(obs["features"], dtype=np.int64),
            result["reward"],
            result["terminated"],
            result["truncated"],
            info,
        )

    def render(self):
        return str(self.episode.observation()) if self.episode else "Not started"
