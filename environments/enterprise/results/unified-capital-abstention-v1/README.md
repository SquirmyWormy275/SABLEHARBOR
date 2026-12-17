# Optional-capital abstention on the delayed-cash benchmark

This opt-in policy tests one explicit prior: **decline the sole optional capital commitment on this synthetic card**. It retains the original first-visit Monte Carlo table and consumes its normal RNG draw. If that draw nominates action 38 (`A5-EXAMPLE-CAPITAL`) during a strategic decision, it selects legal action 37 (`BEGIN`) instead. Operating actions given the same observation/RNG, masks, economics, rewards, clocks, grades and journal contracts are unchanged. Later operating trajectories can differ after the earlier commitment changes.

This is not learned improvement or investment discrimination. The original reference scheduler also declines this proposal. The three original MC checkpoints are reused without training. Existing CLI/default policies remain unchanged; the separate selector and benchmark example are the opt-in entry points.

## Result and limitations

**Published completion improves 177/180 → 180/180; fresh completion improves 352/360 → 360/360.** All eleven original failures selected capital and exhausted the operating action budget before cash/subledger close. Abstention removes those eleven nominations; the other 529 paired traces are identical. Candidate cash/subledger failures, invalid actions, operating/strategic invariant failures and paired success losses are all zero.

| Population | Completion, original → abstention | Mean return, original → abstention | Mean steps, original → abstention |
|---|---:|---:|---:|
| Published regression | 177/180 → 180/180 | 7.402710 → 7.502412 | 144.455556 → 143.561111 |
| Fresh holdout | 352/360 → 360/360 | 7.352876 → 7.486355 | 143.800000 → 142.769444 |

Only the training-seed-42 table nominates capital in these final cases. Seed-0 and seed-17 cells are unchanged.

| Training seed 42 | Completion, original → abstention | Mean return, original → abstention |
|---|---:|---:|
| published / test | 28/30 → 30/30 | 7.468227 → 7.869835 |
| published / stress | 29/30 → 30/30 | 6.974597 → 7.171199 |
| fresh_holdout / test | 57/60 → 60/60 | 7.721987 → 8.021592 |
| fresh_holdout / stress | 55/60 → 60/60 | 6.520327 → 7.021595 |

Mean return still trails reference in every cell. The original reference completes all 60 published and 120 fresh cases; masked random completes 27/60 and 66/120; wait completes none. All are retained in the report and CSV.


The original published six learned cells and all reference, masked-random and wait baseline cells reproduce every historical per-case field, aggregate and trace set exactly. Published cases are regression evidence; the fresh operating holdout was untouched when the policy was chosen. Both use the same synthetic source generator.

No paired case loses completion, return or business output, or takes more steps. Unseen decision counts fall from 1,615 → 1,530 on published cases and 2,761 → 2,542 on fresh cases, but substantial unseen operating states remain.

**Cash regressions remain:** four changed cases have lower total terminal cash, and all eleven have a decrease in at least one book. SHI falls in published stress seed 9018 and fresh stress seed 2130000043. Published training-seed-42 stress mean total terminal cash falls 6063.063 → 6062.259 USD. Every changed case is shown below; unchanged books SHIH, PS and BST have zero delta.

| Population / split / operating seed | Δ SHI USD | Δ RWH USD | Δ ARU USD | Δ total USD |
|---|---:|---:|---:|---:|
| published / test / 9008 | +119.00 | -3.94 | +0.06 | +115.12 |
| published / test / 9014 | +22.63 | +1.48 | -7.92 | +16.19 |
| published / stress / 9018 | -8.44 | -7.84 | -7.84 | -24.12 |
| fresh_holdout / test / 2130000008 | +1.08 | -2.87 | -3.71 | -5.50 |
| fresh_holdout / test / 2130000038 | +15.29 | -1.07 | -0.20 | +14.02 |
| fresh_holdout / test / 2130000055 | +10.93 | +6.63 | -4.08 | +13.48 |
| fresh_holdout / stress / 2130000003 | +85.68 | -8.15 | -5.49 | +72.04 |
| fresh_holdout / stress / 2130000011 | +33.32 | -5.76 | +2.76 | +30.32 |
| fresh_holdout / stress / 2130000020 | +115.09 | -23.17 | -9.66 | +82.26 |
| fresh_holdout / stress / 2130000037 | +2.18 | +1.81 | -6.92 | -2.93 |
| fresh_holdout / stress / 2130000043 | -14.94 | -10.35 | -10.35 | -35.64 |


Shared operating cases across three training tables are dependent: 180 published policy evaluations are 30 cases per split, and 360 fresh evaluations are 60 cases per split, each reused across tables. These results do not establish statistical superiority, general investment quality, company profit or enterprise transfer. Completion is distinct from cash magnitude. Failed original cases end before cash/subledger close, so terminal cash differences are descriptive balances at different terminal states, not matched completed closes.

## Why no consensus arm is reported

[Static training-table analysis](static-vote-collapse.json) stepped zero episodes. There are 20 strategic keys shared by all three original tables; only four admit the sole optional capital proposal. Their counts of strict proposal-over-BEGIN votes are 0:3, 1:1, 2:0 and 3:0. An all-three-known unanimity guard would reject every proposal, including nonshared/unseen keys. With the original focal RNG draw preserved it is exactly this abstention ablation, so no separate ensemble arm is claimed or evaluated.

This proof is bound to the unchanged `PUBLIC-UNIFIED` scenario, its sole authored A5 proposal effective 2026-08-20, and the exact three archived tables. It does not establish that other investments or scenarios should be declined.

## Freeze and provenance

A fixed development rule and numeric gate preceded any development outcomes. Eighty new operating cases per split, 2120000000–2120000079, produced 477/480 → 480/480 completion, three paired gains and zero paired losses, invalid actions or invariant failures. Only three proposal nominations changed; the other 477 paired traces were identical. All three changed cases had lower RWH/ARU terminal cash, and two lower total terminal cash. [The self-contained selection record](development-selection.json) retains the exact gate, all six cell summaries, training/development/reserved-holdout identities and protocol digest. No alternate rule was selected or tuned.

Public precommit **1070ad2c** freezes the candidate, runner, original runtime, benchmark/card, historical results, development selection, checkpoint file/payload/Q identities and every final case. [Freeze](freeze.json) and [execution preflight](final/preflight.json) show all three checkpoints validated before any final case. Independent preflight review checked the same source and identities. No policy, table, source or evaluation population was changed after outcomes.

- Original published operating population: **9000–9029**, `test` and `stress`.
- Fresh operating holdout: **2130000000–2130000059**, `test` and `stress`.
- Original training: **200 episodes per checkpoint**, training RNG labels **0/17/42**, original mixed train/stress curriculum and reference-guided training exploration. These labels are not operating-case seeds. The exact 600 generated training seeds are retained in the freeze and disjoint from development and final populations. No training occurred in this comparison.
- Original checkpoint payloads: seed 0 `8b79d1d0…`, seed 17 `821f3b07…`, seed 42 `9e1417c3…`; complete file/payload/Q hashes and bindings are in the freeze. Existing [progress-study archive parts](../unified-progress-v1/archive-parts.json) retain their exact bytes; no duplicate checkpoint copies are added.
- Original runtime source bytes match revision `22214356c9bfc051c4cf6dfa1a8797ac31f2f8ff`. The original four-month July–October horizon and delayed-cash proposal mechanics remain unchanged.

## Use, reproduce and replay

Start from the root of a **full repository checkout**, in a fresh Python 3.11+ environment:

```bash
python -m pip install './environments/enterprise[strategic,gym,server,test]'
python environments/enterprise/examples/verify_capital_abstention_artifacts.py --directory environments/enterprise/results/unified-capital-abstention-v1
python -m pytest environments/enterprise/tests -q
```

The retained-only verifier opens no new cases. It checks all sources/checkpoints, every journal, original focal draws and permitted overrides, each policy association, every per-case field, aggregate, regression and historical equality. Full identical records share storage; matching historical journals reference their original archive bytes. New deterministic archives are each below 10 MiB.

To reproduce the already frozen comparison without training or overwriting evidence (retained run: Python 3.12.14):

```bash
abstention_run_dir="$(mktemp -d /tmp/capital-abstention-reproduction.XXXXXX)"
python environments/enterprise/examples/capital_abstention_benchmark.py --protocol environments/enterprise/results/unified-capital-abstention-v1/freeze.json --output "$abstention_run_dir/final"
```

For explicit opt-in use with one validated original checkpoint and the unchanged public scenario:

```python
from sable_harbor_env.strategic.capital_abstention import action

# Keep the original evaluation RNG across decisions. Use only the released
# observation and the source-validated original checkpoint's Q table.
chosen = action(observation, rng, checkpoint["q"])
```

[Full final report](final/report.json), [per-cell CSV](results.csv), [all changed pairs and regressions](summary.json) and [artifact hashes](artifacts.json) make the result reviewable without rerunning training. This closes a bounded synthetic completion gap under an explicit abstention prior; it does not change production or real-company authority.
