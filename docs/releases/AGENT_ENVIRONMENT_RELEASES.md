# Public agent environment releases

The environment is independently usable Apache-2.0 software. Company records,
artwork and private evaluator inputs retain their separate terms. Start with the
[environment guide](../../environments/enterprise/README.md) and read the
[delivery record](../../environments/enterprise/DELIVERY.md) for scope and limitations.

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
