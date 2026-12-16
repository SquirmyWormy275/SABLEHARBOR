# Learned policies close the period and still lose on output and delayed cash

**Sable Harbor public benchmarks, environment v0.3.1**

Source-grounded synthetic enterprise simulator. Exact replay. Published results where completion is free and the interesting metrics are not.

This note is the citable summary. Full cards, reproduction commands, and retained JSON live in the repository.

## Three measured gaps

**1. Multi-business operating output** (`whole-company-world-2`, three months, seeds 5000–5029)

Learned tabular Q-policies (400 episodes, seeds 0/17/42) complete every evaluated episode (30/30 standard and stress). Equal-weight business output is 49.8–59.4% standard and 37.3–43.0% stress. The reference scheduler reaches 80.3% / 61.4%. Every learned checkpoint also produces less Project Cradle output than masked random (learned 24.4–40.0% / 16.7–25.6% vs masked random 42.2% / 27.8%).

Completion saturates for any policy that respects the mask and does useful work. Output does not.

**2. Liquidity / delayed obligation** (`unified-company-world-1`, four months including the capital cash payment, seeds 9000–9029)

Current first-visit Monte Carlo learner (200 episodes) reaches 93.3–100% standard and 96.7–100% stress completion, above masked random (43.3% / 46.7%). Every checkpoint still trails the reference on return (MC 7.468–7.946 / 6.903–7.182 vs reference 8.116 / 7.355). Seed 42 retains three action-budget failures. Earlier online-Q runs on a smaller budget lost to masked random; those results remain published.

A legal action mask does not guarantee the entity that must pay still has cash.

**3. Transactional integrity and evidence timing** (same three-month operating population)

Reference, masked random, and learned policies all complete with zero invalid commands and zero recorded invariant failures. Always-wait also makes zero invalid commands and completes none. Evidence-chain completeness and full-export replay-match rates are not separately reported in the retained JSON; the grade re-performs journals, and engineering tests cover delayed evidence and replay tampering.

The trail exists and can be replayed. A measured batch rate for evidence completeness is not claimed.

## Headline numbers

| Gap | Learned | Masked random | Reference | Notes |
|-----|---------|---------------|-----------|-------|
| Operating output (std / stress) | 49.8–59.4% / 37.3–43.0% | 46.2% / 33.7% | 80.3% / 61.4% | Completion 30/30 for all three |
| Cradle output (std / stress) | 24.4–40.0% / 16.7–25.6% | 42.2% / 27.8% | 80.0% / 48.9% | Every learned seed loses to masked random |
| Cash-constrained completion (std / stress) | 93.3–100% / 96.7–100% (MC) | 43.3% / 46.7% | 100% / 100% | MC trails reference on return; earlier Q lost to random |
| Invalid commands (operating) | 0 | 0 | 0 | Not an adversarial rate |

No composite score. Populations are small, public, and synthetic.

## Reproduce

Public repository: https://github.com/SquirmyWormy275/SABLEHARBOR

Operating output and integrity (from repo root, Python 3.11+):

```bash
python -m pip install './environments/enterprise'
python environments/enterprise/examples/whole_company_benchmark.py \
  --episodes 400 --evaluation-episodes 30 --periods 3 \
  --output /tmp/operating.json
```

Liquidity / delayed obligation:

```bash
python -m pip install './environments/enterprise[strategic]'
python environments/enterprise/examples/unified_policy_benchmark.py \
  --mode final \
  --freeze-from environments/enterprise/results/unified-policy-v2-freeze.json \
  --methods online_q first_visit_mc --baseline-method online_q \
  --episodes 200 \
  --checkpoint-dir /tmp/liquidity-checkpoints \
  --output /tmp/liquidity.json
```

Retained result files: `environments/enterprise/results/whole-company-v2.json`, `environments/enterprise/results/unified-policy-v2.json`.

## What this is not

Not a live ERP. Not a coding, terminal, or browser benchmark. Not evidence of real-company transfer. Not a claim that current methods have solved delayed cash or hard-business output. Not an overall score.

The contribution is a source-defended simulator in which these specific constraint failures are cheap to reproduce and the books can be replayed.

Full cards:

- Transactional integrity: `environments/enterprise/benchmarks/transactional-integrity.md`
- Liquidity: `environments/enterprise/benchmarks/liquidity-delayed-obligation.md`
- Operating output: `environments/enterprise/benchmarks/multi-business-operating-output.md`
- Capability matrix: `environments/enterprise/benchmarks/capability-matrix.md`
