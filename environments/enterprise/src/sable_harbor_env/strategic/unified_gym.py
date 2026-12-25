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

from . import procedural as P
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
        "known_future_obligations_cents": np.asarray(
            [observation["known_future_obligations_cents"][book] for book in U.W.BOOKS],
            dtype=np.float64,
        ),
        "cash_headroom_cents": np.asarray(
            [observation["cash_headroom_cents"][book] for book in U.W.BOOKS], dtype=np.float64
        ),
        "cash_sufficient_by_book": np.asarray(
            [int(observation["cash_sufficient_by_book"][book]) for book in U.W.BOOKS],
            dtype=np.int8,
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
        mask_insolvent_proposals=False,
        mask_mode="full",
        procedural=False,
        difficulty="standard",
        procedural_overrides=None,
        render_mode=None,
    ):
        self.procedural = bool(procedural)
        self.difficulty = difficulty
        self.procedural_overrides = procedural_overrides
        self.scenario_key, self.periods, self.split = scenario_key, periods, split
        self.mask_insolvent_proposals = bool(mask_insolvent_proposals)
        self.mask_mode = mask_mode
        self.render_mode = render_mode
        if render_mode not in (None, "ansi"):
            raise ValueError("supported render mode is ansi")
        if self.procedural:
            self.state = P.generate_strategic_scenario(
                0,
                split=split,
                periods=periods,
                difficulty=difficulty,
                overrides=procedural_overrides,
            )
            probe_key = self.state["scenario"]["scenario_id"]
        else:
            self.state = U._body(state) if state is not None else U.unified_example()
            probe_key = scenario_key
        probe = U.Episode(
            self.state,
            probe_key,
            periods,
            0,
            split if split != "ood" else "stress",
            mask_insolvent_proposals=self.mask_insolvent_proposals,
            mask_mode=self.mask_mode,
        ).observation()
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
                "known_future_obligations_cents": spaces.Box(
                    -bound, bound, shape=(len(U.W.BOOKS),), dtype=np.float64
                ),
                "cash_headroom_cents": spaces.Box(
                    -bound, bound, shape=(len(U.W.BOOKS),), dtype=np.float64
                ),
                "cash_sufficient_by_book": spaces.MultiBinary(len(U.W.BOOKS)),
                "action_mask": spaces.MultiBinary(ACTION_COUNT),
            }
        )
        self.world = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if options:
            raise ValueError("scenario configuration is fixed at construction")
        chosen = seed if seed is not None else int(self.np_random.integers(0, 2**31))
        if self.procedural:
            state = P.generate_strategic_scenario(
                chosen,
                split=self.split,
                periods=self.periods,
                difficulty=self.difficulty,
                overrides=self.procedural_overrides,
            )
            key = state["scenario"]["scenario_id"]
            op_split = "stress" if self.split == "ood" else self.split
        else:
            state = copy.deepcopy(self.state)
            key = self.scenario_key
            op_split = self.split
        self.world = U.Episode(
            state,
            key,
            self.periods,
            chosen,
            op_split,
            mask_insolvent_proposals=self.mask_insolvent_proposals,
            mask_mode=self.mask_mode,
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
