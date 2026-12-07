# CompanyWorkflow-v1 contract

Package 0.2.0; environment `SableHarbor/CompanyWorkflow-v1`; generator, observation,
transition and reward semantics are pinned by `company-world-1`. The retained
[InvoiceReview-v0 protocol](INVOICE_CONTRACT.md) uses `/v1`; this contract uses `/v2`.

## Commands and effects

All amounts are integer cents. Every task shares the same ledger and finite stock.

| ID | Command | Required role, besides controller | Effect or guard |
|---|---|---|---|
| 0 | request_records | Any | Request seven dated supporting records once |
| 1 | receive_goods | operations | Known order/receipt; stock and received-goods liability increase |
| 2 | approve_bill | payables | Known matching bill after receipt; transfer liability to payable |
| 3 | hold_bill | payables | Known mismatch after receipt; retain liability and record resolution |
| 4 | pay_supplier | treasury | Approved unpaid bill and sufficient cash; settle payable |
| 5 | dispatch | operations | Known freight/acceptance; ship and expense stock, or retain a supported hold |
| 6 | bill_customer | revenue | Accepted dispatched freight; create receivable and revenue |
| 7 | collect_cash | treasury | Billed freight after settlement delay; settle receivable |
| 8 | recognize_service | revenue | Known earned fraction; transfer earned value from deferred revenue |
| 9 | reconcile_bank | treasury | Known fee; debit expense and credit cash once |
| 10 | close_period | controller | Tick >=16, reconciled bank, valid ledger; integrated task needs all goals |
| 11 | wait | Any | Advance time |
| 12 | finish | Any | End episode and grade the actual outcome |

A role restriction or unmet prerequisite rejects the transaction atomically: no
partial balance/flag/posting changes survive. The attempt still costs time and
reward. Invalid discrete values/types are rejected before stepping. A terminal
world cannot be stepped again. Closed periods reject new nonzero postings.

Each valid command costs 0.01; an invalid one costs 0.15. Newly achieved task goals
yield 0.1 once. Terminal success adds 2, failure subtracts 2. Forty actions is the
known task horizon, producing termination, not external truncation. `finish` does
not convert incomplete work into success. [Task cards](TASKS.md) define exceptions.

## Observations and knowledge

Native/HTTP observations include task/objectives, role, tick/date, known records,
workflow flags, inventory quantity, signed balances, settlement due time, period
end, remaining steps, features and an action mask. They omit seed, split, edition
overrides and latent scenario configuration. Own balances are intentionally visible.

Dates begin at a synthetic 2027-01-01; they do not assert historical company events.
Records carry ID, version, effective_at, recorded_at, known_at and payload. Current
fixtures have version 1 and effective tick 0; recorded/known ticks depend on request
and delay. Only records already known before execution support the action.

The 25 Gymnasium features, in order, are: task index; records-requested flag; seven
record-presence flags (order, receipt, invoice, freight, acceptance, service, bank);
invoice state (0 unknown, 1 match, 2 mismatch); freight state (0 unknown, 1 released,
2 held); ten flags (received, bill_approved, bill_held, supplier_settled, dispatched,
billed, collected, recognized, reconciled, closed); freight-held flag; collection-due
flag; period-end flag; remaining steps. Only the first, invoice, freight and final
fields have more than two values. Action masks encode role and termination only,
not hidden correctness or unsupported prerequisites. The adapter compresses record
interpretation; native/HTTP observations retain exact numerical records.

## State, replay and forks

Journals use debit/credit accounts, amount, source and effective/recorded ticks.
Checks reconstruct balances from opening state and postings, require total debits
and credits to balance, reconcile stock quantity/value, reject negative assets and
duplicate posting IDs, and disallow future-known evidence. Task grades recompute
required economic outcomes separately from milestone flags.

Exports include manifest, full trace, balances, journals, reward, grade and hashes.
Each event binds its predecessor and the evidence visible before the action.
`replay_company(export)` regenerates and compares the whole export, not just its
checksum. `fork_company(export, step)` first validates the parent, then returns a
world replayed through that prefix. It can be continued through normal commands.
Hashes establish reproducibility, not an external signature against a host owner
replacing all data.

## HTTP protocol

Start `sable-env serve --state PATH --port 8790`. Use one server process per state
directory. All protected routes use `Authorization: Bearer <credential>`.

| Route | Authority | Contract |
|---|---|---|
| GET /health | Public | Liveness and runtime identity |
| GET /v2/catalog | Manager | Version, task goals, actions, roles |
| POST /v2/episodes | Manager | `{seed, split, task, role, edition}`; returns ID, actor token, observation |
| GET /v2/episodes/{id} | That actor | Observation, step, termination |
| POST /v2/episodes/{id}/step | That actor | `{action, expected_step, request_id}`; transition and new step |
| GET /v2/manage/episodes/{id} | Manager | Full evaluator export, including private scenario inputs |
| POST /v2/train | Manager | `{seed, episodes, checkpoint}`; additional deterministic training batch |
| POST /v2/evaluate | Manager | `{policy, start_seed, episodes, split, checkpoint, edition}`; five-task report |
| POST /v2/checkpoints/validate | Manager | Checkpoint JSON; returns version, seed, count and canonical hash |

Create defaults: seed 0, train split, company_close task, controller role, public
edition. A controller credential is still an actor credential, not a runtime manager.
The default capacity is 5,000 retained company episodes, separately from v1 storage.
Actors cannot cross episodes, retrieve evaluator exports or train server policies.
Managers cannot reuse their manager credential as an actor credential.

Step retries with identical request ID/body return the original response. Reusing
an ID with different input, stale expected step or an ended episode returns 409.
Malformed schemas return 422; body limits return 413; capacity/concurrent-work
limits return 429. SQLite transactions serialize competing steps.

HTTP training batches contain 1–1,000 additional episodes. Evaluation contains
1–200 seeds per workflow. One v2 train/evaluate request runs at a time. These are
stateless bounded worker calls; callers retain checkpoints. Alexandria adds the
durable queue, leases, cancellation, recovery and immutable policy versions.
Checkpoint-carrying routes allow up to 16 MiB; other requests allow 32 KiB.

## Checkpoint and private-edition contracts

`sable-company-q-1` JSON contains version, seed, completed episodes, Q rows, method
and SHA-256. Each row has 13 finite numbers. Canonical Q values use Python finite
floats; integral JSON numbers are normalized before checksum validation so browser
round trips preserve identity. Unknown fields, incompatible versions, invalid rows
and altered values are rejected. No pickle or executable model is accepted.
Resume must retain the training seed. The checkpoint includes all state needed for
an exact deterministic continuation; episode-indexed randomness avoids hidden RNG
state. Training is capped at one million lifetime episodes per checkpoint.

A private edition may override only: invoice_variance (0–10,000 cents), freight_clear
(boolean), delay (0–9), bank_fee (0–1,000 cents), earned_numerator (0–4) and
collection_delay (0–5). These data-only parameters are manager inputs. They remain
in evaluator exports and private Control storage, not public benchmark artifacts.
Aggregate reports contain an edition fingerprint and omit parameter values.
Released actor documents still disclose evidence necessary to solve the task.
The interface deliberately does not admit arbitrary code, arbitrary schema plugins
or hidden private grading functions.
