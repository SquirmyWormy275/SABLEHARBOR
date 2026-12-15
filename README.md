# SABLE HARBOR

<img src="assets/brand/logos/sable-harbor__reverse-horizontal.png" alt="Sable Harbor" width="360">

Source-grounded synthetic enterprise simulator with defended operating mechanisms,
exact replay, and published results where learned policies still fail specific
constraint cases: evidence timing, delayed cash obligations, and business output
versus mere period close.

The contribution is an executable company with dated evidence, role constraints,
shared books and independently checked journals, plus reproducible agent baselines.
In the published seven-business task, learned policies finish every evaluated period
but trail the reference scheduler on output; all three learned checkpoints also
trail masked random on Cradle. In the separate cash-constrained task, the current
learner beats masked random but still trails the reference on return and retains
three failures. The cards distinguish measured outcomes from unmeasured rates.

**Cite or reproduce:** [Transactional integrity and evidence timing](environments/enterprise/benchmarks/transactional-integrity.md) ·
[Liquidity and delayed obligations](environments/enterprise/benchmarks/liquidity-delayed-obligation.md) ·
[Multi-business operating output](environments/enterprise/benchmarks/multi-business-operating-output.md)

[Capability matrix](environments/enterprise/benchmarks/capability-matrix.md) ·
[Minimal Gymnasium example](environments/enterprise/examples/graded_gym_episode.py) ·
[Why the numbers look like this](environments/enterprise/EVALUATION.md)

## Train an agent in the public environment

From the cloned repository root, in an active Python 3.11+ virtual environment,
install, run a short graded company-close episode, then replay its full journal:

```bash
python -m pip install './environments/enterprise[gym]'
python environments/enterprise/examples/graded_gym_episode.py --seed 42 --output var/environment/company.json
sable-company replay var/environment/company.json
```

Actual seed-42 output (grade excerpt): `success: true`, `elapsed_steps: 18`,
`invalid_actions: 0`; all nine goals and fourteen invariants pass. Replay returns
`"matches": true`. One journal posting, with the amount in integer cents:

```json
{"amount_minor": 4731, "credit": "goods_received", "debit": "inventory", "effective_at": 5, "id": "J-1", "recorded_at": 5, "source": "receipt"}
```

The [environment guide](environments/enterprise/README.md) explains the contracts,
training and seven-business episodes. Everything above runs locally from public
files, without a model provider, GPU or Alexandria account. Alexandria is the
separate commercial control panel; [delivery and boundaries](environments/enterprise/DELIVERY.md)
distinguishes the released capabilities from remaining product work.

This is not a live ERP, a coding/terminal/browser benchmark, evidence of real-company
transfer, or an overall composite score. A successful tutorial is not a benchmark
result. The retained populations are small, synthetic and public.

<details>
<summary>Clone and prepare a Python environment</summary>

```bash
git clone https://github.com/SquirmyWormy275/SABLEHARBOR.git
cd SABLEHARBOR
python -m venv .venv-env
source .venv-env/bin/activate
```

On Windows, activate with `.venv-env\Scripts\activate` instead. Then run the three
commands above. The example uses the existing reference scheduler through Gymnasium;
replace its action selection to try your own policy.

</details>

## Explore the synthetic company

Sable Harbor is a synthetic enterprise and business-world sandbox with source-linked institutional records, models, and publications. It is a fully documented fictional company (industrial software, resource businesses, and professional services) whose contracts, accounts, organization charts, operating records, controls, and facility plans can be read, traced, and used without installing anything.

The company is fictional. The questions are practical: follow an invoice from contract to journal entry, investigate an acquisition, explore a mine or supply chain, or determine who makes a decision and who checks the work. The archive is designed so you can test audit, compliance, institutional-memory, or decision-support tooling against realistic source-linked records (including separate CLEAN and MESSY company histories) rather than synthetic tables that lack provenance.

**[Meet the company](https://github.com/SquirmyWormy275/SABLEHARBOR/wiki)** · **[Start here](docs/wiki/Start-Here.md)** · **[Try an audit exercise](docs/wiki/Audit.md)** · **[All files](https://github.com/SquirmyWormy275/SABLEHARBOR/wiki/Files)**

## Find what interests you

There is no need to read the archive from beginning to end. Pick a question, meet the people involved, and follow the records as far as you need.

| Your starting point | A route through the company |
|---|---|
| The businesses and their people | Visit the [company index](docs/wiki/Home.md), then explore the [organization charts](docs/organization/README.md) and [departments](docs/wiki/Home.md#departments-and-institutions). |
| Accounting or audit study | Begin with [audit practice](docs/wiki/Audit.md) or the [finance exercises](docs/finance/READER_EXERCISES.md). The [interactive workspace](docs/audit-suite/LOCAL_WORKSPACE.md) lets you work through an engagement. |
| An acquisition or investment | Follow the [industrial case guide](industrial/CASE_GUIDE.md) into the [planning models](docs/releases/INDUSTRIAL_CASE_RELEASES.md) and [legal records](docs/reader/transactions/README.md). |
| Operations and supply chains | Explore [industrial operations](industrial/operations/README.md), [ARU's transport business](docs/wiki/businesses/American-Resource-Utility.md), [Red Wash](docs/wiki/businesses/Pale-Sun-Red-Wash.md) or [Cradle](docs/wiki/businesses/Cradle.md). |
| Controls, security or recovery | Use the [control procedures](enterprise/ccf/PROCEDURES.md), [assessment workbench](enterprise/ccf/assurance/README.md) and [technology estate](enterprise/runtime/README.md). |
| Workplaces and facilities | Start with [locations](docs/wiki/Locations.md), then open the [maps and floor plans](geospatial/maps/facilities/ARTIFACT_INDEX.md) or [facility atlas](geospatial/facilities/README.md). |
| Data and reproducible models | Follow the [database guide](db/README.md) and the build instructions for the model you are using. |
| Testing tools against company histories | Use the [CLEAN / MESSY scenario intake guide](docs/audit-suite/CLEAN_MESSY_INTAKE.md). |

## Open an exercise

In five minutes, [follow a rail shipment into the ledger](docs/audit-suite/company-records/README.md#follow-a-rail-shipment-into-the-ledger). Match a waybill to a $210 switching charge, compare the two versions of the carrier’s invoice, and decide what evidence would establish payment. All four records open in your browser.

For a customer billing case, try [tracing an invoice](docs/reader/exercises/INVOICE.md). It connects a contract, dated movements, and journal entries. The [exercise index](docs/reader/exercises/README.md) also offers an [acquisition review](docs/reader/exercises/ACQUISITION.md) and a [contract review](docs/reader/exercises/CONTRACTS.md).

For a broader view, download the [operating review workbook](enterprise/operations/publications/operating-review-v1.0.0.xlsx). Start with **Results** or **Cash obligations**, then use the [finance guide](docs/finance/READER_EXERCISES.md) to follow the supporting transactions. The [accounting evidence packages](docs/finance/evidence/coverage/README.md) provide source records, reconciliations, and CSV/SQLite extracts.

The [company source library](docs/audit-suite/company-records/README.md) contains every retained record version of both company histories (the recovered 5,714-version snapshot plus declared authored additions). The records live in Git and can be read by cloud tools without a local workspace. See the [data availability guide](docs/audit-suite/DATA_AVAILABILITY.md) for what is company record versus recovery backup.

The [audit workspace](docs/audit-suite/LOCAL_WORKSPACE.md) supports requesting evidence, collecting originals, selecting samples, and preparing workpapers in separate CLEAN and MESSY cases. It is not required to read the published records.

For the November demonstration, open the [client records](docs/audit-suite/demo-2026-11/client-records/README.md): 70 artifacts in three preserved submissions (access-review exports, configuration and restoration records, narrated walkthroughs). See the [scope](docs/audit-suite/demo-2026-11/SCOPE.md) and [file delivery guide](docs/audit-suite/demo-2026-11/SOURCE_DELIVERY.md).

Each [exercise guide](docs/reader/USE_CASES.md) tells you what to open, what to do, and what to produce. Keep the release, scenario, and period together. A missing record is something to investigate, not something to fill in by guesswork.

## Take a look around

[<img src="geospatial/facilities/visitor/v08/artifacts/visitor-map-v08.png" alt="Sacramento campus visitor map" width="760">](geospatial/facilities/visitor/v08/artifacts/visitor-map-v08.png)

Explore the Sacramento campus plan in the [visitor PDF](geospatial/facilities/visitor/v08/artifacts/visitor-map-v08.pdf), or browse the [facility atlas PDF](geospatial/maps/SABLE_HARBOR_Facility_Atlas_v0.2.0.pdf). Plans include proposed work; the [location guide](docs/wiki/Locations.md) explains the difference between an operating site and a planned facility.

## Read and download

Read Markdown on GitHub, open PDFs for formatted documents, and download Excel workbooks for calculations. The [document library](docs/wiki/Library.md) groups publications by subject; the [full-text reading room](https://github.com/SquirmyWormy275/SABLEHARBOR/wiki/Reading) brings longer company records into the Wiki.

Looking for a particular file? Open **[All files](https://github.com/SquirmyWormy275/SABLEHARBOR/wiki/Files)**, choose a collection, and select the original. Documents, data, maps, artwork, code, and configuration are all included.

The [download guide](docs/reader/USE_CASES.md#downloads-and-tools) lists complete packages. Interactive maps and offline browsers run from a downloaded package or checkout, not inside GitHub. The [offline technical and site review edition](docs/releases/CLOSEOUT_EVIDENCE_RELEASES.md) also lets you keep review notes locally.

## Dates and status

Some records describe company history; others are forecasts, proposals, or earlier editions. Check the date and status when comparing them. A construction plan does not mean the facility has been built, and a test plan does not mean the test was performed.

You do not need to learn the archive's decision codes to explore the company. When you need the history behind a fact, [Records and decisions](docs/wiki/Records-and-Decisions.md) brings it together. The [source and format guide](docs/reader/SOURCES_AND_FORMATS.md) explains what to do when records disagree, and [decisions and remaining work](docs/wiki/Open-Questions.md) distinguishes completed work from what comes next. Released exercises keep their original sources and assumptions.

## Work with the archive

| Folder | What is inside |
|---|---|
| [docs/wiki](docs/wiki/README.md) | Company articles and reading guides. |
| [docs](docs/) | Governance, organization, legal and financial records. |
| [enterprise](enterprise/README.md) | Operating and financial models, controls, technology records and the audit service. |
| [industrial](industrial/README.md) | Industrial operating and investment cases. |
| [geospatial](geospatial/README.md) | Maps, facilities and geographic records. |
| [blackridge](blackridge/README.md) | The separate Blackridge case. |
| [tools](tools/) | Build, publication and review utilities. |

[Contributing](CONTRIBUTING.md) explains how to make changes and check them. [Maintainer rules](MAINTAINERS.md) cover source records and publication. The repository keeps the originals; the Wiki makes them easier to explore.

[Business dossiers](docs/business-lines/README.md) · [Controlled documents](docs/CONTROLLED_DOCUMENT_INDEX.md) · [Brand assets](assets/brand/README.md) · [Wiki publication](docs/wiki/README.md)

Original software and the public environment training fixtures are available under Apache-2.0. Company records, artwork, and third-party materials have separate terms. See [software and content licensing](LICENSE.md).
