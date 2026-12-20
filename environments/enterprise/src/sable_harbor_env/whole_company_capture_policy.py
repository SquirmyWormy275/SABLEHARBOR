"""Opt-in available-material capture rule over an unchanged learned Q table."""

from sable_harbor_env.whole_company import ACTIONS
from sable_harbor_env.whole_company_learning import policy_action


def capture_action(observation, rng, q):
    """Preserve the original draw; override only an available, legal capture."""
    chosen = policy_action(observation, "qlearning", rng, q)
    evidence = observation["evidence"]
    if (
        ACTIONS[chosen] == "cradle_bypass"
        and evidence
        and evidence["payload"]["cradle_available"]
        and observation["action_mask"][ACTIONS.index("capture")]
    ):
        return ACTIONS.index("capture")
    return chosen
