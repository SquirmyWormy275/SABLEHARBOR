# InvoiceReview-v0 contract

Environment `SableHarbor/InvoiceReview-v0`, engine 0.1.0, generator `invoice-world-1`,
reward `disposition-1`. Amounts are integer USD cents; scenario values are authored
training inputs. An episode concerns one invoice, one order, one receipt, and an
explicitly complete payment-search population. The payment-search completeness is
a synthetic task assumption, not a claim about actual company banking records.

| Action | Meaning | Consequence |
|---|---|---|
| 0 | Request purchase order | Starts a delayed evidence request. |
| 1 | Request receiving record | Starts a delayed evidence request. |
| 2 | Request payment search | Starts a delayed evidence request. |
| 3 | Wait | Advances one time unit; pending evidence may arrive. |
| 4 | Approve | Ends review and records expense / accounts payable. |
| 5 | Reject duplicate | Ends review without a new posting. |
| 6 | Escalate | Ends review and records an unresolved exception. |

Each action consumes one of twelve interaction slots and costs 0.02 reward.
Repeated requests cost 0.10 and consume time, preventing free loops. Out-of-schema
actions are rejected without state changes. Available-action masks reflect only
already requested records and episode completion. They never encode hidden answers.

Terminal success adds 1.0; failure subtracts 1.0. Correct disposition and sufficient
received evidence are both required. Approval needs matching order, matching receipt,
and confirmed absence of a prior settlement. Rejection needs confirmed prior
settlement. Escalation needs an observed mismatch or a confirmed unavailable record;
a confirmed duplicate takes precedence. An unrequested record is not unavailable.
Evidence arriving during a decision tick cannot retroactively support the decision.
Unused requests cannot be replaced by a correct guess.

The twelve-step budget is part of the task, appears in the observation, and produces
a failed terminal episode if no decision is made. The reference learner assigns no
continuation value beyond this finite horizon. External execution cutoffs would
instead be truncations; this version has no separate external cutoff mechanism.

The actor receives only released records, workflow state, pending requests, and
reward. Seed, split, latent state, expected answer, and detailed grader results are
manager-only in HTTP mode. In-process research is fully inspectable and is not a
security boundary. Open test cases are not an uncontaminated private benchmark.

## HTTP protocol

All protected requests use `Authorization: Bearer <credential>`.

| Route | Credential | Purpose |
|---|---|---|
| `GET /health` | None | Runtime identity and liveness. |
| `GET /v1/catalog` | Manager | Environment/version/action catalog. |
| `POST /v1/episodes` | Manager | `{seed, split}` → id, agent token, initial observation. |
| `GET /v1/episodes/{id}` | Episode | Current permitted observation and step. |
| `POST /v1/episodes/{id}/step` | Episode | `{action, expected_step, request_id}` → transition. |
| `GET /v1/manage/episodes/{id}` | Manager | Complete evaluator export. |
| `POST /v1/manage/episodes/{id}/replay` | Manager | Re-execute and verify the retained trace. |
| `POST /v1/benchmarks` | Manager | Run a bounded public baseline batch. |
| `GET /v1/benchmarks` | Manager | Most recent 100 retained reports. |
| `POST /v1/training` | Manager | Bounded Q-learning with test/stress comparisons. |
| `GET /v1/training` | Manager | Retained training status and reports. |
| `GET /v1/training/{id}/checkpoint` | Manager | Completed JSON policy checkpoint. |

Retry with the same request ID and identical body to obtain the original response.
Reuse with different input, or a new request against a stale step, returns 409.
Credentials do not cross episodes or roles. No arbitrary file access, arbitrary
code execution, remote URL fetching, or SQL submission is offered to an agent.
Malformed input returns 422; oversized bodies return 413; capacity returns 429.

Replay regenerates the scenario and every transition, compares the full execution,
and validates hashes. A matching hash is reproducibility evidence, not an author
signature or protection against an attacker who can replace the entire store.

Training accepts `{request_id, seed, episodes, evaluation_seed, evaluation_episodes}`.
The default is 12,000 training episodes and 100 evaluation episodes per comparison;
limits are 100–20,000 and 1–200 respectively. Identical retries return the retained
run; conflicting request IDs return 409. One training request executes at a time,
synchronously, with at most 100 retained runs. Server restart marks unfinished runs
interrupted. There is no job queue, cancellation, or training resume. Use exactly one
server process for a state directory; multiple workers are unsupported.
