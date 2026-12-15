"""Optional Gymnasium interface to the shared strategic and operating episode.

Numeric observations encode only Episode.observation(). The fixed 64 proposal
slots match the native input bound, so space dimensions do not reveal how many
future proposals exist. A mask enables a slot only when the native observation
releases it. Balance features use USD; operating cash and features retain cents.
"""

import copy

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from . import unified as U

ACTION_COUNT = U.BEGIN + 1 + 64
BALANCE_ACCOUNTS = tuple(
    sorted(set(U.ACCOUNT_MAP.values()) | {"CIP", "PAID_IN_CAPITAL", "RETAINED_EARNINGS"})
)
BALANCE_FEATURES = (*BALANCE_ACCOUNTS, "other_debits", "other_credits")


def encode(observation):
    """Transform a released observation without reading scenario or engine state."""
    balances = observation["balances"]
    other = [float(value) for key, value in balances.items() if key not in BALANCE_ACCOUNTS]
    mask = np.zeros(ACTION_COUNT, dtype=np.int8)
    mask[observation["available_actions"]] = 1
    return {
        "operating": np.asarray(observation["operating"]["features"], dtype=np.float64),
        "phase": int(observation["phase"] == "operations"),
        "month": observation["month"],
        "balances": np.asarray(
            [float(balances.get(account, 0)) for account in BALANCE_ACCOUNTS]
            + [
                sum(value for value in other if value > 0),
                sum(value for value in other if value < 0),
            ],
            dtype=np.float64,
        ),
        "cash_available_cents": np.asarray(
            [observation["cash_available_cents"][book] for book in U.W.BOOKS], dtype=np.float64
        ),
        "action_mask": mask,
    }


class UnifiedCompanyEnv(gym.Env):
    metadata = {"render_modes": ["ansi"]}

    def __init__(
        self,
        state=None,
        *,
        scenario_key="PUBLIC-UNIFIED",
        periods=3,
        split="train",
        render_mode=None,
    ):
        self.state = U._body(state) if state is not None else U.unified_example()
        self.scenario_key, self.periods, self.split = scenario_key, periods, split
        self.render_mode = render_mode
        if render_mode not in (None, "ansi"):
            raise ValueError("supported render mode is ansi")
        probe = U.Episode(self.state, scenario_key, periods, 0, split).observation()
        self.action_space = spaces.Discrete(ACTION_COUNT)
        bound = np.finfo(np.float64).max
        self.observation_space = spaces.Dict(
            {
                "operating": spaces.Box(
                    -bound,
                    bound,
                    shape=(len(probe["operating"]["features"]),),
                    dtype=np.float64,
                ),
                "phase": spaces.Discrete(2),
                "month": spaces.Discrete(periods + 1),
                "balances": spaces.Box(
                    -bound, bound, shape=(len(BALANCE_FEATURES),), dtype=np.float64
                ),
                "cash_available_cents": spaces.Box(
                    -bound, bound, shape=(len(U.W.BOOKS),), dtype=np.float64
                ),
                "action_mask": spaces.MultiBinary(ACTION_COUNT),
            }
        )
        self.world = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if options:
            raise ValueError("scenario configuration is fixed at construction")
        chosen = seed if seed is not None else int(self.np_random.integers(0, 2**31))
        self.world = U.Episode(
            copy.deepcopy(self.state), self.scenario_key, self.periods, chosen, self.split
        )
        observation = encode(self.world.observation())
        return observation, {"action_mask": observation["action_mask"].copy()}

    def step(self, action):
        if self.world is None:
            raise ValueError("reset before step")
        if isinstance(action, bool) or not isinstance(action, (int, np.integer)):
            raise ValueError("action must be a discrete integer")
        if not self.action_space.contains(action):
            raise ValueError("action outside the discrete space")
        result = self.world.step(int(action))
        observation = encode(result["observation"])
        return (
            observation,
            result["reward"],
            result["terminated"],
            False,
            {"action_mask": observation["action_mask"].copy()},
        )

    def render(self):
        return str(self.world.observation() if self.world else "Not reset")
