import copy
import random

import pytest

gym = pytest.importorskip("gymnasium")
np = pytest.importorskip("numpy")
pytest.importorskip("pydantic")

check_env = pytest.importorskip("gymnasium.utils.env_checker").check_env
U = pytest.importorskip("sable_harbor_env.strategic.unified")
adapter = pytest.importorskip("sable_harbor_env.strategic.unified_gym")
ACTION_COUNT = adapter.ACTION_COUNT
BALANCE_ACCOUNTS = adapter.BALANCE_ACCOUNTS
UnifiedCompanyEnv = adapter.UnifiedCompanyEnv
encode = adapter.encode


def assert_same(left, right):
    assert set(left) == set(right)
    for key in left:
        np.testing.assert_array_equal(left[key], right[key])


def test_gym_checker_and_repeatable_reset():
    env = UnifiedCompanyEnv(periods=1)
    check_env(env, skip_render_check=True)
    first, _ = env.reset(seed=17)
    env.step(U.BEGIN)
    repeated, _ = env.reset(seed=17)
    assert_same(first, repeated)
    assert env.observation_space.contains(repeated)


def test_native_episode_mask_and_outcome_match():
    env = UnifiedCompanyEnv(periods=3, split="test")
    observed, info = env.reset(seed=17)
    native = U.Episode(U.unified_example(), periods=3, seed=17, split="test")
    rng = random.Random(17)
    while not native.terminated:
        assert np.flatnonzero(observed["action_mask"]).tolist() == native.available()
        np.testing.assert_array_equal(info["action_mask"], observed["action_mask"])
        action = U.action_for(native, "reference", rng)
        result = native.step(action)
        observed, reward, terminated, truncated, info = env.step(np.int64(action))
        assert env.observation_space.contains(observed)
        assert_same(observed, encode(result["observation"]))
        assert reward == result["reward"]
        assert terminated == result["terminated"] and not truncated
    assert not observed["action_mask"].any()
    assert env.world.export() == native.export()
    assert native.grade()["success"]


def test_vector_environment_preserves_individual_masks_and_seeded_state():
    vector = gym.vector.SyncVectorEnv(
        [lambda: UnifiedCompanyEnv(periods=1), lambda: UnifiedCompanyEnv(periods=1)]
    )
    observations, info = vector.reset(seed=123)
    assert observations["action_mask"].shape == (2, ACTION_COUNT)
    assert np.array_equal(observations["action_mask"], info["action_mask"])
    actions = [int(np.flatnonzero(mask)[0]) for mask in observations["action_mask"]]
    next_observations, rewards, terminated, truncated, info = vector.step(actions)
    assert next_observations["operating"].shape[0] == 2
    assert np.array_equal(next_observations["action_mask"], info["action_mask"])
    assert rewards.shape == terminated.shape == truncated.shape == (2,)
    for _ in range(U.W.HORIZON):
        next_observations, _, terminated, _, _ = vector.step([U.W.ACTIONS.index("wait")] * 2)
    assert terminated.all()
    assert not next_observations["action_mask"].any()
    reset_observations, _, terminated, _, reset_info = vector.step([0, 0])
    assert not terminated.any()
    assert (reset_observations["phase"] == 0).all()
    assert reset_observations["action_mask"][:, U.BEGIN].all()
    assert np.array_equal(reset_observations["action_mask"], reset_info["action_mask"])
    vector.close()


def test_encoding_uses_released_state_and_fixed_future_proposal_slots():
    body = U.unified_example()
    changed = copy.deepcopy(body)
    proposal = next(iter(changed["forks"].values()))[0]
    proposal["payload"]["phases"][0]["budget"] = "9000"
    first = UnifiedCompanyEnv(body, periods=3)
    second = UnifiedCompanyEnv(changed, periods=3)
    left, _ = first.reset(seed=17)
    right, _ = second.reset(seed=17)
    assert_same(left, right)
    assert first.action_space == second.action_space
    without_proposals = copy.deepcopy(body)
    without_proposals["forks"] = {}
    third = UnifiedCompanyEnv(without_proposals, periods=3)
    empty_future, _ = third.reset(seed=17)
    assert_same(left, empty_future)
    assert first.action_space == third.action_space
    first.world.operating._latent["assay_pass"] = not first.world.operating._latent["assay_pass"]
    assert_same(left, encode(first.world.observation()))
    public = first.world.observation()
    public["balances"]["SCENARIO_ASSET"] = "12.50"
    public["balances"]["SCENARIO_LIABILITY"] = "-3.25"
    encoded = encode(public)
    assert encoded["balances"][len(BALANCE_ACCOUNTS) :].tolist() == [12.5, -3.25]


def test_masked_slot_denial_and_invalid_action_types():
    env = UnifiedCompanyEnv(periods=1)
    with pytest.raises(ValueError, match="reset before"):
        env.step(U.BEGIN)
    obs, _ = env.reset(seed=17)
    disabled = int(np.flatnonzero(obs["action_mask"] == 0)[-1])
    _, reward, terminated, _, _ = env.step(disabled)
    assert reward == -0.15 and not terminated
    assert env.world.invalid == 1
    for invalid in (True, 1.25, -1, ACTION_COUNT):
        with pytest.raises(ValueError, match="action"):
            env.step(invalid)
