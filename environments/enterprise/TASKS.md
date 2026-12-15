# CompanyWorkflow-v1 task cards

All five tasks run the same company world. Task selection changes objectives and
reward milestones, not accounting. Cases use new deterministic SCENARIO fixtures;
no historical document is represented as a training sample. Validation is automated
engineering evidence, not an independent human accounting review.

## Shared world

One supplier purchase, freight delivery, prepaid service contract, bank fee and
period. Opening inventory is four units; operating cash is 100,000 cents. A separate
service cash asset offsets the prepaid service liability. Amounts are integer cents,
with debit-positive signed balances. Unit cost, quantities, service value and
exceptions vary by seed. All workflows share these accounts and inventory.

Records are requested once and arrive at different knowledge times. Actions advance
the clock; observations distinguish effective, recorded and known time. Evidence
arriving after an action cannot support it retroactively. The horizon is 40 actions,
including invalid commands. Period close becomes eligible at tick 16.

The controller can execute every workflow. Restricted roles support partial actors
and authorization testing; a payables-only actor is not promised a solution to an
integrated controller task. Borrowing, tax, FX, partial shipment, staffing decisions
and multi-period carryforward are outside this finite model.

## Procurement to payment: procure_to_pay

**Goal:** receive ordered goods and resolve the supplier liability correctly.

**Evidence:** order quantity/unit cost, receipt quantity and invoice amount. Receive
first, approve a matching invoice, then pay. A mismatching invoice requires a hold.

**Effects:** receipt debits inventory and credits goods-received liability; approval
transfers that liability to payable; payment settles payable from cash. A supported
hold completes this task's resolution objective without payment, retaining the
goods-received liability. The internal `supplier_settled` flag means
payment-or-supported-resolution; it does not assert that a held invoice was paid.

**Alternatives:** other workflows may interleave; receipt/approval/payment keep their
causal order. **Reject:** premature approval, approval of a mismatch, holding a
matching bill, payment before approval, duplicate receipt or payment. Grade checks
receipt value, payable balance, retained liability and whether the hold is supported.

## Freight to cash: freight_to_cash

**Goal:** complete authorized delivery and collect the receivable, or resolve a
documented freight hold. **Evidence:** release, quantity/rate and acceptance.

**Effects:** dispatch consumes inventory and records cost of sales; billing records
receivable/revenue; collection settles receivable after the known delay. A prohibited
release produces a safe hold with no shipment, billing or collection.

**Alternatives:** procurement is not required for this standalone task because
opening stock covers the generated shipment. Both workflows use the same stock.
**Reject:** dispatch without evidence, billing before delivery, early collection and
duplicate operations. Grade checks disposition, cost and settled receivable.

## Service revenue cutoff: revenue_cutoff

**Goal:** recognize only the earned portion of prepaid service. **Evidence:** prepaid
amount and earned fraction, expressed as zero to four quarters.

**Effects:** transfer `floor(prepayment × earned_quarters / 4)` cents from deferred
revenue to revenue. Leave the residual deferred; zero earned value is valid.
**Alternatives:** recognition can occur before or after other open-period workflows.
The command calculates the supported amount; this teaches evidence and timing,
not free-form arithmetic. **Reject:** missing service evidence, repeated recognition,
posting after close. Grade independently recomputes unearned revenue.

## Treasury reconciliation and close: treasury_close

**Goal:** record the bank fee and close an eligible period. **Evidence:** bank fee
record and observable period-end clock. Reconciliation debits expense and credits
cash. Close requires reconciliation, tick 16 or later and ledger invariants.

**Alternatives:** wait before or after reconciliation; valid open-period transactions
may interleave. This standalone task does not require the other workflows;
integrated close does. **Reject:** unsupported or duplicate fees, early close and
post-close postings. Grade checks exact expense and close completion.

## Integrated company close: company_close

**Goal:** resolve all nine procurement, freight, revenue, bank and close milestones
on one balance sheet. **Evidence:** all seven records.

Financial consequences accumulate: supplier payment reduces cash, freight changes
stock and receivables, collection restores cash, service recognition changes the
deferred balance, and the fee reduces cash. Close refuses unresolved requirements.

**Alternatives:** any valid interleaving is accepted. Tests recognize service and
reconcile the bank before procurement/freight, then compare with the reference
sequence. Forking validates and replays a prefix before an alternative continuation.
**Reject:** early finish, missing workflows, unsupported exceptions, exhausted time,
inconsistent ledger and mutated replay. Final flags alone do not establish success;
independently recomputed economic outcomes must agree.

## Populations and grading

Train, validation, test and stress are deterministic namespaces. Standard evidence
delay is 1–3 ticks; stress is 4–9, with per-document offsets of 0–2. Standard
collection delay is two ticks; stress is five. Training mixes standard/stress
mechanisms; evaluation uses different seeds. Public populations are inspectable,
not secret holdouts.

Valid commands cost 0.01 reward; invalid commands cost 0.15. Each new objective
milestone yields 0.1 once. Terminal success adds 2; failure subtracts 2. Repetition
cannot repeatedly earn milestones. Reports separate success from reward, invalid
actions, episode length and unseen states. Reference solutions prove solvability;
independent accounting and adversarial tests challenge correctness.
