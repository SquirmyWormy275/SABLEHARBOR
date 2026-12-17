"""Explicit optional-capital abstention prior for the unchanged public card."""

from sable_harbor_env.strategic import unified as U

OPTIONAL = U.BEGIN + 1
EVENT_ID = "A5-EXAMPLE-CAPITAL"


def action(observation, rng, q):
    """Consume the original focal MC draw, then abstain only from capital."""
    options = observation["available_actions"]
    row = q.get(U.qkey(observation), [0.0] * (OPTIONAL + 1))
    best = max(row[i] for i in options)
    chosen = rng.choice([i for i in options if row[i] == best])
    if observation["phase"] == "decisions":
        if U.BEGIN not in options or not set(options) <= {U.BEGIN, OPTIONAL}:
            raise ValueError("Abstention is bound to the original public action domain")
        for proposal in observation["proposals"]:
            if proposal["action"] != OPTIONAL or proposal["event_id"] != EVENT_ID:
                raise ValueError("Unexpected proposal outside the frozen public card")
        if chosen == OPTIONAL:
            return U.BEGIN
    return chosen
