# Public agent environment releases

The environment is independently usable Apache-2.0 software. Company records,
artwork and private evaluator inputs retain their separate terms. Start with the
[environment guide](../../environments/enterprise/README.md) and read the
[delivery record](../../environments/enterprise/DELIVERY.md) for scope and limitations.

## Environment v0.4.0

[Release and downloads](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.4.0)
(source commit `9093e5aed58970ff84e475e96415cb4c0d08205f`, wheel SHA-256
`bbae22febeed079bcb053a8124f7656f9ac4aa0353b8e0f481d16157147af552`) add the
**TPA / SOC 1 & SOC 2 Agent Evaluation Suite** (`tpa-suite-1`, `sable-tpa`,
`/v4/` HTTP API, and `TPAExaminationEnv`) along with operational reliability
upgrades across the whole-company (`whole-company-world-3`) and unified
(`unified-company-world-2`) environments.

Operational updates add machine-readable failure codes (`FailureCode`),
first-class legal-book cash headroom and sufficiency flags, known future
obligations visibility, opt-in insolvency proposal masking
(`mask_insolvent_proposals=True`), completion-under-constraint reward bounds
(non-positive return on failed episodes), continuous audit evidence emission
(`evidence_stream`), and first-visit Monte Carlo learning for whole-company
operations (`sable-whole-company-q-2`). Legacy `whole-company-world-1` and
`whole-company-world-2` trace replay remain supported, and all historical v0.3.1
benchmark results and cards remain preserved unchanged.

The frozen TPA v1 benchmark
([protocol](../../environments/enterprise/results/tpa-protocol-v1-freeze.json),
[results](../../environments/enterprise/results/tpa-benchmark-v1.json))
evaluates four examination suites across CLEAN and MESSY histories (seeds
5000–5009, 160 episodes) with 100% full-trace replay verification. The wheel,
source archive, `manifest.json`, and `SHA256SUMS` accompany the release.

```bash
python -m pip install './sable_harbor_env-0.4.0-py3-none-any.whl[strategic,gym,server]'
sable-tpa catalog
sable-tpa run --suite multi_criterion --variant MESSY --seed 5000 --periods 3 --output tpa.json
sable-tpa replay tpa.json
```

## Environment v0.3.1

[Release and downloads](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.3.1)
add first-visit Monte Carlo learning for delayed shared-company consequences,
while preserving the original online-Q baseline and all company mechanics.
[Matched evaluation](../../environments/enterprise/EVALUATION.md) retains three
training seeds, both methods, unchanged 200-episode budgets and a committed
protocol for the reserved 30 standard/30 stress cases. All six trained policies
are in `unified-policy-v2-checkpoints.zip`; their file and payload hashes are in
the report. The wheel, source archive, manifest and checksums accompany them.

Checkpoint format 2 records the learning method and rejects method changes on
resume. Format-1 policies remain usable with their original v0.3.0 release;
retrain for this source-bound runtime. There is no automatic policy migration.
The CLI accepts `train --method online_q` for comparison and `evaluate --split stress` for the stress population.

```bash
python -m pip install './sable_harbor_env-0.3.1-py3-none-any.whl[strategic,gym,server]'
sable-unified train --periods 4 --episodes 200 --seed 17 --output policy.json
sable-unified evaluate --periods 4 --policy qlearning --checkpoint policy.json \
  --split stress --seed 9000 --episodes 30
```

## Environment v0.3.0

[Release and downloads](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.3.0)
include the Python wheel, complete package source distribution, `manifest.json`
and `SHA256SUMS`. The manifest identifies the exact source commit, source file
hashes and distribution checksums. Verify a downloaded file against those checksums
before installing it.

This version connects the seven-business operating world with authored strategic
Company Paths decisions, shared books, persistent operating services, Gymnasium,
resumable policies and replay. Public benchmarks retain weak results and failures;
completion is not a claim of optimal company management.

```bash
python -m pip install './sable_harbor_env-0.3.0-py3-none-any.whl[strategic,gym,server]'
sable-unified run --periods 4 --output company.json
sable-unified replay --trace company.json
```

Use the release's source archive to inspect tests, examples, contracts and evaluation
reports. Alexandria's private package pins this public wheel; its authored inputs
remain private.
