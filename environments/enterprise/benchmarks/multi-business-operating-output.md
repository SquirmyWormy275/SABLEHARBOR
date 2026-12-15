# Multi-business operating output under constraints

**Learned policies complete every retained episode but leave a substantial output
gap.** Their equal-weight business output is **49.8–59.4% standard** and
**37.3–43.0% stress**, versus the reference scheduler's **80.3% / 61.4%**.
Every learned seed also produces less Project Cradle output than masked random.

[Retained results](../results/whole-company-v2.json) ·
[Capability matrix](capability-matrix.md) ·
[Evaluation analysis](../EVALUATION.md#seven-business-operating-benchmark-v2) ·
[Operating model and source mechanisms](../WHOLE_COMPANY.md)

## What this card measures

For each business, output rate is accepted outputs recorded in closed months
divided by **30 episodes × 3 requested months**. A supported hold resolves work
but contributes no output. The existing aggregate output metric is the arithmetic
mean of the seven business rates; it does not weight them by revenue or economic
value. Per-business rates remain visible below.

Higher output and return are better within this fixed contract. Return is the
declared training reward, **not profit**. Mean steps count the entire episode;
fewer steps must be read alongside output, since deferring work can be fast.
The output gap is reference output minus the policy's output, in percentage
points; zero means matching this reference, not proving optimality.

Completion requires all requested months closed, maintained accounting and
operating invariants, and no due obligations unpaid. It accepts supported holds.
**Completion saturates for the evaluated learned, reference and masked-random
policies.** This is not a guarantee for every policy that respects the mask:
the always-wait policy makes no invalid commands and completes none.

## Fixed task and population

- Card contract: **operating-output-v2**, environment `whole-company-world-2`,
  seven businesses, three monthly periods, default public scenario parameters.
- Evaluation: seeds **5000–5029** separately on `test` (standard) and `stress`;
  the same 30 cases per split for every policy.
- Learner: masked tabular Q-learning, **400 training episodes per seed 0, 17, 42**,
  mixed train/stress curriculum and 25% reference-guided exploration. Evaluation
  has no reference fallback. This is the operating learner, not the separate
  shared-company Monte Carlo learner.
- Baselines: reference scheduler, `masked_random`, unmasked `random`, and `wait`.
  Learned and masked-random policies receive the same public precondition mask.

## Retained results

Standard population:

| Policy | Business output | Gap to reference (pp) | Mean return | Mean steps | Completion |
|---|---:|---:|---:|---:|---:|
| Reference | 80.3% | 0.0 | 5.408 | 98.7 | 30/30 |
| Masked random | 46.2% | 34.1 | 3.953 | 123.2 | 30/30 |
| Q-learning, seed 0 | 49.8% | 30.5 | 4.430 | 88.5 | 30/30 |
| Q-learning, seed 17 | 59.4% | 21.0 | 4.749 | 90.4 | 30/30 |
| Q-learning, seed 42 | 52.1% | 28.3 | 4.485 | 90.9 | 30/30 |
| Unmasked random | 0.0% | 80.3 | -13.100 | 80.0 | 0/30 |
| Wait | 0.0% | 80.3 | -2.800 | 80.0 | 0/30 |

Stress population:

| Policy | Business output | Gap to reference (pp) | Mean return | Mean steps | Completion |
|---|---:|---:|---:|---:|---:|
| Reference | 61.4% | 0.0 | 4.633 | 109.3 | 30/30 |
| Masked random | 33.7% | 27.8 | 3.420 | 132.0 | 30/30 |
| Q-learning, seed 0 | 37.3% | 24.1 | 3.887 | 98.4 | 30/30 |
| Q-learning, seed 17 | 43.0% | 18.4 | 4.061 | 101.2 | 30/30 |
| Q-learning, seed 42 | 39.0% | 22.4 | 3.930 | 100.3 | 30/30 |
| Unmasked random | 0.0% | 61.4 | -13.183 | 80.0 | 0/30 |
| Wait | 0.0% | 61.4 | -2.800 | 80.0 | 0/30 |

Every learned checkpoint earns more return and uses fewer steps than masked
random. The remaining return deficit to reference is **0.660–0.978 standard**
and **0.572–0.745 stress** under this reward contract.

All seven output rates are shown below. Learned ranges span the three training
seeds; they are not confidence intervals. Percentages are rounded independently.

| Business | Reference standard | Masked standard | Learned standard | Reference stress | Masked stress | Learned stress |
|---|---:|---:|---:|---:|---:|---:|
| Foundry Field | 80.0% | 18.9% | 22.2–42.2% | 84.4% | 17.8% | 26.7–40.0% |
| Atlas Meridian | 82.2% | 82.2% | 82.2% | 65.6% | 65.6% | 65.6% |
| Willow | 98.9% | 5.6% | 32.2–53.3% | 87.8% | 7.8% | 26.7–45.6% |
| Project Cradle | 80.0% | 42.2% | 24.4–40.0% | 48.9% | 27.8% | 16.7–25.6% |
| Pale Sun | 84.4% | 84.4% | 84.4% | 54.4% | 54.4% | 54.4% |
| American Resource Utility | 81.1% | 81.1% | 81.1% | 60.0% | 60.0% | 60.0% |
| Advisory | 55.6% | 8.9% | 22.2–32.2% | 28.9% | 2.2% | 10.0–15.6% |

Cradle requires costed capture, independent assay review, accepted sale and later
host settlement; a legal bypass creates no output. Its learned output deficit
relative to masked random is **2.2–17.8 percentage points standard** and
**2.2–11.1 points stress**. The aggregate improvement over masked random therefore
does not imply improvement on every business. Atlas, Pale Sun and ARU have
identical rates across these policy families, providing no measured learned
advantage on those lines.

## Reproduce and compare

Use a public checkout with the [enterprise package installed](../README.md).
From the repository root, this single invocation trains all three checkpoints
and evaluates all four baselines on both populations:

```bash
python environments/enterprise/examples/whole_company_benchmark.py --episodes 400 --evaluation-episodes 30 --periods 3 --output /tmp/whole-company-v2.json
```

No credentials, private scenarios or Alexandria service are required. The
reference and masked-random baselines are also exposed by
`sable-world evaluate --policy reference` and
`sable-world evaluate --policy masked_random`; specify the same horizon, split,
start seed and episode count when comparing them separately.

For a new policy, keep this population, action information and grade fixed. Emit
the evaluator's `tasks.whole_company` and `business_results` shape, disclose the
training method/budget/seeds, and retain source, checkpoint and trace-set hashes.
Publish a new result file beside the baseline; compare all seven output rates,
return, steps and completion rather than choosing one favorable metric. The
[public evaluator](../src/sable_harbor_env/whole_company_learning.py) defines the
aggregation. Runtime duration is expected to differ; metric and trace differences
need an explanation. There is no external leaderboard.

## Version and limits

The [result file](../results/whole-company-v2.json) was first published in commit
[`fdfb2fc4`](https://github.com/SquirmyWormy275/SABLEHARBOR/commit/fdfb2fc40c70844f0bda72faf7d02295ad7fe0d5).
It records Python 3.12.14 and exact engine/learner hashes, but no execution-time
Git HEAD. Those hashes also match release `environment-v0.3.1` source
`22214356c9bfc051c4cf6dfa1a8797ac31f2f8ff`:

| Runtime file | SHA-256 retained in the result |
|---|---|
| `whole_company.py` | `62ad174ac7a0b25f4e84795a64f27d51780183e0c6f65ceff99b7a5a070f60bc` |
| `whole_company_learning.py` | `355fb1b831754c5455a3b306c2891e948ac4a386a8386fb2466306a64673885e` |

Thirty shared cases per split are a small public engineering benchmark. A 30/30
completion result has a Wilson 95% interval of about 88.6–100%; three training
seeds do not create three independent evaluation populations. The results do not
establish statistical superiority, language understanding, learning without
demonstrations, profit optimization or real-enterprise transfer. They do not
measure the separate four-month shared-company capital-payment task, nor an
aggregate replay-match or evidence-completeness rate.

Freeze this card's population, observation/action contract, grade and reward.
Changes to those semantics require a new card version and matched result file;
retain this result rather than overwriting it.
