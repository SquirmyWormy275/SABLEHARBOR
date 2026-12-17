# SABLE HARBOR

<img src="assets/brand/logos/sable-harbor__reverse-horizontal.png" alt="Sable Harbor" width="360">

Sable Harbor is a source-grounded synthetic enterprise simulator with exact replay.
Agents act within assigned roles, work from dated evidence and post to shared
books. An independent grader checks the journals.

In the original seven-business benchmark, learned policies close every evaluated period
but trail the reference scheduler on output. On Project Cradle, all three learned
checkpoints lose to masked random. In the delayed-cash benchmark, the
Monte Carlo learner beats masked random on completion but trails the reference
on return. The policy trained with seed 42 exhausted its action budget in
all three failures.

An [opt-in progress-tie policy](environments/enterprise/results/unified-progress-v1/README.md)
now improves delayed-cash return in four of six matched batches (+1.51% for
training-seed 0 under stress), with two return regressions and unchanged completion.
That candidate leaves the three seed-42 failures open; the default policy is unchanged.

A separate [pooled decision-state learner](environments/enterprise/results/unified-state-pool-v1/README.md)
completes 180/180 evaluations versus 179/180 on a frozen fresh operating holdout.
It closes one new seed-42 budget failure; two stress-return batches regress and
Cradle remains inconsistent. That study does not reevaluate the original published
failures, and both candidates remain opt-in research.

An [opt-in Cradle capture rule](environments/enterprise/results/whole-company-capture-v1/README.md)
now improves Cradle output, total seven-business output and return in all 12
matched published/fresh-holdout cells. It keeps the original Q tables, matches
reference Cradle output and preserves 360/360 completion. Longer episodes, more
unseen states and four business-output regressions remain disclosed.

An [explicit optional-capital abstention policy](environments/enterprise/results/unified-capital-abstention-v1/README.md)
now closes all three original delayed-cash failures: 177/180 → 180/180 completion.
A separate fresh holdout improves 352/360 → 360/360 using the same original
MC tables. It declines the sole optional proposal, preserves the focal RNG draw
and retains all cash/output regressions. This is a bounded abstention prior,
not a learned investment discriminator; default policies remain unchanged.

**[Citable note](environments/enterprise/benchmarks/CITABLE_NOTE.md)** ·
[Results table](environments/enterprise/benchmarks/RESULTS_TABLE.md) ·
[Capability matrix](environments/enterprise/benchmarks/capability-matrix.md)

**Benchmark cards** · [Transactional integrity and evidence timing](environments/enterprise/benchmarks/transactional-integrity.md) ·
[Liquidity and delayed obligations](environments/enterprise/benchmarks/liquidity-delayed-obligation.md) ·
[Multi-business operating output](environments/enterprise/benchmarks/multi-business-operating-output.md)

[Minimal Gymnasium example](environments/enterprise/examples/graded_gym_episode.py) ·
[Why the numbers look like this](environments/enterprise/EVALUATION.md)

## Train an agent in the public environment

From the repository root in an active Python 3.11+ virtual environment, run a
graded company close with the reference scheduler and replay its full journal.

```bash
python -m pip install './environments/enterprise[gym]'
python environments/enterprise/examples/graded_gym_episode.py --seed 42 --output var/environment/company.json
sable-company replay var/environment/company.json
```

Seed 42 returns `success: true`, `elapsed_steps: 18` and `invalid_actions: 0`.
All nine goals and fourteen invariants pass. Replay returns `"matches": true`.
The first journal entry records the amount in integer cents.

```json
{"amount_minor": 4731, "credit": "goods_received", "debit": "inventory", "effective_at": 5, "id": "J-1", "recorded_at": 5, "source": "receipt"}
```

The [environment guide](environments/enterprise/README.md) covers contracts,
training and seven-business episodes. The public package runs locally without
a model provider or GPU. [Alexandria is separate](environments/enterprise/DELIVERY.md).

The tutorial grade is separate from the benchmark results. The benchmarks use
small, public, synthetic populations. They give no overall score or evidence
of transfer to real companies. The retained JSON does not measure batch rates for
evidence completeness or exact replay. This is neither a live ERP nor a coding,
terminal or browser benchmark.

<details>
<summary>Clone and prepare a Python environment</summary>

```bash
git clone https://github.com/SquirmyWormy275/SABLEHARBOR.git
cd SABLEHARBOR
python -m venv .venv-env
source .venv-env/bin/activate
```

On Windows, activate with `.venv-env\Scripts\activate`. Run the three commands
above, then replace the scheduler’s action selection to try your own policy.

</details>

<a id="explore-the-synthetic-company"></a>

## Explore the company archive

This repository also holds the full, source-linked archive of the fictional
company. You can read the records in your browser without installing anything.

**[Archive home](docs/wiki/Home.md)** · **[Audit exercises](docs/wiki/Audit.md)** · **[All files](https://github.com/SquirmyWormy275/SABLEHARBOR/wiki/Files)**

<a id="find-what-interests-you"></a>

### Rooms of the archive

| Room | Where to start |
|---|---|
| [Businesses & people](docs/wiki/businesses/README.md) | Meet the teams behind the seven businesses and see what each produces. |
| [Audit & accounting](docs/wiki/Audit.md) | Trace an invoice to the ledger, reconcile an acquisition or test a control. |
| [Maps & facilities](docs/wiki/Locations.md) | Find offices and floor plans. Check which sites are operating and which are proposed. |
| [Source decisions](docs/wiki/Records-and-Decisions.md) | Trace a company fact to the decision behind it and see what changed. |
| [Legal & transactions](docs/reader/transactions/README.md) | Read agreements, check approvals and identify missing records. |
| [CLEAN/MESSY](docs/audit-suite/CLEAN_MESSY_INTAKE.md) | Choose one of two alternative company histories for each audit test run. |

### Open an exercise

**Was the carrier paid?** In five minutes, [follow a rail shipment into the ledger](docs/audit-suite/company-records/README.md#follow-a-rail-shipment-into-the-ledger).
Match a waybill to a $210 switching charge, compare two versions of the invoice
and decide what would prove payment. All four records open in your browser.

The [exercise index](docs/reader/exercises/README.md) covers [customer billing](docs/reader/exercises/INVOICE.md),
[acquisitions](docs/reader/exercises/ACQUISITION.md) and [contracts](docs/reader/exercises/CONTRACTS.md).
For the [operating review workbook](enterprise/operations/publications/operating-review-v1.0.0.xlsx),
start with **Results** or **Cash obligations** and follow the
[finance guide](docs/finance/READER_EXERCISES.md) to the [supporting records and reconciliations](docs/finance/evidence/coverage/README.md).

The [company source library](docs/audit-suite/company-records/README.md) includes
both histories in Git, including the recovered 5,714-version snapshot and later
authored additions. Check [which files are records and which are backups](docs/audit-suite/DATA_AVAILABILITY.md).
The optional [audit workspace](docs/audit-suite/LOCAL_WORKSPACE.md) lets you request evidence,
select samples and prepare workpapers in separate CLEAN and MESSY cases.

The [November demonstration](docs/audit-suite/demo-2026-11/client-records/README.md)
has 70 artifacts in three submissions covering access reviews, configuration,
restoration and narrated walkthroughs. Check the [scope](docs/audit-suite/demo-2026-11/SCOPE.md)
and [delivery guide](docs/audit-suite/demo-2026-11/SOURCE_DELIVERY.md).

### Take a look around

[<img src="geospatial/facilities/visitor/v08/artifacts/visitor-map-v08.png" alt="Sacramento campus visitor map" width="760">](geospatial/facilities/visitor/v08/artifacts/visitor-map-v08.png)

[Visitor PDF](geospatial/facilities/visitor/v08/artifacts/visitor-map-v08.pdf) ·
[Maps and floor plans](geospatial/maps/facilities/ARTIFACT_INDEX.md) ·
[Facility atlas PDF](geospatial/maps/SABLE_HARBOR_Facility_Atlas_v0.2.0.pdf)

### Read and download

Browse the [document library](docs/wiki/Library.md) by subject or open the
[full-text reading room](https://github.com/SquirmyWormy275/SABLEHARBOR/wiki/Reading).
[Download workbooks, interactive maps and offline browsers](docs/reader/USE_CASES.md#downloads-and-tools)
to use them locally. The [offline review edition](docs/releases/CLOSEOUT_EVIDENCE_RELEASES.md)
also keeps your notes on your machine.

### Dates and status

Keep the release, scenario and period together. A plan alone cannot establish
that a facility opened or a test took place. Check dates and status to distinguish
history from forecasts, proposals and earlier editions. Released exercises keep
their original assumptions. If records conflict or evidence is missing, consult
the [source and format guide](docs/reader/SOURCES_AND_FORMATS.md) and
[open questions](docs/wiki/Open-Questions.md).

### Work with the archive

[Business dossiers](docs/business-lines/README.md) · [Organization charts](docs/organization/README.md) ·
[Departments](docs/wiki/Home.md#departments-and-institutions) · [Controlled documents](docs/CONTROLLED_DOCUMENT_INDEX.md) ·
[Brand assets](assets/brand/README.md)

[Company models](enterprise/README.md) · [Industrial cases](industrial/README.md) ·
[Geospatial records](geospatial/README.md) · [Blackridge](blackridge/README.md) ·
[Database guide](db/README.md) · [Tools](tools/)

[Contributing](CONTRIBUTING.md) · [Maintainer rules](MAINTAINERS.md) · [Wiki publication](docs/wiki/README.md)

Original software and public environment training fixtures use Apache-2.0.
Company records, artwork and third-party materials have [separate terms](LICENSE.md).
