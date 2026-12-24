# Operating and strategic decisions in one episode

The unified environment connects seven operating businesses to the existing Company Paths
engine. Its purpose is to test decisions with shared financial consequences. A capital
payment changes the cash available to later operations; operating journals change the
company balances used by financing, covenants and subsequent decisions.

This implementation uses the existing declared-rule engine. It does not create new voting
thresholds, board seats, legal authority, personalities or unmeasured causal responses.
Public examples are newly authored **SCENARIO** inputs. They are not company history,
forecasts or evidence that a proposal is economically attractive.

In **v0.4.0**, the unified world advances to `unified-company-world-2` (checkpoint
format `sable-unified-company-q-3`), exposing `known_future_obligations_cents`,
per-book cash headroom and sufficiency flags in observations, machine-readable
`FailureCode` diagnostics, opt-in `mask_insolvent_proposals=True`, continuous
`evidence_stream` records, and non-positive reward bounds on failed episodes.
Historical v0.3.1 (`unified-company-world-1`) benchmark results remain preserved
unchanged.

## Start with a replayable example

```bash
python -m pip install './environments/enterprise[strategic,gym,server]'
sable-unified example --output unified-input.json
sable-unified run --input unified-input.json --periods 4 --output unified-trace.json
sable-unified replay --input unified-input.json --trace unified-trace.json
sable-unified train --input unified-input.json --periods 4 --episodes 200 --output unified-policy.json
sable-unified evaluate --input unified-input.json --periods 4 --policy qlearning --checkpoint unified-policy.json --seed 9000 --episodes 30
sable-unified evaluate --input unified-input.json --periods 4 --policy qlearning --checkpoint unified-policy.json --split stress --seed 9000 --episodes 30
```

The example includes one authored capital proposal. The reference policy preserves capital
and schedules operations; it does not select the proposal. To choose proposals interactively,
use `strategic.unified.Episode`, inspect `available_actions`, and pass an action to `step`.
Actions are identified by `sable-unified catalog`. Each proposal may be chosen once in its
authored month. `Begin monthly operations` ends that month's strategic decision phase.

For the strategic engine by itself, use `sable-strategic example`, `run`, `train`, `evaluate`
and `replay`. It accepts authored A1–A10 proposals: executive changes, line opening/closure,
capital projects, financing, reserve revisions, director changes, audit/control remediation
and related-party terms, as implemented by the original engine. Existing scenarios may
include exogenous shocks. The action catalog contains supplied proposals; it does not invent
a proposal for every supported action type.

## Use the Gymnasium interface

Install `[gym,strategic]` and instantiate
`sable_harbor_env.strategic.unified_gym.UnifiedCompanyEnv`. Call
`reset(seed=17)` and choose from the returned `action_mask`; `step(action)` follows
the Gymnasium contract. The adapter supports vector environments and fixed observation
dimensions. Numerical observations are a float view; native exports retain exact amounts.

## Shared state and accounting

An input includes `scenario`, authored `forks` and an explicit `integration` contract.
All seven businesses map one-to-one to their strategic line and original legal owner.
Operating integer cents convert exactly to strategic USD. The monthly order is authored
decisions, operating batch, strategic close; the adapter makes no claim about intramonth
daily scheduling.

Operating journals replace the mapped strategic plan flows. They are never added on top
of the same projected revenue and expense. Each imported row retains its source hash.
Strategic debt, capital projects, litigation, depreciation and unmapped line drivers retain
the original schedules. At-cost ARU/RWH internal transfers eliminate in consolidation.
Operating receivables, payables, deferred revenue, host obligations and inventory have
separate subledger accounts; native strategic AR/AP retain their own settlement schedules.

Every completed month feeds strategic cash back to each operating legal book through an
explicit control transfer. That offset is a subledger control balance, not a claim of new
equity issuance. Success requires operating controls, strategic invariants, all mapped
subledger balances and cash to reconcile, no failed covenants, and no unpaid due operating
obligations. Negative strategic cash produces a failed episode with a reason.

Authored revenue factors and wind-down fractions adjust the associated contract fees.
Closure or divestment holds new business while preserving prior claims, inventory, deferred
service and host obligations. Existing paid positions and contractual support costs remain;
no layoffs or productivity changes are inferred. Explicit additional strategic costs post
at their authored amounts. New A3 business lines retain their authored strategic drivers,
since the adapter does not invent a detailed operating workflow for a new industry.

Opening noncash operating balances require explicit carryforward records and are currently
rejected. Imported aggregate workforce or intercompany drivers are rejected where they
would duplicate the operating model. This prevents a plausible-looking report from
silently mixing incompatible company editions.

## Information, learning and evidence

Checkpoints bind the exact authored input, engine files, integration contract, action set,
horizon and evaluator. Resuming preserves the training seed and completed episode count.
Replay executes every action again and compares the complete export. A checkpoint from a
different scenario or modified engine is rejected.

Late-recorded neutral-driver regulatory penalties enter the episode when discovered.
Their correction journals retain the original accounting periods and the new recording
date, so earlier observations and historical snapshots stay unchanged. A delayed revision
to revenue multipliers or recurring costs requires authored correction journals and is
explicitly rejected by the current kernel. Same-month collections and intercompany
settlements execute at that month's close; they are not left in an expired schedule.

The default shared-company learner uses first-visit Monte Carlo returns: after each
episode it credits each visited state/action once with the full observed discounted
return (discount 0.99, update rate 0.2). This carries delayed cash consequences back
to earlier decisions. It keeps the existing observations, rewards, legal-action mask,
mixed train/stress curriculum and 25% reference-guided exploration. These assisted
training results do not demonstrate discovery without examples. The original one-step
Q learner remains available through `train --method online_q` for matched comparison.
The CLI policy name `qlearning` selects either learned table; the checkpoint and report
identify its actual method. Learned
evaluation uses the table and released state; it does not invoke the reference policy.
Operating seeds vary new synthetic evidence and amounts. Strategic split names do not
manufacture unseen economics: the authored strategic scenario is the same population.
Use learned-versus-random returns, output, failures and unseen-state counts alongside
completion. A high completion rate alone does not establish that learning improved decisions.

Checkpoint format `sable-unified-company-q-2` records the learning method. Resume
inherits it and rejects an explicitly different method. As with previous source-bound
releases, changing the runtime invalidates old bindings: keep format-1 policies with
their original release, or train afresh under the new release. Renaming a format or
recomputing a checksum is not a migration. The retained benchmark and failures remain
in [evaluation evidence](EVALUATION.md).

The liquidity component is an explicit evaluation objective. Avoiding investment can score
well under it; this is not investment advice, profit optimality or general managerial skill.
It counts each actual strategic cash movement once, including immediate decision payments
and cash already posted before an episode fails. Those changes sum to the monthly cash
change; moving a payment into the decision phase does not remove its reward consequence.
The environment does not train a language model or demonstrate transfer to a real company.

## Sources and product boundaries

- [Operating source audit](WHOLE_COMPANY_SOURCE_AUDIT.json): existing operational mechanisms
  and governing records, pinned by path and hash.
- [Strategic lineage](src/sable_harbor_env/strategic/SOURCE_LINEAGE.json): the original engine
  extraction, private/public boundary and explicit post-extraction corrections.
- [Operating guide](WHOLE_COMPANY.md): the businesses, evidence, actions and accounting.
- [Architecture](ARCHITECTURE.md): independent public software and private commercial Control.

Public software includes the reusable engine and new example inputs. Private Company Paths
calibration, authored scenarios and evaluator material stay in Alexandria. Its existing Team
experiments UI queues all supported environment families and stores policies, reports and
private inputs under workspace authority. The public CLI works without Alexandria.
