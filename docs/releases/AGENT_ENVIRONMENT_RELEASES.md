# Public agent environment releases

The environment is independently usable Apache-2.0 software. Company records,
artwork and private evaluator inputs retain their separate terms. Start with the
[environment guide](../../environments/enterprise/README.md) and read the
[delivery record](../../environments/enterprise/DELIVERY.md) for scope and limitations.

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
