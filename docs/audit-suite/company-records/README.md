# Complete retained company records

These are the actual retained synthetic company records, included directly in Git. An ordinary clone contains **all 16,689 source versions across 1,800 source systems**: the 5,714 versions and 922 systems of the recovered source-only company snapshot, plus 10,975 later authored versions in 878 systems, declared as twenty-four authored extensions. Open the JSON, text and binary files directly; no local launcher, external drive, credentials or generator is needed.

The [data availability record](../DATA_AVAILABILITY.md) explains publication and recovery. The narrower [November client submissions](../demo-2026-11/client-records/README.md) provide a ready-to-use exercise with correspondence and walkthroughs. This directory supplies the broader company source history behind that kind of work.

| History | Native source branch | Source versions | Systems | Complete source provenance |
| --- | --- | ---: | ---: | --- |
| [History 01](history-01/) | HARBOR-OPERATIONS-A | 8,294 | 883 | [provenance.jsonl](history-01/provenance.jsonl) |
| [History 02](history-02/) | HARBOR-OPERATIONS-B | 8,395 | 917 | [provenance.jsonl](history-02/provenance.jsonl) |

The histories are separate alternatives. Preserve the branch, system, record and version when joining records; do not add the two histories together as one company population. The [manifest](manifest.json) lists every file and preserves each original identity, source version, business-event time, availability time, import time, origin, source hash and delivery hash. Its systems register also retains every source owner. Each provenance line joins on the same five identity fields and retains the complete source provenance, ingestion command identifier and input digest. In particular, qualification, completeness, authority, control mappings and source relationships remain available.

For audit-software testing, [the CLEAN/MESSY intake guide](../CLEAN_MESSY_INTAKE.md)
maps History 01 to CLEAN and History 02 to MESSY and explains how to import one
verified history at a time while retaining native identities and dates.

Of the 16,689 files, **16,684 retain their exact original bytes**. Five are explicitly marked derivatives: only absolute workstation `source_root` or `runtime_root` values were replaced with consistent `local-source:` locators. Their original hashes and changed JSON field paths remain in the manifest. No source facts, record versions or historical errors were removed. The file extensions reflect the retained source media types: 16,671 JSON files, 12 small binary source objects and six text files.

## Follow a rail shipment into the ledger

Which record first shows that Blood, Sweat & Tears Railway Company approved a $210 switching charge? What would you need to see to establish that the carrier was paid? Allow five minutes. All four files open in a browser and belong to **History 01** (`HARBOR-OPERATIONS-A`), November–December 2027.

1. Open the [November 29 rail waybill](history-01/logistics-history.rail_waybill/WB-LOG-0013-v0001.json). In `detail.car`, read the reporting mark and car number together. Note the waybill ID and the time of the switch under `interchange_switch.performed_at`.
2. Open [freight invoice FI-LOG-0014, version 1](history-01/logistics-history.carrier_freight_invoice/FI-LOG-0014-v0001.json). Match its single invoice line to the waybill using the car, switch time and waybill ID. Record the amount, the vendor invoice number and `detail.status`.
3. Compare [the same invoice, version 2](history-01/logistics-history.carrier_freight_invoice/FI-LOG-0014-v0002.json). What changed in `detail.status`, and who appears in `detail.approved_by`? Use `event_at` for the time of the action and `available_at` for the time the record became available.
4. Read the [December 6 journal entry](history-01/finance-history.journal_entry/JE-LOG-FRT-BVSC-202711-v0001.json). Check which invoice version appears under `upstream_native_refs_available_at_event.support`. Match the vendor invoice number to the line memos and name the accounts debited and credited for $210.

Write two sentences. Cite the invoice version and event date that support approval. Then explain what the journal credit establishes and name one additional record you would request to verify settlement of this particular invoice.

## Authored additions after the recovered snapshot

The manifest `snapshot` keeps the recovered database hash and size together with `base_source_version_count` (5,714) and `base_source_system_count` (922). Each later addition is declared in `snapshot.authored_extensions` with its import time, origin, input sources, systems, version count and the hash of the manifest it extends; the verifier checks that declaration against the delivered records.

`WORKPLACE-CAPACITY-2027-V1` (imported 6 November 2026, origin `AUTHORED_TRAINING_SOURCE`) adds `workplace-history.capacity_register`, `workplace-history.workplace_assignment` and `workplace-history.headcount_capacity_bridge` to each history: 23 versions in History 01 and 16 in History 02. They reconcile each history's own named affiliation register to the planning desk capacity in [`geospatial/facilities/SPACE_REGISTER.json`](../../../geospatial/facilities/SPACE_REGISTER.json). Capacity is planning capacity, assignment is not attendance, and open, conflicting, provisional and not-evaluated items are recorded as such in each history. Each history records its own assignments, timing and exceptions; do not combine them.

Ten further extensions, imported together on 6 November 2026 with the same origin, add the company's 2027 operating record. Each is a linked documentary trail: requests, approvals, third-party documents, receipts, system logs and the general-ledger postings in `finance-history.journal_entry` that cite them.

| Extension | What it adds | History 01 | History 02 |
| --- | --- | ---: | ---: |
| `SHARED-MASTER-2027-V1` | Vendor onboarding, tax-ID and bank-detail verification, vendor and carrier masters, chart of accounts, cost centers and the 2027 close calendar | 352 | 366 |
| `FACILITIES-SECURITY-2027-V1` | Seat requests, work tickets, badges, visitor and escort logs, after-hours exceptions and access removal | 339 | 320 |
| `PERMITTING-ENVIRONMENT-2027-V1` | Building permits, plan review, inspections and hearings; environmental packets for Red Wash, the rail corridor and Cradle; cultural-resource clearance and tribal consultation; asset-retirement estimates | 169 | 172 |
| `LOGISTICS-OPERATIONS-2027-V1` | Transport orders, waybills, bills of lading, scale tickets, proof of delivery, freight invoices, assays, quality holds, production logs, mass balances and inventory counts | 272 | 278 |
| `CLOSE-ESTIMATES-2027-V1` | Subsequent-event packs, period cut-off populations, an allowance-estimate revision chain, identity resolution and request-list submissions | 211 | 208 |
| `CRM-CUSTOMERS-2027-V1` | Opportunities, quotes, activities, customer onboarding and credit, exemption certificates, invoices, receipts, dunning, support tickets and service credits | 259 | 256 |
| `TRAVEL-EXPENSE-2027-V1` | Corporate cards and statements, travel requests, expense reports with receipts, petty cash and office-supply purchasing | 297 | 293 |
| `PAYROLL-HR-2027-V1` | Payroll registers, timesheets, funding, tax deposits and filings, payroll-to-ledger reconciliation, credentials, background checks, leave, separations and prevailing-wage reports | 306 | 299 |
| `TRADE-COMPLIANCE-2027-V1` | Classification, restricted-party screening, foreign-person and visit records, licences, technology control plans, export determinations and training | 270 | 265 |
| `GOVERNANCE-COMPLIANCE-2027-V1` | Insurance, retirement-plan administration, product-safety declarations, continuity tests, vendor risk, tax provision, grants, ethics cases, legal holds and master-data changes | 265 | 248 |

Five more extensions, imported together later on 6 November 2026, complete the 2027 operating record:

| Extension | What it adds | History 01 | History 02 |
| --- | --- | ---: | ---: |
| `ASSETS-LEASES-2027-V1` | Capital requests, asset register and depreciation, capitalization decisions, lease abstracts and measurement schedules, and executed-contract hash checks | 195 | 196 |
| `EHS-MAINTENANCE-2027-V1` | Maintenance work orders and preventive schedules, safety incidents and logs, spill notifications and waste manifests, emissions monitoring, calibration certificates, engineering changes and community grievances | 195 | 191 |
| `IT-ASSETS-2027-V1` | Device issue and return, device-management enrollment and remote actions, software entitlements and seat counts, and SaaS renewals with prepaid amortization | 179 | 174 |
| `TREASURY-INTERCOMPANY-2027-V1` | Bank statements and reconciliations, merchant statements and reserves, intercompany agreements, recharges, allocations and settlements, transfer-pricing support and research-credit support | 185 | 179 |
| `ANTICORRUPTION-PUBLIC-AFFAIRS-2027-V1` | Third-party anti-corruption due diligence and payment reviews, lobbying engagements and reports, official-interaction and hospitality logs, and charitable giving | 188 | 193 |

Seven further extensions, imported together on 6 November 2026, add company corrections and carry the record through 31 December 2027 and year-end close:

| Extension | What it adds | History 01 | History 02 |
| --- | --- | ---: | ---: |
| `CORRECTIONS-2027-V1` | Accrual reversals, an allowance release, a ratification of earlier sign-offs, an approved master-data correction and the review records behind them | 12 | 10 |
| `FY2027-REVENUE-V1` | August–December billing, receipts, dunning, renewals, a bankruptcy claim file, sales-tax returns, receivable reconciliations, agings and confirmations | 276 | 301 |
| `FY2027-SPEND-V1` | Card statements and reconciliations, travel and expense, petty cash, office supplies, IT and SaaS year-end, and vendor information returns | 323 | 331 |
| `FY2027-PEOPLE-V1` | Payroll year-end tie-out, fourth-quarter filings, W-2 reconciliation, retirement-plan and benefits year-end, hires, retirements and the merit cycle | 171 | 173 |
| `FY2027-OPERATIONS-V1` | August–December logistics and production, the 31 December physical inventory, maintenance, safety, calibration, impairment reviews and the PP&E roll-forward | 332 | 335 |
| `FY2027-COMPLIANCE-V1` | Second-half trade, anti-corruption, insurance renewals, vendor risk, tax, ethics, legal hold, continuity, permitting, annual certifications and the fourth-quarter compliance report | 219 | 209 |
| `FY2027-TREASURY-CLOSE-V1` | July–December bank and intercompany reconciliations, funding, cut-off, allowance revisions, subsequent events, year-end close tasks, trial balances and the annual request list | 343 | 347 |

One further extension, imported on 18 December 2026, adds the company's mail and calendar platform and staff cover:

| Extension | What it adds | History 01 | History 02 |
| --- | --- | ---: | ---: |
| `CORRESPONDENCE-2027-V1` | Workspace tenant, admin-role and mail-retention configuration, the mailbox register, recurring calendar series, recorded absences and delegations, the platform audit log (holds, retention runs, permission changes, searches and exports), and Internal Audit's December evidence requests with their productions and produced messages in RFC 5322 form | 120 | 114 |

Produced messages carry the exact message bytes in `detail.rfc5322` and a SHA-256 that matches the production manifest. Mail dated before 2027 appears in productions only as counted items without content, because company records do not establish who wrote it. A calendar invitation never shows that a meeting took place.

The two histories share natural keys such as person, vendor, account and site identifiers, but each records its own completeness, timing and exceptions. Open, conflicting, provisional and not-evaluated items stay explicit in the records.

These are fictional company records and local reference exercises. Their own provenance and scope limitations remain authoritative; possession of a record does not establish real employment, deployment, compliance, or audit sufficiency. Source chronology is retained, including records with future fictional dates. This snapshot is complete for the two populated source tables (`systems` and `versions`), not a claim that every possible company fact was ever authored. Evaluator packages and live workspace authentication are separate from company evidence.

From the repository root, verify the complete delivered population with standard Python:

```sh
python3 -m tools.audit_suite.company_record_delivery verify --root docs/audit-suite/company-records
```

Verification checks every member, source/delivery relationship, provenance digest, system membership and count. It reports 16,689 versions, 1,800 systems, 16,684 originals and five derivatives. It does not need the original private database. The manifest is a checksum inventory, not an independent signature; retain the Git commit when citing this edition.
