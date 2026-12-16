# Sable Harbor — public constraint results (v0.3.1)

Standalone table. No composite score. All numbers from retained public JSON.

**Repository:** https://github.com/SquirmyWormy275/SABLEHARBOR

**Cards:** `environments/enterprise/benchmarks/`

## Operating output (`whole-company-world-2`, 3 months, seeds 5000–5029, 400-episode Q)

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

## Reproduce (one command each)

From the repository root in a Python 3.11+ virtual environment, run
`python -m pip install './environments/enterprise[strategic]'` once for both benchmarks.

```bash
# Operating + integrity
python environments/enterprise/examples/whole_company_benchmark.py \
  --episodes 400 --evaluation-episodes 30 --periods 3 --output /tmp/op.json

# Liquidity
python environments/enterprise/examples/unified_policy_benchmark.py \
  --mode final --freeze-from environments/enterprise/results/unified-policy-v2-freeze.json \
  --methods online_q first_visit_mc --baseline-method online_q \
  --episodes 200 --checkpoint-dir /tmp/liq-checkpoints --output /tmp/liq.json
```

Retained files: [whole-company-v2.json](../results/whole-company-v2.json), [unified-policy-v2.json](../results/unified-policy-v2.json).

Small public synthetic populations. Not a live ERP. Not real-company transfer. Not an overall score.
