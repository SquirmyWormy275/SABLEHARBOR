import copy
import json

import pytest

from sable_harbor_env.engine import ACTIONS, MAX_STEPS, Episode, digest, replay
from sable_harbor_env.learning import evaluate, load_checkpoint, run_episode, train


def test_all_generated_worlds_are_solvable_by_observed_evidence():
    for split in ("train", "validation", "test", "stress"):
        for seed in range(100):
            episode = run_episode(seed, split, "evidence")
            assert episode.grade["success"], (split, seed, episode.export())
            assert episode.grade["journal_balanced"]
            assert episode.day <= MAX_STEPS
            assert replay(json.loads(json.dumps(episode.export()))).head == episode.head


def test_disjoint_split_inputs_and_no_actor_truth():
    assert (
        len(
            {
                digest(Episode(10, split).manifest)
                for split in ("train", "validation", "test", "stress")
            }
        )
        == 4
    )
    for seed in range(30):
        episode = Episode(seed)
        obs = episode.observation()
        assert obs["features"][:3] == [0, 0, 0]
        assert obs["records"] == {}
        assert not {"seed", "split", "grade", "scenario", "expected_disposition"} & obs.keys()
        assert obs["action_mask"] == [1] * len(ACTIONS)


def test_correct_guess_without_evidence_does_not_pass():
    for seed in range(100):
        e = Episode(seed)
        e.step(4)
        assert not e.grade["success"]
        assert not e.grade["evidence_supported"]
        assert len(e.journals) == 1
        assert sum(x["debit_minor"] - x["credit_minor"] for x in e.journals[0]["lines"]) == 0
        with pytest.raises(ValueError, match="ended"):
            e.step(4)


def test_evidence_delay_and_repeated_requests_consume_budget():
    e = next(Episode(s) for s in range(100) if Episode(s).scenario.available_days[0] == 3)
    e.step(0)
    assert "purchase_order" not in e.observation()["records"]
    assert e.observation()["pending_requests"] == ["purchase_order"]
    result = e.step(0)
    assert result["info"]["invalid_action"] and result["reward"] == -0.1
    e.step(3)
    assert e.observation()["records"]["purchase_order"]["status"] == "available"


def test_input_validation_and_observation_copies():
    for seed in (-1, True, 2**31, 1.5):
        with pytest.raises(ValueError):
            Episode(seed)
    e = Episode()
    for action in (-1, True, 7, "approve"):
        with pytest.raises(ValueError):
            e.step(action)
    assert e.day == 0
    for action in (0, 1, 2):
        e.step(action)
    obs = e.observation()
    obs["records"].clear()
    assert e.observation()["records"]


def test_replay_rejects_tampering_even_with_recomputed_outer_hash():
    record = run_episode(5, "test", "evidence").export()
    for field in ("grade", "journals", "manifest", "events"):
        changed = copy.deepcopy(record)
        changed[field] = {} if field != "events" else []
        changed["sha256"] = digest({k: v for k, v in changed.items() if k != "sha256"})
        with pytest.raises(ValueError):
            replay(changed)


def test_seeded_learning_improves_over_random_on_unseen_inputs():
    checkpoint = train(seed=17, episodes=12000)
    q = load_checkpoint(json.loads(json.dumps(checkpoint)))
    trained = evaluate(policy="qlearning", q=q, start_seed=5000, episodes=200)
    random = evaluate(policy="random", start_seed=5000, episodes=200)
    assert trained["success_rate"] > random["success_rate"] + 0.40
    assert trained["success_rate"] >= 0.75
    assert train(seed=3, episodes=30) == train(seed=3, episodes=30)
    checkpoint["q"][next(iter(q))][0] += 1
    with pytest.raises(ValueError, match="checksum"):
        load_checkpoint(checkpoint)


def test_baselines_and_budget():
    assert evaluate(policy="wait", episodes=3)["success_rate"] == 0
    assert evaluate(policy="evidence", episodes=100)["success_rate"] == 1
    e = run_episode(0, "test", "wait")
    assert e.terminated and not e.truncated and e.day == MAX_STEPS
    assert not e.grade["success"]
