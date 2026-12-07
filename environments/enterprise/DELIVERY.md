# Environment and Control delivery contract

Owner authorization: implement steps 1–5 in full, commit the work to GitHub,
and minimize local artifacts. This release's acceptance requirements are below.
Hosted service qualification (step 6) is outside this release.

1. **Audit:** inspect public financial, operating, temporal and source mechanisms,
   private authoring and Control services; record exact source hashes, reuse decisions,
   content boundaries and gaps. Check the source inventory mechanically.
2. **Scope:** document five linked workflows, actor roles, observations, clocks,
   commands, reset/termination, rewards, source lineage and the public/private contract.
3. **Foundation:** execute a shared company world with inventory, payable, receivable,
   cash, deferred revenue, revenue and expense balances. Support delayed evidence,
   effects across workflows, strict commands, time limits, independent invariants,
   deterministic reset, replay, forks, Gymnasium and authenticated remote episodes.
4. **Tasks:** ship procurement/payment, freight/cash, service revenue cutoff,
   treasury reconciliation and integrated close tasks, task cards, reference policies,
   negative/adversarial cases, alternative valid sequences, actual learning and a
   reproducible multi-seed standard/stress evaluation. Public benchmarks are inspectable;
   privately authored editions remain private and are accessible only to evaluators.
5. **Control:** provide durable queued train/evaluate jobs, worker recovery,
   cancellation, immutable policy versions, comparisons, private edition execution,
   team roles/revocation, audit events and downloadable reports in the existing UI.
   Prove boundaries and the full user journey using real services and browser tests.

Completion requires passing acceptance tests, retained results, working instructions,
GitHub commits and accepted public changes. A feature list or a mock response is not
completion evidence. These five workflows define the supported release: no claim of
an unrestricted ERP, professional accounting certification, general intelligence,
production tenancy or support for every possible company activity is made.

## Implementation and acceptance map

| Step | Delivered implementation | Verification |
|---|---|---|
| 1 | Ten reviewed public mechanism files, exact hashes/interfaces and reuse decisions; eight private mechanisms reviewed in Alexandria | `examples/verify_source_audit.py`; private source snapshot verifier |
| 2 | Five explicit task cards and the action/observation/time/role/reward/API contract | `TASKS.md`, `CONTRACT.md`, `ARCHITECTURE.md`; schema and temporal tests |
| 3 | Shared company ledger/inventory, transactional commands, independent invariants, deterministic replay/fork, native/Gym/HTTP | `company.py`, `company_gym.py`, `company_server.py`; reference, vector, retry and tampering tests |
| 4 | Reference/random/wait policies, demonstration-assisted Q-learning, exact resume, multi-seed standard/stress report | `company_learning.py`, `tests/test_company.py`, `results/company-v1.json` |
| 5 | Existing private Control application extended with durable jobs, leases/recovery/cancellation, immutable policies/import, private editions, team authority and reports | Private `docs/ENVIRONMENT_DELIVERY.md`, `tests/test_experiments.py`, actual-service browser acceptance |

The public environment suite passes 32 tests. The three-seed benchmark records
standard mean success of 99.0%, 97.0%, 99.6% and stress mean success of 97.4%, 94.2%,
97.0%; all per-workflow failures remain visible. Replay and learning checks run on
Python 3.11–3.13 in the public environment workflow. Wheel execution is checked
outside the source tree. Root repository checks retain their existing scope.

Alexandria's browser acceptance trains through the real public service, imports a
downloaded checkpoint, executes a private evaluation, denies legacy access to team
credentials, revokes a mobile viewer and preserves policies after a process restart.
Its private GitHub workflow retains browser evidence without exporting private data.

No company history is rewritten by these additions. Newly generated fixtures are
explicit SCENARIO software inputs. Step 6 remains outside this release; see the
[deployment boundary](ARCHITECTURE.md#deployment-contract).
