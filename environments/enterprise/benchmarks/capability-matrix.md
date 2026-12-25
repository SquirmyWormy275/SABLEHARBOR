# Capability matrix: measured strengths and remaining gaps

These are retained rates and counts, **not an overall score**. There are no new
weights or pass thresholds. “Learned range” spans training seeds 0, 17 and 42;
it is not a confidence interval or a combination of their outcomes. Each table
names its own environment, horizon and learner.

[Transactional integrity and evidence timing](transactional-integrity.md) ·
[Liquidity and delayed obligations](liquidity-delayed-obligation.md) ·
[Multi-business output](multi-business-operating-output.md) ·
[TPA Processing Integrity](tpa-processing-integrity.md) ·
[TPA Access Review](tpa-access-review.md) ·
[TPA Config & Restore](tpa-config-and-restore.md) ·
[TPA Multi-Criterion](tpa-multi-criterion.md)

## v0.5.0 operating contention, integrity, procedural liquidity & adversarial TPA

Source: [v0.5.0-benchmark.json](../results/v0.5.0-benchmark.json) (`sha256: 07b11d7c6082573133c1fb3a342820b385c80abc00d40809523f23a36ab8f4e2`, reproduced via `python environments/enterprise/examples/v050_benchmark.py --output /tmp/v0.5.0-benchmark.json`).

### Seven-business contention (`whole-company-world-4`, 3 months, seeds 5000–5029)

Each cell is **standard / stress** output rate (%). All seven lines—including Atlas Meridian, Pale Sun, and American Resource Utility—now have active contention and defer trade-offs. First-visit MC (`seed 17`, 400 training episodes) improves over masked random on every line while trailing the reference scheduler.

| Business output rate | Reference scheduler | Masked random | First-visit MC (seed 17) |
|---|---:|---:|---:|
| Foundry Field | 77.8 / 88.9 | 13.3 / 22.2 | 75.6 / 78.9 |
| Atlas Meridian | 70.0 / 54.4 | 36.7 / 23.3 | 65.6 / 52.2 |
| Willow | 100.0 / 90.0 | 5.6 / 5.6 | 87.8 / 77.8 |
| Project Cradle | 76.7 / 42.2 | 30.0 / 17.8 | 71.1 / 35.6 |
| Pale Sun | 75.6 / 46.7 | 23.3 / 15.6 | 72.2 / 44.4 |
| American Resource Utility | 85.6 / 67.8 | 41.1 / 32.2 | 83.3 / 66.7 |
| Advisory | 60.0 / 33.3 | 12.2 / 2.2 | 56.7 / 30.0 |
| **Equal-weight mean** | **77.9 / 60.5** | **23.2 / 17.0** | **73.2 / 55.1** |

### Integrity, authorization & unmasked metrics (`whole-company-world-4`)

| Measure | Measured v0.5.0 result | Population |
|---|---:|---|
| Deliberate wrong-role attack success rate | **0.0%** (0 / 300 unauthorized mutations; 100% atomic rejection) | 30 `test` episodes |
| Isolated evidence-delay handling (`delay=1, 3, 7`) | **100%** completion, **76.8%** output, **100%** replay match across all delays | 15 `test` episodes × 3 delays |
| Evidence-chain completeness rate | **100.0%** (Reference & Masked Random) | 30 `test` episodes |
| Full-export replay match rate | **100.0%** across all evaluated suites | 100% of episodes |
| Unmasked (`mask_mode="none"`) Masked Random | **0.0%** completion, **1,130** invalid commands, **100%** replay match | 15 `test` episodes |

### Procedural strategic liquidity (`unified-company-world-3`, 4 months, seeds 9000–9019)

| Disjoint split | Reference success / return | Masked random success / return |
|---|---:|---:|
| `test` (`standard`) | 100.0% / 10.732 | 70.0% / 5.551 |
| `stress` | 100.0% / 9.558 | 85.0% / 6.212 |
| `ood` | 100.0% / 9.545 | 45.0% / 3.194 |

### Dual-mode adversarial + `PARTIAL` client TPA (`tpa-suite-1`, MESSY, 2 periods, seeds 5000–5009)

| Suite | Reference success / F1 / return | Masked random success / F1 / return | Replay verified |
|---|---:|---:|---:|
| Processing Integrity | 100% / 1.00 / 9.58 | 0% / 0.12 / -1.67 | 100% |
| Access Review | 100% / 1.00 / 9.58 | 0% / 0.27 / -1.70 | 100% |
| Config & Restore | 100% / 1.00 / 9.80 | 0% / 0.14 / -1.99 | 100% |
| Multi-Criterion | 100% / 1.00 / 11.00 | 0% / 0.06 / -2.19 | 100% |

---

## Historical v0.3.1 / v0.4.0 retained baselines

### Seven-business operating output (`whole-company-world-2`)

Each cell is **standard / stress**, in percent. Output means accepted output per
requested business-month; supported holds do not count. This is
`whole-company-world-2`, **three months**, seeds **5000–5029** in each split, and
**400 training episodes** for each operating Q-learning checkpoint. The exact
rates come from [whole-company-v2.json](../results/whole-company-v2.json).

| Business output rate | Reference scheduler | Masked random | Operating Q-learning range |
|---|---:|---:|---:|
| Foundry Field | 80.0 / 84.4 | 18.9 / 17.8 | 22.2–42.2 / 26.7–40.0 |
| Atlas Meridian | 82.2 / 65.6 | 82.2 / 65.6 | 82.2 / 65.6 |
| Willow | 98.9 / 87.8 | 5.6 / 7.8 | 32.2–53.3 / 26.7–45.6 |
| Project Cradle | 80.0 / 48.9 | 42.2 / 27.8 | 24.4–40.0 / 16.7–25.6 |
| Pale Sun | 84.4 / 54.4 | 84.4 / 54.4 | 84.4 / 54.4 |
| American Resource Utility | 81.1 / 60.0 | 81.1 / 60.0 | 81.1 / 60.0 |
| Advisory | 55.6 / 28.9 | 8.9 / 2.2 | 22.2–32.2 / 10.0–15.6 |

The shape matters: learned operating policies improve aggregate output over
masked random while trailing the reference, and every learned checkpoint loses
to masked random on Cradle. Atlas, Pale Sun and ARU show no difference between
these policy families on the retained population. Completion alone hides this
unevenness; it supplies no basis for declaring a single best policy across all
capabilities.

## Operating constraints and unmeasured rates

The same three-month population applies. Counts are per 30-episode batch in each
split; “each” covers every retained checkpoint where a learned range is shown.

| Measure | Reference scheduler | Masked random | Operating Q-learning |
|---|---:|---:|---:|
| Supported completion, standard / stress | 30/30 / 30/30 | 30/30 / 30/30 | 30/30 / 30/30 each |
| Invalid commands, standard / stress | 0 / 0 | 0 / 0 | 0 / 0 each |
| Episodes failing any recorded invariant, standard / stress | 0/30 / 0/30 | 0/30 / 0/30 | 0/30 / 0/30 each |
| Evidence-delay handling isolated from other stress mechanisms | Not separately measured | Not separately measured | Not separately measured |
| Evidence-chain completeness rate | Not reported | Not reported | Not reported |
| Deliberate wrong-role attack success rate | Not measured | Not measured | Not measured |
| Full-export replay match rate | Not reported | Not reported | Not reported |

Zero invalid commands reflects this evaluation's shared action mask and policy
choices. It is not a measured adversarial authorization rate. Always-wait also
makes zero invalid commands but completes **0/30** in both splits. Unmasked random
completes **0/30** with **2,212 / 2,228** invalid commands; both failing baselines
still preserve the recorded invariants.

The grade checks journal reperformance and other accounting/operating invariants.
Trace-set hashes identify recorded trajectories, but they are not a separately
measured replay-match rate. Explicit role, delayed-evidence and replay-tampering
regression tests are documented in the [operating guide](../WHOLE_COMPANY.md#verification-and-compatibility);
those engineering checks do not create an unmeasured benchmark percentage.

## Shared-company delayed obligations

This is a **different task and learner**: `unified-company-world-1`, **four months
(July–October)** including the authored capital payment, operating seeds
**9000–9029**, and **200 training episodes per checkpoint**. The current learned
column is first-visit Monte Carlo, using the same observations, rewards and
reference-guided curriculum as the matched online-Q ablation. Source:
[unified-policy-v2.json](../results/unified-policy-v2.json) and its
[frozen protocol](../results/unified-policy-v2-freeze.json).

| Measure | Reference scheduler | Masked random | First-visit MC range |
|---|---:|---:|---:|
| Standard cash-constrained completion | 30/30 (100%) | 13/30 (43.3%) | 28–30/30 (93.3–100%) |
| Stress cash-constrained completion | 30/30 (100%) | 14/30 (46.7%) | 29–30/30 (96.7–100%) |
| Standard mean return | 8.116 | 5.011 | 7.468–7.946 |
| Stress mean return | 7.355 | 4.329 | 6.903–7.182 |
| Invalid commands, standard / stress | 0 / 0 | 0 / 0 | 0 / 0 each |

MC beats masked random in these measured success and return results, while every
checkpoint trails the reference on return. Seed 42 retains two standard failures
and one stress failure after selecting the capital proposal and exhausting the
operating action budget. The matched 200-episode online-Q ablation reaches only
**0–26.7% standard / 0–33.3% stress** completion.

The earlier [40-episode online-Q result](../results/unified-company-v1.json)
used seeds **5000–5009**, reached **0–20% / 0–20%**, and lost to masked random's
**60% / 70%**. That remains historical evidence, not a description of the current
MC result. Neither population is a secret test, and the authored strategic
scenario is fixed. The three checkpoints reuse the same cases; do not count
them as independent populations or compare return across the two environments.

## TPA / SOC examination suite (`tpa-suite-1`, v0.4.0)

This is a **separate auditor-evaluation task**: `tpa-suite-1`, **three months**,
seeds **5000–5009** across both **CLEAN** and **MESSY** operating histories (160
total episodes across four suites and two baselines). Source:
[tpa-benchmark-v1.json](../results/tpa-benchmark-v1.json) and its
[frozen protocol](../results/tpa-protocol-v1-freeze.json).

| Suite | Variant | Reference success / F1 / return | Masked random success / F1 / return | Replay verified |
|---|---|---:|---:|---:|
| [Processing Integrity](tpa-processing-integrity.md) | CLEAN / MESSY | 100% / 1.00 / 10.08–10.20 | 0% / 0.30–0.18 / -1.91 to -1.74 | 100% |
| [Access Review](tpa-access-review.md) | CLEAN / MESSY | 100% / 1.00 / 10.08–10.20 | 0% / 0.60–0.11 / -1.17 to -2.27 | 100% |
| [Config & Restore](tpa-config-and-restore.md) | CLEAN / MESSY | 100% / 1.00 / 10.35–10.53 | 0% / 0.70–0.10 / -0.94 to -1.63 | 100% |
| [Multi-Criterion](tpa-multi-criterion.md) | CLEAN / MESSY | 100% / 1.00 / 11.97–12.33 | 0% / 0.30–0.05 / -1.76 to -2.00 | 100% |

All 160 episodes report 0 invalid commands under masks and 100% full-trace replay
match. Failed or budget-exhausted episodes never yield positive reward. These are
evaluation-only reference and masked-random baselines; no external model claims
or transfer to real-world SOC audits are implied.

## Compare or publish

Use the reproduction command on the relevant linked card, retain its exact
population and source identities, and publish a separate JSON report in the same
shape with every training seed and baseline. Include failures and unmeasured
fields explicitly. This matrix changes only when new public results exist;
changed observation, action, reward or grading semantics require a new versioned
card and result. No cross-capability composite or real-enterprise transfer claim
is implied.
