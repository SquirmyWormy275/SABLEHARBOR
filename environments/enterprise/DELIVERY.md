# Whole-company environment delivery

The earlier v0.2 release delivered five connected workflows. That was useful but did not
satisfy the owner's broader request to operate the company across its businesses. Version
0.3 adds the seven-business operating world, reuses the existing Company Paths decision
engine, and connects the two through exact shared financial state. Version 0.4 adds the
**TPA / SOC 1 & SOC 2 Agent Evaluation Suite** (`tpa-suite-1`, `sable-tpa`, `/v4/`,
`TPAExaminationEnv`) and operational reliability upgrades (`whole-company-world-3`,
`unified-company-world-2`) while preserving legacy v1/v2 replay and all historical
v0.3.1 benchmark artifacts.

The implementation follows accepted source mechanisms and the owner's public environment /
private commercial Control split. It does not establish new company governance. See the
[operating source audit](WHOLE_COMPANY_SOURCE_AUDIT.json), [strategic extraction lineage](src/sable_harbor_env/strategic/SOURCE_LINEAGE.json)
and [integration guide](UNIFIED_COMPANY.md).

## What is delivered

| Capability | Implementation | Evidence |
|---|---|---|
| Seven businesses across 1–12 months | Operating decisions, shared legal books, workforce costs, research qualification, supply, service, subscriptions, Cradle custody and advisory value | `whole_company.py`; operating, adversarial, liquidity and replay tests |
| Operating learning | Resumable tabular Q-learning, reference-guided training, teacher-free evaluation, mask-aware random control | `whole_company_learning.py`; exact-resume and independent baseline tests; [benchmark](results/whole-company-v2.json) |
| Remote operating episodes | Persistent authenticated v3 episodes, role credentials, retries, concurrency checks, replay, fork, bounded training/evaluation and checkpoint validation | `whole_company_server.py`; restart, foreign-token, role, idempotency and horizon tests |
| Authored strategic decisions | Reused A1–A10 engine, disclosed input binding, native proposals/shocks/board and financial consequences | Public `strategic/` kernel; strategic RL tests; private original Company Paths regression tests |
| One shared company | Exact operating journal import, mapped plan replacement, capital/debt cash feedback, line transitions and complete subledger reconciliation | `strategic/unified.py`; cross-month capital, no-double-counting, opening/ownership, transition and replay tests |
| Delayed strategic credit | First-visit observed episode returns; retained online-Q comparison; exact method-preserving resume | `strategic/unified.py`; 15 learner/benchmark tests, frozen [matched comparison](results/unified-policy-v2.json) and retained failure diagnostics |
| Operational reliability (v0.4.0) | Machine-readable `FailureCode`, legal-book cash headroom/sufficiency, known future obligations, opt-in insolvent-proposal masking, non-positive failure reward bounds, `evidence_stream`, and first-visit MC operating learner | `whole_company.py`, `whole_company_learning.py`, `strategic/unified.py`; `test_operational_reliability.py`, `test_whole_company.py`, `test_unified_company.py` |
| TPA / SOC 1 & SOC 2 evaluation suite (v0.4.0) | Four examination suites (`processing_integrity`, `access_review`, `config_and_restore`, `multi_criterion`), CLEAN/MESSY histories, evidence catalog, AICPA sampling, workpaper grader, SOC report export, Gymnasium adapter, `sable-tpa` CLI, and `/v4/` HTTP API | `tpa/` package; `test_tpa_*.py`, [frozen TPA protocol](results/tpa-protocol-v1-freeze.json), [TPA v1 results](results/tpa-benchmark-v1.json) |
| Independent use | Native Python, operating, unified and TPA Gymnasium, six CLIs, optional HTTP (`/v2/`, `/v3/`, `/v4/`), installable wheel | Package CI on Python 3.11–3.13 and wheel execution outside checkout |
| Private Control | Five environment families (including four frozen TPA public cards), durable jobs, resume, scoped authored inputs, portable policies, editions and comparisons in the existing UI | Private `docs/ENVIRONMENT_DELIVERY.md`, `docs/TPA_CONTROL_INTEGRATION.md`, queue integration and actual-service browser tests |

The public package retains v1 whole-company trace replay and the v2 five-workflow service.
New checkpoints identify their environment, horizon and exact implementation. Historical
company records and evaluator keys are not republished with this software.

## How to assess the results

The operating benchmark uses three training seeds and identical test/stress seeds for
reference, learned, mask-aware random, unrestricted random and wait policies. Reports retain
return, completed periods, business outputs, invalid actions, unseen states and source hashes.
Completion can saturate even for mask-aware random policies. Read outputs and returns before
claiming a learning improvement. The reference policy is a separate baseline, never a fallback
inside learned evaluation.

Strategic examples and private authored paths are exact scenario populations. Calling a run
`test` does not create unseen strategic economics. Unified runs vary operating fixtures while
keeping their authored strategic input fixed. The objective includes liquidity preservation;
no profit-optimal management, language-model training or real-company transfer is claimed.

## Remaining boundaries

This is a finite source-grounded simulation, not an unrestricted ERP or a simulation of every
person and transaction. New industries use explicitly authored strategic drivers until an
operating mechanism is supplied. Importing nonzero operating opening balances requires
subledger carryforward; duplicate aggregate workforce/intercompany models are rejected.
Company Paths' declared/provisional governance inputs retain their status and do not become
accepted legal doctrine because a simulation executes them.

Hosted commercial deployment, billing, SSO and production tenancy require separately supplied
infrastructure and service qualification. Local and CI browser results do not establish those
properties. [Architecture](ARCHITECTURE.md#deployment-contract) describes that boundary.

Release source and code live in Git. Distribution files, checksums and the release manifest
are indexed in the [release guide](../../docs/releases/AGENT_ENVIRONMENT_RELEASES.md),
the [v0.4.0 release](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.4.0)
and the earlier [v0.3.1 release](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.3.1).
An author-date experiment requested by the owner assigns November/December author metadata
to substantive changes delivered in December. Commit messages and actual committer timestamps
preserve when the implementation was published; those author dates do not date company facts.
