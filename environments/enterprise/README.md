# SABLE HARBOR agent environments

Train an agent to operate a small company: receive inventory, resolve invoices,
dispatch freight, collect cash, recognize earned service revenue, reconcile the
bank and close the period. Actions change one shared balance sheet. Evidence
arrives over time; unsupported actions fail; every decision can be replayed.

**Release 0.3.1 connects seven-business operations and authored strategic decisions**
through shared company books. It includes independent accounting checks, Gymnasium
and HTTP interfaces, resumable tabular learning and reproducible standard/stress benchmarks.
The five-workflow and InvoiceReview environments remain available. The public
package works without Alexandria, a model provider or a GPU.

Alexandria is the separate commercial control panel. It adds team workspaces,
durable experiment jobs, policy versions, private evaluation editions and reporting
through the same runtime API. See [the product boundary](ARCHITECTURE.md).

## Operate all seven businesses across months

The [whole-company operating guide](WHOLE_COMPANY.md) introduces
`whole-company-world-2`: seven linked businesses, 1–12 months, 37 actions,
observation-only action masks, persistent books and obligations, and real choices
to correct or stop research, defer work, preserve cash or deliver supported output.
Its mechanisms follow the existing public governance and operating sources;
[the source audit](WHOLE_COMPANY_SOURCE_AUDIT.json) distinguishes those rules from
new synthetic quantities. `sable-world` supplies execution, replay, training and
comparison. The five-workflow tutorial below remains independently supported.

## Connect operations and strategic decisions

The [unified company guide](UNIFIED_COMPANY.md) shows how real operating journals
replace projected flows and how capital, financing, line changes and obligations
affect subsequent operating months. Start with `sable-unified example`, then run
and replay it. `sable-strategic` also exposes the reusable Company Paths engine
independently. Install the `strategic` extra for those commands.

Version 0.3.1 learns from full observed episode returns to credit delayed cash costs.
The [matched four-month evaluation](EVALUATION.md#shared-company-delayed-credit-benchmark-v2)
reports 93.3–100% standard and 96.7–100% stress completion across three training
seeds, with all failures retained. The reference policy still earns higher returns.
The new checkpoint format records its learning method; older policies keep their
original release binding.

## Start with a workflow episode

Python 3.11 or later; commands run from the repository root:

```bash
python -m venv .venv-env
source .venv-env/bin/activate
python -m pip install './environments/enterprise[gym,server,test]'
mkdir -p var/environment
sable-company catalog
sable-company run --task company_close --seed 42 --output var/environment/company.json
sable-company replay var/environment/company.json
```

The export contains scenario identity, observations, actions, supporting-evidence
hashes, journals, final balances, rewards and an independent grade. Replay
reconstructs all of it. For a smaller exercise, use `--task procure_to_pay`.
The reference policy reads only actor observations.

## Learn the system in order

1. [Task cards](TASKS.md): objectives, valid alternatives, failures and assumptions.
2. [Company contract](CONTRACT.md): commands, observations, roles, time and API.
3. [Simulation engine](src/sable_harbor_env/company.py): shared ledger, dated evidence,
   atomic commands and independent grading.
4. [Training and evaluation](EVALUATION.md): learn a policy and reproduce the results.
5. [Source audit](SOURCE_AUDIT.json) and [delivery evidence](DELIVERY.md): reuse
   decisions and the checks supporting each capability.

The implementation adapts public ledger, commercial, logistics and temporal
mechanisms already in this repository. It directly reuses canonical hashing and
confidence-interval utilities. It does not import the SQL finance platform,
private Company Paths scenarios or historical company records. Quantities and
records are newly authored SCENARIO fixtures. Source adaptation is documented
rather than presented as a live ERP connection.

## Train, resume and compare

```bash
sable-company train --seed 17 --episodes 2000 --output var/environment/policy.json
sable-company train --seed 17 --episodes 2000 --checkpoint var/environment/policy.json \
  --output var/environment/policy-4000.json
sable-company evaluate --policy qlearning --checkpoint var/environment/policy-4000.json \
  --split test --seed 5000 --episodes 100 --output var/environment/test.json
sable-company evaluate --policy qlearning --checkpoint var/environment/policy-4000.json \
  --split stress --seed 5000 --episodes 100 --output var/environment/stress.json
sable-company evaluate --policy random --seed 5000 --episodes 100
sable-company evaluate --policy reference --seed 5000 --episodes 100
```

For the CLI, `--episodes` means **additional** training episodes. Resume preserves
the seed and produces exactly the same checkpoint as uninterrupted training.
Alexandria's form instead asks for the desired **total** episode count.

Q-learning uses a mixed standard/stress curriculum and 25% reference-policy
exploration. Evaluation uses only the learned table, with no reference fallback.
The [three-seed benchmark](results/company-v1.json) reports 97–99.6% standard success
and 94.2–97.4% stress success, averaged equally over five workflows, after 4,000
training episodes per seed. Failures, invalid actions and unseen states are
reported. These compact symbolic tasks do not establish language understanding
or transfer to real enterprises.

## Connect your own agent

```python
from sable_harbor_env.company_gym import CompanyWorkflowEnv

env = CompanyWorkflowEnv(task="company_close", split="train")
observation, info = env.reset(seed=42)
# Replace this with your policy. Action 0 requests supporting records.
observation, reward, terminated, truncated, info = env.step(0)
env.close()
```

Gymnasium supplies 25 bounded integer features and 13 discrete actions; synchronous
vector execution is tested. Native Python and HTTP observations also include exact
amounts, balances and dated records. External agents run in their own processes.

```bash
sable-env serve --state var/environment/service --port 8790
```

The service binds to loopback. Its manager credential is written with owner-only
permissions to `var/environment/service/manager-token`. API documentation is at
`http://127.0.0.1:8790/docs`. Managers create episodes; agents receive independent
episode credentials. [The protocol](CONTRACT.md#http-protocol) covers retries,
private editions and bounded resumable training batches.

## Verify and extend

```bash
python -m pytest environments/enterprise/tests -q
python environments/enterprise/examples/verify_source_audit.py
python environments/enterprise/examples/company_benchmark.py --output /tmp/company-benchmark.json
python -m pip install build
python -m build environments/enterprise --outdir var/environment/dist
```

Tests cover all five workflows, alternative valid orders, delayed evidence, roles,
ledger invariants, reward exploits, replay tampering, resume, checkpoint round trips,
vector execution, HTTP retries and credential isolation. CI also installs the wheel
outside this checkout on Python 3.11, 3.12 and 3.13.

New tasks must declare evidence, economic mechanism, success criteria, reference
solution, valid alternatives and adversarial failures. Version changes to generator,
reward or feature semantics; preserve old replay contracts.

The smaller `sable-env run/train/evaluate` commands and
[InvoiceReview-v0 contract](INVOICE_CONTRACT.md) remain supported.
[Its earlier benchmark](results/reference-v0.1.0.json) is retained separately.

## License and supported scope

Original code, documentation and generated fixtures in this directory use
[Apache-2.0](LICENSE). Company histories, artwork and third-party materials retain
[separate terms](../../LICENSE.md). No private evaluator data is packaged.

Version 0.3 supports the seven-business operating world, authored strategic decisions,
their unified shared company, and the retained five workflows and invoice task.
See [delivery and boundaries](DELIVERY.md) for the complete scope.
Hosted SaaS qualification—billing, SSO, production customer isolation, arbitrary
agent-code sandboxing and service-level commitments—is a separate product stage.
Finite model assumptions and measured limitations are in the [evaluation report](EVALUATION.md)
and the [workflow task guide](TASKS.md).
