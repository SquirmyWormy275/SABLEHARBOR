# Pooled proposal decisions: one fresh-case completion gain, mixed returns

An opt-in first-visit Monte Carlo learner pools strategic decisions across cash
fluctuations while retaining the original operating state keys. On a frozen,
previously untouched operating holdout, it completes **180/180 policy evaluations
versus 179/180** for the original learner. Training seed 42's standard batch gains
one completed cash close. Return improves in two batches, is unchanged in two and
regresses in both remaining stress batches. This does not repair the three failures
in the older published population, which was not reevaluated or used for tuning.

| Training RNG seed | Split | Original completion | Pooled completion | Original return | Pooled return |
|---|---|---:|---:|---:|---:|
| 0 | Standard | 30/30 | 30/30 | 8.024891 | 8.024891 |
| 0 | Stress | 30/30 | 30/30 | 6.702941 | 6.702941 |
| 17 | Standard | 30/30 | 30/30 | 8.025811 | 8.051657 |
| 17 | Stress | 30/30 | 30/30 | 6.969068 | 6.962257 |
| 42 | Standard | 29/30 | 30/30 | 7.773485 | 7.849954 |
| 42 | Stress | 30/30 | 30/30 | 6.930916 | 6.855478 |

The same thirty operating seeds are reused across training seeds and across the
standard/stress mechanisms: these are not 180 independent cases. The improvement
is descriptive, not a statistical superiority or general safety claim. Every
learned batch still trails the reference return (8.200256 standard, 7.129988
stress). Masked random completes 17/30 standard and 19/30 stress cases.

## Method and limits

The [separate learner and selector](../../src/sable_harbor_env/strategic/pooled_mc.py)
retain the released month, prior proposal selections and available proposal
identities in the strategic key. They intentionally omit cash from that key.
This shares learned proposal returns across liquidity variations but also aliases
liquidity states: it is not a general cash-management policy. No hidden state,
future payment, seed, grade or reference fallback enters evaluation decisions.
The checkpoint has its own format and validator; the original selector rejects it.

Both learners use the same original 200-episode budget, training RNG seeds
0/17/42, mixed train/stress curriculum, 25% reference demonstrations, first-visit
return updates, learning rate 0.2 and discount 0.99. This is assisted Monte Carlo
control. The Gymnasium interface, default runtime, masks, reward, journal format,
invariants, authored scenario and existing benchmark populations are unchanged.
This candidate is separate from the [earlier tie rule](../unified-progress-v1/README.md).

The candidate selects no optional proposal on this holdout; original seed 42
selects one and exhausts the action budget. This observation does not prove that
proposals are generally harmful. Pooled strategic decisions have zero unseen
states versus four original unseen decisions; operating unseen counts remain
130–523 per batch. All original high-dimensional operating keys are preserved.

Cradle is **not solved**. At training seed 42, aggregate Cradle output falls from
82 to 79 business-months in standard cases and from 48 to 44 under stress. Seed
17 standard output improves 86→88; its stress output remains 52. Seed 0 remains
84 standard and 39 stress. These sum across 30 four-month episodes per batch.
The private Alexandria latency study separately identifies evidence-delay
sensitivity, without changing public economics or promoting a private edition.

## Freeze, provenance and retained evidence

1. New development cases use operating seeds **1600000000–1600000009** in
   validation/stress with training RNG 17. [Development results](development.json)
   show standard return 8.135277→8.213420, stress 7.173019→7.171928, and 20/20
   completion for each learner. The small stress regression was disclosed before
   selection. An earlier cash-context-preserving abstraction produced identical
   traces and was rejected; its source, checkpoints and journals remain in the
   private Alexandria development evidence package.
2. The [source/configuration/population freeze](freeze.json) was committed at
   `8029ed82` before final evaluation began. It pins the selected learner, runner,
   runtime, input, original benchmark and both development Q hashes. No candidate
   change followed observation of final outcomes.
3. The [final report](final.json) uses operating seeds
   **1800000000–1800000029**, standard and stress. All six checkpoints are trained
   and validated, and both frozen development Q hashes verified, **before any
   final case is evaluated**. The preflight timestamp is retained in the report.
4. Every report lists its actual generated operating training seeds. Training RNG
   0/17/42 is not an operating evaluation seed list. The original generator's 600
   seeds exclude 5000–5029, 7000–7009, 9000–9029 and both new reserved ranges.
   Published evaluation observations are not training data. This is a fresh
   operating holdout for the exact authored scenario, not a strategic or enterprise
   transfer test.

All **480 final journals** (360 learned, 60 reference, 60 random) replay exactly.
The candidate has zero invalid actions, strategic/operating invariant failures or
unreconciled closes. Original MC has one unreconciled budget failure; random has
24 unreconciled cash failures. All methods have zero invalid actions and zero
strategic/operating invariant failures. Failed completion and reconciliation are
reported separately rather than relabeled as invariant success.

The [archive manifest](archive-manifest.json) binds every file and complete
archive. Each download stays below the repository's unchanged 10 MiB limit:
[development](development-artifacts.tar.gz) (two checkpoints and 80 journals),
[training seed 0](final-seed0-artifacts.tar.gz),
[training seed 17](final-seed17-artifacts.tar.gz),
[training seed 42](final-seed42-artifacts.tar.gz) (two checkpoints and 120 journals
each), and [reference/random](final-baselines-artifacts.tar.gz) (120 journals).

## Verify or reproduce

Use a complete repository checkout and run from its root with Python 3.11+.
The full test suite also validates repository governance inputs:

```bash
python -m pip install './environments/enterprise[strategic,gym,server,test]'
python environments/enterprise/examples/verify_state_pool_artifacts.py \
  --directory environments/enterprise/results/unified-state-pool-v1
pool_run_dir="$(mktemp -d /tmp/unified-state-pool-reproduction.XXXXXX)"
python environments/enterprise/examples/unified_state_pool_benchmark.py \
  --mode final \
  --freeze-from environments/enterprise/results/unified-state-pool-v1/freeze.json \
  --output "$pool_run_dir/final.json" \
  --artifacts "$pool_run_dir/artifacts"
python -m pytest environments/enterprise/tests -q
```

The first command verifies all archive/member hashes, source and freeze identity,
eight retained checkpoints and **560 development/final journal replays** without
training. The benchmark command retrains both learners, validates all checkpoints
before evaluation, then writes and replays every episode. Use a fresh directory:
evidence writers refuse to replace different bytes. Timestamps/runtime differ on
reproduction; checkpoint values, traces and numeric outcomes must match.

To use a retained candidate, read its gzip JSON member from the training-seed
archive, validate with `pooled_mc.validate_checkpoint(checkpoint, input_body)`,
and call `pooled_mc.action_for(world.observation(), rng, checkpoint["q"])`.
Reproduction uses `random.Random(f"{unified.VERSION}:evaluation:{operating_seed}")`.
Local validation: 154 environment tests passed, including frozen-source refusal,
reserved-seed separation, checkpoint-format rejection and deterministic resume.
Independent review recomputed all paired comparisons and replayed all final
journals. No production or enterprise-transfer promotion is made.
