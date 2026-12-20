# Opt-in progress ties: modest return gains, unchanged completion

An observation-only tie rule improves return in four of six matched batches and
uses fewer steps in all six. It does **not** fix training-seed 42's three failed
closes, and two batches lose return. This is a bounded experimental policy, not a
replacement for the default selector or evidence of enterprise transfer.

| Training RNG seed | Split | Completion, both selectors | Original return | Progress-tie return | Return delta |
|---|---|---:|---:|---:|---:|
| 0 | Standard | 30/30 | 7.942990 | 7.947837 | +0.004847 |
| 0 | Stress | 30/30 | 6.903058 | 7.007503 | +0.104446 |
| 17 | Standard | 30/30 | 7.945834 | 7.917111 | -0.028723 |
| 17 | Stress | 30/30 | 7.181555 | 7.191862 | +0.010307 |
| 42 | Standard | 28/30 | 7.468227 | 7.494706 | +0.026479 |
| 42 | Stress | 29/30 | 6.974597 | 6.969631 | -0.004966 |

Seed 0's stress gain is 1.51%. Every batch still trails the published reference
return (8.116 standard, 7.355 stress). Each training seed reuses the same thirty
operating cases per split; these are not 180 independent cases. No statistical
superiority is claimed. High unseen-state counts and Cradle output remain open.

## What changes

The [drop-in policy](../../src/sable_harbor_env/strategic/progress_policy.py) uses
the same first-visit MC checkpoint and released observation as the original
selector. Among equally best actions it prefers beginning monthly operations to
an optional proposal, and removes wait when another equally best operating action
exists. A uniquely preferred proposal or wait remains selectable. Unique-choice
random-number consumption matches the original selector.

The original training code, curriculum, default selector, Gymnasium interface,
journal format, rewards, masks, invariants and benchmark populations are unchanged.
There is no reference-policy fallback or hidden-state access during evaluation.
The rule expresses a disclosed preference under uncertainty; it does not learn a
proposal's investment value or guarantee a solvent close.

## Evidence and chronology

- [Development comparison](development.json): unchanged training RNG seed 17;
  operating seeds 7000–7009. Stress completion improves from 9/10 to 10/10 here,
  but that completion gain does not transfer to the published regression batch.
- [Frozen protocol](freeze.json): committed at `e4c348ad` before the first final
  evaluation. A preliminary development implementation's unique-choice RNG
  consumption was corrected before this freeze; no policy was changed afterward.
- [First observed comparison](observed-before-preflight.json): retained because
  review found the runner verified diagnostic seed 17 after evaluating seed 0.
- [Preflight receipt](preflight.json): independently validates all three retained
  checkpoint files, canonical payloads, generated training populations and frozen
  diagnostic Q hash **before** the complete identical repeated evaluation.
- [Final comparison](final.json): reproduces the same checkpoints and all episode
  traces after preflight. The policy, training, source freeze and populations were
  unchanged. The repeated run is verification, not additional independent data.
- Checkpoint and journal archive, [part 1](artifacts.tar.gz.part01) and
  [part 2](artifacts.tar.gz.part02): three compressed checkpoints and all 360
  unique final journals, with hashes in the report. Concatenation restores the
  exact original archive; [part hashes and original identity](archive-parts.json)
  preserve custody while each download fits the repository's 10 MiB limit.
- [Development archive](development-artifacts.tar.gz): the development checkpoint
  and forty complete development journals.

All **360 unique final journals replay exactly**. Both selectors have zero invalid
actions and zero strategic/operating-invariant failures. Each retains three
cash-reconciliation failures: the two standard and one stress seed-42 episodes
exhaust the action budget before the later close. Those failures are not relabeled
as invariant success or concealed by positive cumulative reward.

Training RNG seeds 0, 17 and 42 each generate 200 operating episode seeds through
the original curriculum. The report lists all 600 generated seeds and checks that
none intersects any retained operating evaluation range (5000–5029, 7000–7009,
9000–9029). The published final operating population remains 9000–9029 in both
splits. It is a regression population, **not a newly independent holdout**.

Private counterfactual assumptions stay in Alexandria. Its separate evidence-delay
edition study diagnoses operating-budget pressure and Cradle output; no private
parameters or results are used to alter this public policy or population.

## Reproduce the verified comparison

Use a complete repository checkout and run from its root in a Python 3.11+
environment. The full test suite also validates repository governance inputs:

```bash
python -m pip install './environments/enterprise[strategic,gym,server,test]'
progress_run_dir="$(mktemp -d /tmp/unified-progress-reproduction.XXXXXX)"
cat environments/enterprise/results/unified-progress-v1/artifacts.tar.gz.part01 \
  environments/enterprise/results/unified-progress-v1/artifacts.tar.gz.part02 \
  > "$progress_run_dir/artifacts.tar.gz"
tar -xzf "$progress_run_dir/artifacts.tar.gz" \
  -C "$progress_run_dir"
python environments/enterprise/examples/unified_progress_verified.py \
  --freeze-from environments/enterprise/results/unified-progress-v1/freeze.json \
  --previous-report environments/enterprise/results/unified-progress-v1/observed-before-preflight.json \
  --artifacts "$progress_run_dir/artifacts" \
  --rerun-artifacts "$progress_run_dir/rerun" \
  --preflight-output "$progress_run_dir/preflight.json" \
  --output "$progress_run_dir/final.json"
python -m pytest environments/enterprise/tests -q
```

Use a fresh output directory: evidence writers refuse to replace different bytes.
Regenerated checkpoints and journals go to `rerun`, separate from the retained
archive, and are matched to the verified checkpoints by payload and Q hash. Gzip
headers differ between Python versions, so the files are never compared byte for
byte. `--rerun-artifacts` was added on 2026-12-19 after review. The preflight
logic is unchanged, and the retained `preflight.json` records the verifier hash
of the wrapper as it ran.
The command verifies source/configuration identities before evaluation, retrains
the unchanged MC learner, saves every journal and replays every episode. Absolute
timestamps/runtime may differ; checkpoint values and episode traces must match.

To use a checkpoint directly, decompress its JSON from `artifacts`, validate it
with `strategic.unified.validate_checkpoint(checkpoint, input_body)`, and pass
`progress_policy.action_for(world.observation(), rng, checkpoint["q"])` to
`world.step`. Keep the runtime's evaluation RNG convention when reproducing the
table: `random.Random(f"{unified.VERSION}:evaluation:{operating_seed}")`.

Local checks: 142 environment tests passed, then six additional freeze/seed/
artifact tests passed. Ruff lint/format and both source-audit verifiers passed.
The only pytest warnings were dependency deprecations; no tests were skipped.
