"""Opt-in tie-breaking for an unchanged unified-company learned Q table.

This uses only the released observation. It does not consult reference actions,
future payments, hidden operating facts, seed identity or evaluator grades.
Equal values are not evidence that an optional commitment is worthwhile: begin
operations instead. During operations, avoid wait only when another best-valued
legal action exists. A uniquely preferred proposal or wait remains selectable.
The original runtime selector, training curriculum and checkpoint stay unchanged.
"""

from . import unified as U

VERSION = "unified-progress-ties-1"


def action_for(observation, rng, q):
    options = observation["available_actions"]
    if not options:
        raise ValueError("nonterminal observation must offer a legal action")
    row = q.get(U.qkey(observation))
    values = {action: row[action] if row is not None else 0.0 for action in options}
    best = max(values.values())
    tied = [action for action in options if values[action] == best]
    if len(tied) == 1:
        return rng.choice(tied)
    if observation["phase"] == "decisions" and U.BEGIN in tied:
        return rng.choice([U.BEGIN])
    wait = U.W.ACTIONS.index("wait")
    if observation["phase"] == "operations" and len(tied) > 1 and wait in tied:
        tied.remove(wait)
    return rng.choice(tied)
