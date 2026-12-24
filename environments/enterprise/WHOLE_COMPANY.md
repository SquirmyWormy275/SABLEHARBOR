# Operate the seven-business company world

The whole-company environment connects Foundry Field, Atlas Meridian, Willow,
Project Cradle, Pale Sun, American Resource Utility and Advisory in one persistent
operating episode. Choose how to resolve work, use finite cash and capacity,
correct or stop research, collect invoices and close successive months. A decision
changes books, obligations or operating state that later decisions must respect.

`whole-company-world-3` (introduced in v0.4.0; legacy `whole-company-world-1` and
`whole-company-world-2` trace replay remain supported) supports **1–12 months and
37 discrete actions**. Version 0.4.0 adds machine-readable failure codes
(`FailureCode`), first-class legal-book cash headroom and sufficiency flags in
observations, non-positive reward bounds on failed episodes, continuous audit
evidence emission (`evidence_stream`), and first-visit Monte Carlo learning
(`sable-whole-company-q-2`) to credit multi-step Project Cradle sequences. This is a
finite synthetic operating model derived from Sable Harbor's existing mechanisms.
It does not turn the company archive into a live ERP or claim that every corporate
activity is simulated. The five-workflow `CompanyWorkflow-v1` and original invoice
environment remain separately available with their original contracts.

## Run, inspect and replay

From the repository root, using Python 3.11 or later:

```bash
python -m pip install './environments/enterprise[gym,server,test]'
mkdir -p var/environment
sable-world catalog
sable-world run --seed 17 --periods 3 --output var/environment/world.json
sable-world replay var/environment/world.json
sable-world fork var/environment/world.json --step 10 --output var/environment/fork.json
```

Start with the export's `grade`, `closes` and `journals`. The event list identifies
each actor, action, result and observation hash. `research_history` retains failed
attempts alongside later corrections; `custody` retains quarantined material even
after its book value is written off. Forking first verifies the original replay,
then reconstructs the selected decision prefix.

The reference policy is an inspectable scheduler using released observations.
It is a solvability and comparison aid; it is not a trained agent.

## Learn and compare decisions

```bash
sable-world train --seed 17 --periods 3 --episodes 400 \
  --output var/environment/world-policy.json
sable-world train --seed 17 --periods 3 --episodes 400 \
  --checkpoint var/environment/world-policy.json \
  --output var/environment/world-policy-resumed.json
sable-world evaluate --policy qlearning --checkpoint var/environment/world-policy-resumed.json \
  --periods 3 --split test --seed 5000 --episodes 20
sable-world evaluate --policy qlearning --checkpoint var/environment/world-policy-resumed.json \
  --periods 3 --split stress --seed 5000 --episodes 20
sable-world evaluate --policy masked_random --periods 3 --split test --seed 5000 --episodes 20
python environments/enterprise/examples/whole_company_benchmark.py \
  --episodes 400 --evaluation-episodes 30 --periods 3 \
  --output var/environment/whole-company-benchmark.json
```

Training episodes are additional episodes; the checkpoint's horizon must match the
requested horizon. Compare the learned policy with `reference`, `masked_random`,
`random` and `wait` on identical populations. The masked baseline is especially
important: precondition filtering already removes many invalid choices. A learned
policy must demonstrate value beyond receiving that same information.

The benchmark records its actual training settings, source hashes, per-business
results and baseline comparisons. The older five-workflow success percentages
in [EVALUATION.md](EVALUATION.md) do not describe this expanded world. Use the
whole-company benchmark's own measured results and retain its failures.

The [retained v2 benchmark](results/whole-company-v2.json) trains three seeds for
400 episodes each and evaluates 30 standard and 30 stress cases per policy.
Learned, reference and masked-random policies all complete 30/30 in each split:
completion alone cannot distinguish them. Learned return is 4.430–4.749 standard
and 3.887–4.061 stress, above masked random's 3.953/3.420 and below reference's
5.408/4.633. Learned mean business output is 49.8–59.4% standard and 37.3–43.0%
stress; masked random achieves 46.2%/33.7%, reference 80.3%/61.4%. Every learned
seed produces less Cradle output than masked random. These results show a
limited improvement over masked random and a remaining gap to the scheduler.
Read the [full comparison and limitations](EVALUATION.md#seven-business-operating-benchmark-v2)
before interpreting 100% completion as decision quality.

## Decisions and consequences

| Operating mechanism | Choices and enforced consequences | Existing source |
|---|---|---|
| Local expenditure envelope | `budget` activates the fixture's declared ceiling. Spending consumes it; unused authority remains visible. It is not a monthly board vote or a newly invented delegation threshold. | [Enterprise authority and capital rhythm](../../docs/governance/ENTERPRISE_AUTHORITY_CAPITAL_AND_EXECUTIVE_RHYTHM.md), [governance constitution](../../docs/governance/GOVERNANCE_CONSTITUTION.md) |
| Workforce and payroll | Only authorized occupied synthetic positions accrue salary. Paid leave retains salary and supplies no delivery capacity. Treasury pays only available cash; unpaid payroll remains a liability and can be paid after collection. | [Workforce mechanism](../../enterprise/operations/workforce.py), [management guide](../../enterprise/operations/docs/management.md) |
| Access and acceptance | Scoped entitlements distinguish Atlas rights from Advisory matter permission. Independent access review binds its permission snapshot; an Atlas license does not authorize Advisory work or transfer to a client. | [Matter gates](../../enterprise/operations/docs/matters.md), [control assertions](../../enterprise/operations/docs/controls.md) |
| Procurement, ARU and Pale Sun | Purchase creates inventory and a payable. Authorized freight transfers supplies between ARU and Red Wash books with a matching intercompany claim. Unsupported freight is held and credited; refunds cannot exceed the paid part. Mining consumes actual carried stock. | [Research and industrial operating detail](../../enterprise/operations/docs/research.md), [credit and Treasury](../../enterprise/operations/docs/credit.md) |
| Willow and qualified transfer | Run an experiment, review its result, fund a changed replicate, stop, or transfer a qualified result. Failed attempts remain visible. Transfer requires qualification plus operating and maintenance owners; the operator cannot review its own qualification. | [Operating-owner gate](../../docs/organization/DECISION_RIGHTS_AND_OPERATING_GATES.md), [research mechanism](../../enterprise/operations/research.py) |
| Foundry Field | Workforce creates finite capacity. Existing support reserves capacity first; incident work precedes new deployment. Deliver only with available capacity, or defer. Incident backlog carries into the following month. Qualified tools add a disclosed synthetic capacity increment in later months. | [Commercial capacity and service](../../enterprise/operations/docs/commercial.md) |
| Atlas Meridian | Annual subscription billing creates a receivable and deferred revenue. A month of permitted service recognizes only that month's amount; unearned amounts remain liabilities across closes. | [Commercial deferred-revenue rollforward](../../enterprise/operations/docs/commercial.md) |
| Project Cradle | Capture creates costed inventory, not revenue. Independent assay review can quarantine and write down a batch while retaining custody. Only accepted downstream sale creates a customer claim. Host cash becomes due in the month after customer collection. A deliberate bypass preserves cash and produces no output. | [Assay and lot control](../../enterprise/operations/docs/research.md), [host collection settlement](../../enterprise/operations/docs/credit.md) |
| Advisory | Accept or decline the matter; permitted delivery precedes independent value review and billing. The synthetic value component follows the locked 70/85/100/120-percent achievement breakpoints and lower contract cap. | [Matter permission](../../enterprise/operations/docs/matters.md), [ADV-217 payout policy](../../enterprise/operations/docs/advisory-policy.md) |
| Close and independent review | Reconcile economic subledgers to books, bind the reviewed balances, then close. Invalid actions cannot partially post. Cash, inventory, receivables, deferred revenue and outstanding obligations persist. | [Source control assertions](../../enterprise/operations/docs/controls.md) |

The exact reviewed public bytes, reuse decisions and numerical assumptions are in
[the operating source audit](WHOLE_COMPANY_SOURCE_AUDIT.json). Documentation and
mechanisms are adapted; company histories, personnel records and private scenario
inputs are not training fixtures.

## Observations, roles and time

An episode starts without its monthly supporting records. Requesting evidence
schedules delivery; each action, including a rejected action, advances the clock.
A month has an 80-action limit. Standard and stress populations differ in evidence
and cash-collection delay and in the frequency of supported exceptions.

Research qualification, corrected-replicate and assay outcomes are withheld until
the corresponding review action. An agent does not receive the seed, latent
scenario dictionary or private edition parameters. A later result cannot justify
an earlier unsupported decision.

`legal_actions(observation)` and `observation['action_mask']` use only released
information and current operational state. The optional `actor` argument restricts
the legal-action list to a simulated seat. The mask provides feasibility, not the
best strategy: killing research, deferring deployment or bypassing capture can be
legal while producing a different cost and operating result.

```python
from sable_harbor_env.whole_company_gym import WholeCompanyEnv

env = WholeCompanyEnv(split="test", periods=3)
observation, info = env.reset(seed=17)
# Your policy chooses an action; info['action_mask'] lists its valid alternatives.
observation, reward, terminated, truncated, info = env.step(0)
env.close()
```

The native engine can schedule multiple named seats. Passing a fixed `actor` to
`step` enforces its declared action role. These are simulated responsibilities;
they do not establish independent real-world identities or authenticate a team.
The HTTP service owns credentials and manager/actor separation.

## Interpret the grade honestly

- `valid_close` means every requested month closed and accounting/operating
  invariants hold.
- `success` also requires no remaining due payroll, vendor, intercompany or host
  payment obligations. A cash-constrained but coherent close can therefore be
  valid and unsuccessful.
- A supported hold resolves a business without producing output. Compare
  `business_resolutions` with `business_outputs` and `operating_outputs`.
- Outstanding receivables, unearned subscription revenue and host payments not yet
  due are legitimate carried balances. The report keeps them visible.
- Return is a declared training reward, not accounting profit or a professional
  decision-quality opinion. It rewards accepted output and closes, penalizes
  invalid commands and time use, and includes a small expense penalty. Review
  `net_income`, backlog, obligations and per-business outcomes separately.

Journal reperformance rebuilds every book from opening balances and retained
postings. Other checks reconcile receivable claims, payables, inventory,
intercompany balances, host liabilities, deferred revenue, expenditure ceilings,
workforce identity and capacity. Replay independently executes the recorded
commands and compares the entire export; recomputing an outer hash cannot make a
changed journal valid.

## Scope and assumptions

This operating world represents six entity books (`SHI`, `SHIH`, `PS`, `RWH`, `ARU`,
`BST`) but posts the authored operating flows only to SHI, RWH and ARU. It does not
manufacture activity for dormant books or turn named products into legal entities.
The [entity decision record](../../docs/governance/2026_ENTITY_AND_BOARD_GOVERNANCE_DECISIONS.md)
explains that boundary; current public accounting sources govern the company's
actual modeled entity and tax detail.

Amounts, counts, economic rates, scenario probabilities, four capacity units per
available position, one extra later-month capacity unit per qualified transfer,
80-action horizon and expenditure ceiling calculation are explicit software
fixtures. They are not observed company performance, calibrated causal
elasticities, approved staffing or delegated legal amounts. The Advisory payout
breakpoints come from the existing public policy; its fixture fees and outcomes
remain synthetic.

This layer does not implement real tax calculations, actual banking, rich board
psychology, permanent appointments, engineering qualification, legal permission,
production access control, optimized mine/rail schedules or unrestricted agent
code execution. Broader capital and governance interventions use the separately
retained strategic mechanics; operational action names confer no board authority.
Language comprehension and transfer to real enterprises require separate evidence.

Evaluator editions may override only six bounded existing parameters:

| Parameter | Accepted integer range |
|---|---:|
| `evidence_delay` | 1–12 actions |
| `collection_delay` | 1–20 actions |
| `operating_cash` | 500–200,000 cents per funded fixture book |
| `payroll_cost` | 100–600 cents per occupied fixture position |
| `experiment_cost` | 50–600 cents per attempt |
| `supplier_units` | 1–12 units |

These change a scenario, not company canon. A private evaluator may retain those
inputs; a native export is a manager artifact and includes its edition for replay.

## Verification and compatibility

```bash
python -m pytest environments/enterprise/tests/test_whole_company.py -q
python -m pytest environments/enterprise/tests/test_whole_company_learning.py -q
python environments/enterprise/examples/verify_whole_company_source_audit.py
```

The engine tests cover 12-month carryforward, role restrictions, observation-only
masks, delayed and withheld evidence, budget/staffing constraints, partial payment
and later settlement, research correction, quarantine, deferred revenue, host
payment timing, replay tampering, forks, edition bounds and Gymnasium. A passing
engineering suite does not certify the economic assumptions or a real control.

Version 1 is preserved in `whole_company_legacy.py`. Its syntax tree matches the
original committed implementation; formatting is the only source change. Replay
and fork dispatch by the stored version. Version 2 does not reinterpret an old
record or promise checkpoint compatibility across changed action/reward semantics.
