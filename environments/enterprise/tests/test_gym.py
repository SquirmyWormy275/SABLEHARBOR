import numpy as np
from gymnasium.utils.env_checker import check_env

from sable_harbor_env.gym_env import InvoiceReviewEnv


def test_gym_contract_and_seeded_reset():
    env = InvoiceReviewEnv()
    check_env(env, skip_render_check=True)
    first, info = env.reset(seed=42)
    env.step(0)
    second, again = env.reset(seed=42)
    assert np.array_equal(first, second) and info == again
    assert env.observation_space.contains(first)
