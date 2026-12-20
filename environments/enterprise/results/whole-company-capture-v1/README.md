# Opt-in Cradle capture on frozen operating checkpoints

**A single explicit capture rule improves Cradle output, total seven-business
output and return in all 12 matched final cells.** The three original learned
checkpoints remain unchanged. The candidate matches reference Cradle output on
both the published population and the fresh holdout, while still trailing the
reference on total output and return. This is a transparent scheduling rule over
a learned table, not an improvement learned through retraining.

[Final results](final/report.json) · [All seven business rates and baselines](business-output-rates.csv) ·
[Freeze](freeze.json) · [Development selection](development-selection.json) ·
[Artifact hashes](artifacts.json) · [Original benchmark card](../../benchmarks/multi-business-operating-output.md)

The only rule is: call the original Q-policy selector, consuming its original RNG
draw; if it chose `cradle_bypass`, released evidence says `cradle_available`, and
`capture` is legal, return `capture`. Preserve every other choice. The opt-in
function receives only the released observation, RNG and original Q table.
Masks, clocks, accounting, grades, rewards, Gymnasium interfaces, journals and
default policies are unchanged. It has no reference fallback or latent assay.

## Results

Mean gains below average equally over training RNG seeds 0, 17 and 42. Each split
uses 30 shared operating cases, not 90 independent cases. Return is the declared
training reward, not profit.

| Population / split | Cradle gain | Seven-line output gain | Mean return gain |
|---|---:|---:|---:|
| published / test | +50.370 pp | +10.000 pp | +0.290702 |
| published / stress | +29.259 pp | +4.286 pp | +0.096200 |
| fresh holdout / test | +31.481 pp | +5.503 pp | +0.154967 |
| fresh holdout / stress | +24.815 pp | +3.915 pp | +0.090870 |

All **360/360** original and **360/360** candidate evaluations complete, with zero
invalid actions or invariant failures. No paired original success is lost. All
six original published learned results and all eight published baseline results
reproduce the retained card's exact task metrics, business rates and trace-set
hashes. All **1,200** final journals (720 learned, 480 baseline) are retained and
fully replayable; verification also checks every policy action and the rule's
485 overrides across 117,293 total decisions.

| Population / training RNG / split | Cradle % | Seven-line output % | Return | Steps |
|---|---:|---:|---:|---:|
| published / 0 / test | 24.4 → 80.0 | 49.84 → 58.41 | 4.430111 → 4.685362 | 88.53 → 93.17 |
| published / 0 / stress | 16.7 → 48.9 | 37.30 → 42.38 | 3.887229 → 4.009137 | 98.37 → 104.00 |
| published / 17 / test | 40.0 → 80.0 | 59.37 → 69.84 | 4.748618 → 5.054112 | 90.43 → 96.90 |
| published / 17 / stress | 25.6 → 48.9 | 43.02 → 46.19 | 4.060839 → 4.126536 | 101.23 → 105.77 |
| published / 42 / test | 24.4 → 80.0 | 52.06 → 63.02 | 4.485399 → 4.796758 | 90.90 → 98.40 |
| published / 42 / stress | 16.7 → 48.9 | 39.05 → 43.65 | 3.929992 → 4.030987 | 100.30 → 106.33 |
| fresh holdout / 0 / test | 27.8 → 68.9 | 52.86 → 59.21 | 4.537661 → 4.721711 | 88.53 → 92.47 |
| fresh holdout / 0 / stress | 12.2 → 37.8 | 37.14 → 41.11 | 3.882260 → 3.986983 | 98.73 → 102.17 |
| fresh holdout / 17 / test | 46.7 → 68.9 | 64.29 → 68.73 | 4.909438 → 5.025941 | 91.87 → 95.87 |
| fresh holdout / 17 / stress | 14.4 → 37.8 | 41.75 → 45.87 | 4.033755 → 4.132337 | 99.90 → 104.53 |
| fresh holdout / 42 / test | 37.8 → 68.9 | 59.21 → 64.92 | 4.719072 → 4.883421 | 92.90 → 96.60 |
| fresh holdout / 42 / stress | 12.2 → 37.8 | 37.78 → 41.43 | 3.896930 → 3.966235 | 99.53 → 105.37 |

The [CSV](business-output-rates.csv) exposes every individual business rate for
all 40 learned/baseline batches, including the four original baselines. Reference
and masked-random complete all 120 final cases each. Unmasked random and wait
complete none; random makes 8,849 invalid actions, while wait makes none. Those
failed baselines and their complete journals remain part of the comparison.

Regressions are retained:

- Published stress Willow output falls 41→39 for training seed 17 and 30→29 for
  seed 42, out of 90 requested business-months.
- Fresh standard Advisory falls 15→14 for seed 0; fresh stress Advisory falls
  15→14 for seed 42.
- All 12 candidate cells take more steps (3.43–7.50 extra mean decisions) and
  encounter more unseen states. Candidate unseen decision counts span 153–398
  per cell, versus 9–79 for the original policy.
- Fresh seed-0 stress mean closing cash falls by 157.40. Other trajectories and
  business outcomes can change after capture even though no other chosen action
  is directly overridden.

Cradle now exceeds masked random in every final cell and matches this reference:
80.0% standard / 48.9% stress on published cases, 68.9% / 37.8% on fresh cases.
Matching this reference on one line does not prove optimality. Aggregate output
and return still trail the reference in every cell. Completion remains a
saturated metric accepting supported holds.

## Freeze and provenance

Private Alexandria Control preregistration `8afbf6a` fixed the one rule and
numeric development gates before outcomes. Checkpoint retention `37c0fa1`
preceded development on operating seeds **2100000000–2100000019**, both default
`test` and `stress`, three months. The gate passed with all regressions disclosed;
its selection summary binds the complete private protocol and report hashes.
Independent review replayed all 240 development journals and all 23,535 decisions.
The previously rejected key refinement and its reserved population were untouched.

Public freeze commit **efd641a08c3f78cb430c1eae545a0ad45e635815** precedes the one
final comparison. It binds the candidate, original runtime/learner, runner,
original card/result files, development selection, exact checkpoint files,
payload/Q hashes and all final cases. All three checkpoints pass preflight before
any final evaluation. No source or policy tuning followed final observations.

- Original published regression population: **5000–5029**, `test` and `stress`.
- Fresh untouched operating holdout: **2110000000–2110000029**, `test` and `stress`.
- Original Q-learning budget: **400 episodes each**, training RNG seeds **0/17/42**,
  original mixed train/stress curriculum and 25% reference-guided exploration.
  No reference fallback at evaluation. All 1,200 actual operating training seeds
  are recorded in the freeze and are disjoint from development/final populations.
- Seed 17 reuses archived original bytes. Missing seed-0/42 artifacts were
  reconstructed only from original training episodes and matched the published
  checkpoint identities exactly before development. No published case retrains
  any policy. The original runtime/learner hashes match source
  `22214356c9bfc051c4cf6dfa1a8797ac31f2f8ff`.

Published cases provide regression evidence; only the new operating holdout was
untouched by development. Both remain small synthetic samples from the same
source generator. These results do not establish statistical superiority,
real-company profit, general learned ability or enterprise transfer. The separate
shared-company capital/cash task is not changed or evaluated here.

## Use, reproduce and replay

From the root of a **full repository checkout**, install the package and test
extras. The verifier opens only retained cases and checks all 1,200 archived
journals, original action selections, permitted overrides, metrics and hashes.

```bash
python -m pip install './environments/enterprise[strategic,gym,server,test]'
python environments/enterprise/examples/verify_whole_company_capture_artifacts.py --directory environments/enterprise/results/whole-company-capture-v1
python -m pytest environments/enterprise/tests -q
```

To reproduce the single comparison without retraining or overwriting retained
results (Python 3.12.14 was used for the retained run):

```bash
capture_run_dir="$(mktemp -d /tmp/whole-company-capture-reproduction.XXXXXX)"
python environments/enterprise/examples/whole_company_capture_benchmark.py --protocol environments/enterprise/results/whole-company-capture-v1/freeze.json --output "$capture_run_dir/final"
```

For an explicit opt-in application, validate one retained original checkpoint,
initialize the same evaluation RNG, and call the separate selector:

```python
from sable_harbor_env.whole_company_capture_policy import capture_action

# observation is the existing released world observation; q is the validated
# original checkpoint table. Keep the caller's RNG across episode decisions.
action = capture_action(observation, rng, q)
```

The three original checkpoints are in [checkpoints](checkpoints). The existing
`sable-world` policies and original Q-learning selector retain their behavior;
the comparison example is the explicit entry point for this candidate. Eight
small deterministic archives retain the exact compressed journal bytes under
their original paths. No archive exceeds the repository's 10 MiB threshold.
