# Liquidity and delayed obligation survival

**A legal decision can leave the entity that must pay without enough cash.**
On the four-month task, the current first-visit Monte Carlo learner completes
**93.3–100% of standard and 96.7–100% of stress cases**, above masked random's
**43.3% / 46.7%**. Every learned checkpoint still trails the reference scheduler
on return, and seed 42 retains three action-budget failures. Earlier online-Q
results that lost to masked random remain published below.

[Current results](../results/unified-policy-v2.json) ·
[Frozen protocol](../results/unified-policy-v2-freeze.json) ·
[Capability matrix](capability-matrix.md) ·
[Shared-company model](../UNIFIED_COMPANY.md) ·
[Evaluation analysis](../EVALUATION.md)

## Fixed task and measures

Card contract: **liquidity-delayed-obligation-v1**, environment
`unified-company-world-1`, public scenario **PUBLIC-UNIFIED 1.0.0**, default
operating parameters. The shared strategic/operating episode starts at
**2026-06-30** and covers **July–October, four months**.
`A5-EXAMPLE-CAPITAL` is an optional proposal effective August 20: it schedules
**$2,000 of September capital cost in SHI**, payable with a **one-month lag in
October**. Ending in September misses this cash payment. The proposal, amounts
and dates are synthetic scenario inputs, not company financial history.

Primary measures are supported solvent completion (higher), explicit failure
counts (lower), and terminal cash in **SHI, the constrained legal book**. Success
requires all requested periods, the operating grade, reconciled strategic
invariants, no failed covenants or invalid commands, and no terminating failure.
Consolidated cash cannot silently fund
another legal book. Cash must be read alongside completion: retaining cash by
never closing a month is not success. Return is the declared evaluation reward,
not profit or a measure of investment skill.

- Final operating seeds: **9000–9029**, 30 each on `test` (standard) and `stress`.
  Every policy sees the same 60 cases; three training seeds do not make them
  180 independent cases. The strategic scenario is fixed across those seeds.
- Learners: **200 training episodes per seed 0, 17 and 42**, first-visit MC and
  matched online-Q ablation. Both retain the same observations, action mask,
  reward, mixed train/stress curriculum and 25% reference-guided exploration;
  evaluation has no reference fallback. MC uses alpha **0.2**, gamma **0.99**.
- Selection used training seed 17 and development seeds **7000–7009** on
  validation/stress. The [protocol was frozen](../results/unified-policy-v2-freeze.json)
  before final evaluation; the report retains source and diagnostic Q hashes.
- Baselines: reference, masked random, wait. In the shared-company API/CLI the
  policy name `random` means **masked random**.

## Current retained results

Cash is the mean of `episodes[*].cash_by_book_usd.SHI`, including failed episodes.
It is **terminal observed cash**, not necessarily October closing cash: an early
action-budget failure may never reach the payment month. Values are USD, rounded
to cents; success counts are out of 30 per split.

| Policy | Standard success | Stress success | Standard SHI cash | Stress SHI cash |
|---|---:|---:|---:|---:|
| Reference | 30/30 | 30/30 | $1,121.22 | $1,117.41 |
| Masked random | 13/30 | 14/30 | -$45.90 | $12.28 |
| MC, seed 0 | 30/30 | 30/30 | $1,118.46 | $1,102.19 |
| MC, seed 17 | 30/30 | 30/30 | $1,117.44 | $1,113.08 |
| MC, seed 42 | 28/30 | 29/30 | $1,109.12 | $1,113.06 |
| Online Q, seed 0 | 2/30 | 10/30 | $814.29 | $949.59 |
| Online Q, seed 17 | 8/30 | 8/30 | $946.83 | $1,082.60 |
| Online Q, seed 42 | 0/30 | 0/30 | $812.00 | $948.60 |
| Wait | 0/30 | 0/30 | $1,000.00 | $1,000.00 |

Failures below are **SHI cash exhaustion / operating action-budget exhaustion**.
The retained policies have no other reported failure reason and all make zero
invalid commands. A legal-action mask therefore does not guarantee solvency or
completion.

| Policy | Standard failures: cash / budget | Stress failures: cash / budget |
|---|---:|---:|
| Reference | 0 / 0 | 0 / 0 |
| Masked random | 17 / 0 | 16 / 0 |
| MC, seed 0 | 0 / 0 | 0 / 0 |
| MC, seed 17 | 0 / 0 | 0 / 0 |
| MC, seed 42 | 0 / 2 | 0 / 1 |
| Online Q, seed 0 | 4 / 24 | 2 / 18 |
| Online Q, seed 17 | 2 / 20 | 0 / 22 |
| Online Q, seed 42 | 4 / 26 | 2 / 28 |
| Wait | 0 / 30 | 0 / 30 |

MC mean returns span **7.468–7.946 standard / 6.903–7.182 stress**, above masked
random's **5.011 / 4.329**, but below reference **8.116 / 7.355**. MC seeds 0 and
17 and the reference decline the capital proposal in every retained final case.
MC seed 42 selects it in its two standard and one stress failures, but those
episodes exhaust the operating action budget before the later cash close;
they are not recorded cash-exhaustion failures. Masked random selects it in
17 / 16 cases, all of which fail the SHI cash constraint.

The challenge remains: **naive learners can exhaust the entity that has to pay**.
The current MC result is a measured improvement on this fixed scenario, not
evidence that the historical weakness has vanished for all learners or horizons.

## Historical negative result

The retained [four-month online-Q report](../results/unified-company-v1.json)
used **40 training episodes**, seeds 0/17/42, and only **5000–5009** for each
test/stress batch. Standard success was **10%, 0%, 20%**; stress was
**0%, 0%, 20%**, below masked random's **60% / 70%** and reference **100% / 100%**.
This older learner, budget and population must not be relabeled as the current
MC result. Its [three-month companion](../results/unified-company-v1-three-month.json)
ends before the capital payment and is not evidence of surviving that obligation.
Historical results belong to source
`0103f899187e4852134352a59aac4dd1948eb285`; old checkpoint bindings are not a
format migration or a reproduction of the current source.

## Observation, action and replay contract

The native episode alternates released strategic decisions and operating
commands in one shared state. Its observation exposes available proposals,
visible balances, per-book available cash and the operating observation;
future candidates and latent operating outcomes are withheld.
[`UnifiedCompanyEnv`](../src/sable_harbor_env/strategic/unified_gym.py) has
**102 discrete action slots**: 37 operating commands, one begin-operations
command and 64 fixed proposal slots. The mask enables a proposal only when the
native observation releases it. Fixed unused slots do not reveal future counts.

The Gym observation is a Dict containing `operating` (the operating feature
vector), `phase`, `month`, `balances` (visible strategic account totals plus
other debit/credit totals), `cash_available_cents` (six books), and `action_mask`.
Operating money features and per-book cash use **cents**; strategic `balances`
use **USD**. Exact feature and account orders are defined in the linked adapter
and the [operating contract](transactional-integrity.md#observation-action-and-replay-contract).
The mask guarantees currently visible eligibility, not future liquidity.

Reward combines operating-world-2 action rewards, monthly consolidated cash
change divided by opening cash, **-0.25 per new failed covenant**, and terminal
**+1 for reconciled solvent completion / -1 otherwise**. Full replay binds
source/input/edition, actions, traces and grade. `sable-unified replay --trace TRACE.json`
verifies a native export; a benchmark trace hash is not a measured replay rate.
Source, scenario, role, timing, observation, action, accounting or reward changes
require a new comparison contract, even when a human-readable world name stays
the same.

## Reproduce and compare

From a public checkout, use Python 3.11+ and install
`python -m pip install './environments/enterprise[strategic]'`.
Python **3.12.14** generated the retained report. This invocation checks the
frozen protocol, trains both methods at all three seeds, saves six checkpoints,
and evaluates every listed policy on both final populations:

```bash
python environments/enterprise/examples/unified_policy_benchmark.py --mode final --freeze-from environments/enterprise/results/unified-policy-v2-freeze.json --methods online_q first_visit_mc --baseline-method online_q --episodes 200 --output /tmp/liquidity-delayed-obligation-v1.json --checkpoint-dir /tmp/liquidity-delayed-obligation-v1-checkpoints
```

No credentials, private scenarios or Alexandria are needed. Use a fresh output
directory. Individual baselines are available through `sable-unified evaluate
--policy reference` or `--policy random`, adding `--seed 9000 --episodes 30
--periods 4 --split test` (or `stress`). The full benchmark invocation retains
richer per-episode evidence than the compact CLI evaluation.

For your own policy, use the same native/Gym information and 60 cases, disclose
all training/selection budgets, and emit the runner's per-episode and aggregate
JSON shapes: success, return, steps, invalid commands, failure, proposals selected,
per-book cash, grades and trace hashes. Publish a new result and source/checkpoint
identities beside the baseline. Compare failure reasons and constrained-book
cash alongside completion and return; timestamps, durations and output paths
are not semantic equality criteria. The frozen runner reproduces the two
published methods; a new policy needs its own adapter and disclosed protocol,
not edits to this frozen result or the withheld-at-selection claim.

## Version and non-claims

The current package is **0.3.1**, release
[environment-v0.3.1](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.3.1),
source **22214356c9bfc051c4cf6dfa1a8797ac31f2f8ff**. The report records all eleven
runtime source hashes, benchmark hash, protocol hash and checkpoint/Q hashes.
It uses checkpoint format `sable-unified-company-q-2`, operating world 2 and
strategic engine `alexandria-company-paths/2`. Scenario input SHA-256 is
`9cbf1edfe7e1b5c73741cf98b3ab7e22ac93cd56166a23116ac8bb998ec85205`.
The binding's separate `source_commit` identifies scenario provenance, not the
package release commit.

Thirty cases per split are small and public. A 30/30 result has a Wilson 95%
interval of about **88.6–100%**. These results do not establish statistical
superiority, unseen strategic economics, profitable investment choice, language
understanding, learning without demonstrations or real-company transfer. This
finite reward can favor declining an investment; reference is not an optimality
proof. No aggregate replay-match or evidence-completeness rate is claimed.

Freeze this card's population and observation/action, reward and grading
semantics. Changes require a new card version and matched result file; retain
the current and historical reports rather than overwriting them.
