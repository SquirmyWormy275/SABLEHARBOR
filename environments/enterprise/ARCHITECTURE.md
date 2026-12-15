# Open environment and commercial Control

SABLE HARBOR supplies an independently usable Apache-2.0 simulator and public
benchmarks. Alexandria supplies the private commercial operating experience.
The product split leaves the simulation useful to researchers while giving
customers a managed place to organize experiments, teams and private evaluations.

| Capability | Public SABLE HARBOR | Private Alexandria |
|---|---|---|
| Simulator, scenarios, graders | Workflow, seven-business operations, authored strategic and unified episodes | Calls public runtime |
| Training and evaluation | Python, CLI, Gymnasium, bounded HTTP batches | Durable queue, cancellation and recovery |
| Policy portability | Versioned JSON checkpoint and validation | Immutable named versions, import/export, selection |
| Evidence | Replay, fork, reports, benchmark | Comparisons and chained audit |
| Private editions | Strict six-parameter evaluator contract | Authorship, private storage and team authority |
| User experience | Independent research/developer tools | Existing Control Room plus Team experiments |
| Company histories | Separately licensed, unchanged | Source workbench and Company Paths retained |

## Reuse and ownership

[SOURCE_AUDIT.json](SOURCE_AUDIT.json) inventories exact public source bytes and
interfaces. The environment adapts accounting, commercial, logistics, temporal
and export patterns to an in-memory episode. Hashing and confidence intervals are
direct utility reuse. The public source modules inventoried there are retained unchanged.

The reusable Company Paths engine, ledger and schema now live in the public `strategic/`
package. Private compatibility imports use this single implementation; source lineage records
the extraction, explicit integration hook and subsequent accounting-timing corrections.
The corrected kernel identifies itself as `alexandria-company-paths/2`; original source
hashes remain in the lineage record. Private scenario inputs remain private.
No private calibration, authored scenario, evaluator key or company-history text
was copied into this package. Public numerical fixtures are new software inputs.
No simulator result automatically becomes a historical company fact.

The workflow and operating engines depend only on the Python standard library. Strategic
and unified episodes use the optional Pydantic extra. Gymnasium, NumPy, FastAPI and Uvicorn
are optional adapters. Alexandria calls the public HTTP workflow/operating contract and
imports the public strategic kernel for authored paths and unified queue jobs. Its runtime
therefore installs the pinned public environment package.

## Execution and information flow

A manager creates an episode with task, seed, split and optional private edition.
The actor receives an independent credential and sees released documents and its
own operational state. Only the manager can export latent scenario state.
Commands are authorized, checked against known evidence, applied atomically, timed,
graded and appended to a hash-linked trace. Reset recreates the scenario; replay
independently executes commands and compares the entire export.

The v2 workflow and v3 operating runtimes accept bounded training batches and checkpoints. Alexandria owns
the durable queue, leases, checkpoints, evaluations and policy versions. Expired
worker leases can be reclaimed; cancellation prevents late results becoming
accepted state. The public runtime remains usable without the private product.

Private editions are constrained data, not uploaded Python. Six declared mechanism
parameters may be overridden. Reports disclose aggregate metrics and an edition
fingerprint, not parameter values. Actor documents can reveal facts when simulated
evidence becomes known. Runtime managers and host administrators are trusted
evaluators; this is not protection against an administrator inspecting its database.

## Deployment contract

Run one public server process per state directory. Agent endpoints never execute
submitted code, fetch arbitrary URLs or accept SQL. SQLite serializes writes,
idempotency prevents duplicate actions, and request limits bound work.

Alexandria team roles limit experiment operations in its existing Control app.
They do not grant legacy company-authoring access. The local Control owner retains
administrative authority. Protect both Control state and runtime credentials.

Steps 1–5 are covered by [delivery evidence](DELIVERY.md). Step 6 is separate: an
internet-facing paid service requires deployment, customer isolation, TLS,
SSO/billing, capacity planning, backup/restore operations and service qualification.
Local integration tests are not proof of those hosted properties.
