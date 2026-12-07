# SABLE HARBOR agent environment

An Apache-2.0 environment for learning to review an invoice using dated evidence.
An agent requests records, waits for delayed replies, and approves, rejects a
duplicate, or escalates an exception. Decisions produce workflow state and, for
approval, a balanced journal. Every run can be replayed and independently checked.

**Implemented:** a standalone Python engine, Gymnasium adapter, three baselines,
tabular Q-learning, versioned JSON checkpoints, evaluation reports, and an HTTP
runtime with separate manager and episode credentials. No Alexandria account,
company-archive license, model provider, or GPU is required.

**Scope:** one invoice-review environment with clean, duplicate, quantity-mismatch,
and price-mismatch scenarios. Stress scenarios add delayed/missing evidence and
combined defects. This is an initial research environment, not a complete ERP,
real-world accounting validation, or production multi-tenant service. All fixtures
are newly authored synthetic training examples, not SABLE HARBOR company canon.

## Run your first episode

From the repository root, using Python 3.11 or later:

```bash
python -m venv .venv-env
source .venv-env/bin/activate
python -m pip install './environments/enterprise[gym,server,test]'
mkdir -p var/environment
sable-env catalog
sable-env run --policy evidence --seed 42 --output var/environment/episode.json
sable-env replay var/environment/episode.json
```

The complete engine fits in [engine.py](src/sable_harbor_env/engine.py). It does not
import the finance platform or any private repository. The package can also be
built and installed as an independent wheel.

## Train and compare

```bash
sable-env train --seed 17 --episodes 12000 --output var/environment/policy.json
sable-env evaluate --policy qlearning --checkpoint var/environment/policy.json \
  --split test --start-seed 5000 --episodes 200 --output var/environment/learned.json
sable-env evaluate --policy random --split test --start-seed 5000 --episodes 200 \
  --output var/environment/random.json
sable-env evaluate --policy evidence --split test --start-seed 5000 --episodes 200 \
  --output var/environment/evidence.json
sable-env evaluate --policy qlearning --checkpoint var/environment/policy.json \
  --split stress --episodes 200 --output var/environment/stress.json
```

The evidence baseline is a hand-authored policy; the Q table is learned by repeated
interaction. Evaluate multiple training seeds before claiming consistent learning.
Public split identifiers create distinct deterministic scenario distributions;
they do not make test data secret or prove transfer to unseen enterprises. Reports
include success, evidence support, return, interaction cost, truncations, and
trajectory fingerprints. The Wilson interval describes sampled-episode uncertainty,
not uncertainty across training seeds. See [evaluation and release criteria](EVALUATION.md).

### Measured reference result

The [recorded three-seed benchmark](results/reference-v0.1.0.json) trained each
policy for 12,000 episodes. Each reached 100% success on the same 200 standard test
cases; random achieved 3% and the evidence policy 100%. Stress success was 57.5%,
60%, and 56%: standard training does not solve the harder distribution reliably.
These small symbolic tasks do not establish enterprise transfer. Reproduce with
`python environments/enterprise/examples/benchmark.py --output /tmp/reference.json`.

## Connect a training library

```python
from sable_harbor_env.gym_env import InvoiceReviewEnv

env = InvoiceReviewEnv(split="train")
observation, info = env.reset(seed=42)
action = next(i for i, allowed in enumerate(info["action_mask"]) if allowed)
observation, reward, terminated, truncated, info = env.step(action)
```

The observation is ten bounded integers: purchase-order match, receipt match,
payment status, three requested flags, three unavailable flags, and steps remaining.
For the first three fields, zero means unknown; positive values reflect received
evidence. Raw records and exact monetary values are available through the native
Python and HTTP interfaces. [Actions and reward contract](CONTRACT.md) explain the
differences. This initial structured adapter intentionally compresses document
interpretation; its results do not measure language understanding.

## Run the public service

```bash
sable-env serve --state var/environment/service --port 8790
```

The reference service binds to `127.0.0.1`. Its manager token is written with
owner-only permissions to `var/environment/service/manager-token`; the token is
never printed. API documentation is at `http://127.0.0.1:8790/docs`.

Managers create episodes and receive a distinct episode credential. Agents use
that credential to observe and step only their assigned episode. Manager-only
routes retrieve latent-state exports, grades, replay receipts, and baseline reports.
SQLite transactions enforce expected-step checks and idempotent action retries.
Each episode is limited to 12 interactions; API baseline batches to 200 episodes.
The default store permits 5,000 episodes and 5,000 benchmark reports. Manager
training routes also learn Q-tables, evaluate test/stress performance, and retain
JSON checkpoints. Training is synchronous, limited to one active job and 100 stored
runs. Use one server process per state directory; see the [HTTP contract](CONTRACT.md).

Use [the HTTP example](examples/http_agent.py) to connect an external agent:

```bash
python environments/enterprise/examples/http_agent.py \
  --token-file var/environment/service/manager-token
```

Alexandria is an optional commercial control client of this same API. Its UI,
customer administration, private evaluations, and hosted operations belong in the
separate private repository. The engine and public tasks remain independently
usable and replaceable. See [the product boundary](ARCHITECTURE.md).

## Verify or contribute

```bash
python -m pytest environments/enterprise/tests -q
python -m build environments/enterprise --outdir var/environment/dist
```

Tests exercise solvability, delayed evidence, unsupported guesses, replay tampering,
actual learning, Gymnasium compatibility, credential boundaries, concurrent retries,
restart persistence, and quotas. Software test success does not establish professional
assurance. Contributions should include a task card, provenance, reference solution,
negative examples, and tests of grading alternatives.

## License

This directory's original code, documentation, and generated training fixtures are
licensed under [Apache-2.0](LICENSE). The larger company archive and artwork have
[separate terms](../../LICENSE.md). No private Control data is required or included.
