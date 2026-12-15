# SABLE HARBOR agent environments

**Start here if you want to train or evaluate an agent.** Sable Harbor is a
source-grounded synthetic enterprise simulator with defended operating mechanisms,
exact replay, and published results where learned policies still fail specific
constraint cases: evidence timing, delayed cash obligations, and business output
versus mere period close.

**Release 0.3.1** provides source-linked operating controls, independently checked
journals, Gymnasium and HTTP interfaces, resumable learning, and retained baseline
results. The public package works without Alexandria, a model provider or a GPU.

## Three benchmark questions

| What can your agent handle? | Fixed public benchmark |
|---|---|
| Delayed evidence, supported commands and a valid close | [Transactional integrity and evidence timing](benchmarks/transactional-integrity.md) |
| A cash obligation that arrives after the decision | [Liquidity and delayed obligation survival](benchmarks/liquidity-delayed-obligation.md) |
| Useful output across seven businesses, beyond finishing periods | [Multi-business operating output](benchmarks/multi-business-operating-output.md) |

The [capability matrix](benchmarks/capability-matrix.md) shows uneven performance
without a composite score. The [evaluation note](EVALUATION.md) explains the retained
results, including the earlier cash learner's failure and the current learner's
improvement. Batch evidence-completeness and replay-match rates are not reported
where the retained JSON does not measure them.

## Start with a workflow episode

From the repository root in an active Python 3.11+ virtual environment, run these
three commands. They install the package, execute the
[minimal Gymnasium example](examples/graded_gym_episode.py) with the existing
reference scheduler, and replay the saved episode:

```bash
python -m pip install './environments/enterprise[gym]'
python environments/enterprise/examples/graded_gym_episode.py --seed 42 --output var/environment/company.json
sable-company replay var/environment/company.json
```

Actual `company_close` / `test` / seed-42 grade excerpt: `success: true`,
`elapsed_steps: 18`, `invalid_actions: 0`; all nine goals and fourteen invariants
pass. Replay returns `"matches": true`. First journal posting (integer cents):

```json
{"amount_minor": 4731, "credit": "goods_received", "debit": "inventory", "effective_at": 5, "id": "J-1", "recorded_at": 5, "source": "receipt"}
```

The export retains observations, actions, supporting-evidence hashes, journals,
balances, rewards and the independent grade. The example's scheduler reads the
released actor observation while stepping through Gymnasium. It is a reference
policy demonstration, not a trained agent or a new benchmark measurement.
For a smaller native-CLI exercise, use `sable-company run --task procure_to_pay`.
[Clone and environment setup](../../README.md#train-an-agent-in-the-public-environment)
is available from the repository home.

This is not a live ERP, a coding/terminal/browser benchmark, evidence of real-company
transfer, or an overall score. Private evaluation editions and the commercial
Alexandria control panel remain separate; see [the product boundary](ARCHITECTURE.md).

## Observation, action and replay contracts

Instantiate the documented classes directly; these examples do not use registered
`gym.make` IDs. Package version **0.3.1** and each environment's semantic version
are separate identities.

| Interface and semantic version | Observation and actions | What the mask guarantees |
|---|---|---|
| `CompanyWorkflowEnv`, `company-world-1` | 25 bounded integer `MultiDiscrete` features; 13 discrete actions. Exact order, roles and amounts: [CompanyWorkflow-v1 contract](CONTRACT.md#observations-and-knowledge). | Role and termination only; prerequisites can still fail. Mask is in `info['action_mask']`. |
| `WholeCompanyEnv`, `whole-company-world-2` | `int64` Box of released operating features; 37 discrete actions. [Transactional card](benchmarks/transactional-integrity.md#observation-action-and-replay-contract) describes the groups and links the exact feature/action ordering. | Released precondition feasibility; neither completion nor optimality. Mask is in `info['action_mask']`. |
| `UnifiedCompanyEnv`, `unified-company-world-1` | Dict of operating features, phase, month, strategic balances, cash by legal book and mask; 102 discrete slots, including 64 fixed proposal slots. [Liquidity card](benchmarks/liquidity-delayed-obligation.md#observation-action-and-replay-contract) and [encoder](src/sable_harbor_env/strategic/unified_gym.py) define order and units. | Released actions in the current phase; neither future affordability nor good investment choices. |

Native observations retain richer dated records and exact amounts. The company
and operating Gym adapters compress them into feature vectors; unified Gym uses
floating numeric views while native exports retain exact amounts. No interface
exposes future evidence as an actor observation.

Replay re-executes actions and compares the complete export. Changing action IDs,
feature meaning/order, evidence timing, role rules, seed generation, accounting,
reward or grading can invalidate replay and checkpoint compatibility. Unified
checkpoints also bind exact engine and input hashes. Preserve the original runtime
and artifacts; changed benchmark semantics require a new versioned card and result,
not replacement of retained results. The older whole-company v1 replay dispatcher
remains supported. [Compatibility details](WHOLE_COMPANY.md#verification-and-compatibility)
and [unified source bindings](UNIFIED_COMPANY.md#information-learning-and-evidence)
explain the existing boundaries.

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
