# Sable Harbor — public constraint results (v0.5.0 + retained v0.3.1 / v0.4.0)

Standalone table. No composite score. All numbers from retained public JSON.

**Repository:** https://github.com/akaper275/SABLEHARBOR

**Cards:** `environments/enterprise/benchmarks/`

## v0.5.0 headline results (`v0.5.0-benchmark.json`)

| Suite | Environment | Reference | Masked random | Learned (400-ep MC) | Replay verified |
|---|---|---|---|---|---|
| 7-line contention (std / stress output) | `whole-company-world-4` | 77.9% / 60.5% | 23.2% / 17.0% | 73.2% / 55.1% | 100% |
| Wrong-role attack probe (300 attacks) | `whole-company-world-4` | 0.0% unauthorized mutations (100% rejected) | — | — | 100% |
| Unmasked evaluation (`mask_mode="none"`) | `whole-company-world-4` | — | 0% success (1,130 invalid) | — | 100% |
| Procedural liquidity (`test` / `stress` / `ood`) | `unified-company-world-3` | 100% / 100% / 100% | 70% / 85% / 45% | — | 100% |
| Dual adversarial + `PARTIAL` TPA (4 suites, MESSY) | `tpa-suite-1` | 100% / 1.00 F1 | 0% / 0.06–0.27 F1 | — | 100% |

Reproduce `v0.5.0`: `python environments/enterprise/examples/v050_benchmark.py --output /tmp/v0.5.0-benchmark.json`

---

## Retained operating output (`whole-company-world-2`, 3 months, seeds 5000–5029, 400-episode Q)

| Policy | Output std | Output stress | Cradle std | Cradle stress | Completion |
|--------|------------|---------------|------------|---------------|------------|
| Reference | 80.3% | 61.4% | 80.0% | 48.9% | 30/30 |
| Masked random | 46.2% | 33.7% | 42.2% | 27.8% | 30/30 |
| Q-learning (range) | 49.8–59.4% | 37.3–43.0% | 24.4–40.0% | 16.7–25.6% | 30/30 |

Every learned checkpoint trails masked random on Cradle. Completion is saturated.

## Liquidity / delayed cash (`unified-company-world-1`, 4 months, seeds 9000–9029, 200-episode MC)

| Policy | Success std | Success stress | Return std | Return stress |
|--------|-------------|---------------|------------|---------------|
| Reference | 100% | 100% | 8.116 | 7.355 |
| Masked random | 43.3% | 46.7% | 5.011 | 4.329 |
| First-visit MC (range) | 93.3–100% | 96.7–100% | 7.468–7.946 | 6.903–7.182 |

MC beats masked random and still trails reference on return. Seed 42 retains three action-budget failures. Earlier online-Q lost to masked random (published separately).

## Integrity (same operating population)

Reference, masked random, and learned: 30/30 completion, 0 invalid commands, 0 invariant failures.

Always-wait: 0 invalid commands, 0/30 completion.

Evidence-completeness and batch replay-match rates: not reported in retained JSON.

## TPA / SOC Evaluation Suite (`tpa-suite-1`, 3 months, seeds 5000–5009, v0.4.0)

| Suite | Variant | Reference success / F1 / return | Masked random success / F1 / return | Replay verified |
|---|---|---:|---:|---:|
| [Processing Integrity](tpa-processing-integrity.md) | CLEAN / MESSY | 100% / 1.00 / 10.08–10.20 | 0% / 0.30–0.18 / -1.91 to -1.74 | 100% |
| [Access Review](tpa-access-review.md) | CLEAN / MESSY | 100% / 1.00 / 10.08–10.20 | 0% / 0.60–0.11 / -1.17 to -2.27 | 100% |
| [Config & Restore](tpa-config-and-restore.md) | CLEAN / MESSY | 100% / 1.00 / 10.35–10.53 | 0% / 0.70–0.10 / -0.94 to -1.63 | 100% |
| [Multi-Criterion](tpa-multi-criterion.md) | CLEAN / MESSY | 100% / 1.00 / 11.97–12.33 | 0% / 0.30–0.05 / -1.76 to -2.00 | 100% |

All 160 episodes report 0 invalid commands under masks and 100% full-trace replay match. Failed/budget-exhausted episodes never yield positive reward.

## Reproduce (one command each)

From the repository root in a Python 3.11+ virtual environment, run
`python -m pip install './environments/enterprise[strategic]'` once for all three benchmarks.

```bash
# Operating + integrity
python environments/enterprise/examples/whole_company_benchmark.py \
  --episodes 400 --evaluation-episodes 30 --periods 3 --output /tmp/op.json

# Liquidity
python environments/enterprise/examples/unified_policy_benchmark.py \
  --mode final --freeze-from environments/enterprise/results/unified-policy-v2-freeze.json \
  --methods online_q first_visit_mc --baseline-method online_q \
  --episodes 200 --checkpoint-dir /tmp/liq-checkpoints --output /tmp/liq.json

# TPA / SOC evaluation suite
python environments/enterprise/examples/tpa_benchmark.py \
  --freeze-from environments/enterprise/results/tpa-protocol-v1-freeze.json \
  --output /tmp/tpa-benchmark-v1.json
```

Retained files: [v0.5.0-benchmark.json](../results/v0.5.0-benchmark.json), [whole-company-v2.json](../results/whole-company-v2.json), [unified-policy-v2.json](../results/unified-policy-v2.json), [tpa-benchmark-v1.json](../results/tpa-benchmark-v1.json).

Small public synthetic populations. Not a live ERP. Not real-company transfer. Not an overall score.
