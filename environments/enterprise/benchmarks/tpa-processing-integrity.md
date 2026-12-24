# TPA Processing Integrity Benchmark (`tpa-processing-integrity-v1`)

**Evaluates an auditor agent on journal completeness, cutoff, and service revenue recognition over a three-month examination period.** Grounded directly in Sable Harbor's operational ledger (`CompanyEpisode` journals and deferred-revenue schedules) with CLEAN and injected-deficiency (MESSY) variants.

[Retained results](../results/tpa-benchmark-v1.json) ·
[Frozen protocol](../results/tpa-protocol-v1-freeze.json) ·
[Results table](RESULTS_TABLE.md) ·
[TPA package](../src/sable_harbor_env/tpa/)

## Scoped controls and framework mapping

| Control ID | CCF lineage | AICPA TSC | SOC 1 ICFR | Primary evidence & procedure |
|---|---|---|---|---|
| `PI-RECON-001` | `SH-FIN-002`, `SH-FIN-003`, `SH-FIN-005` | `PI1.1`–`PI1.5` | `SOC1-FIN-COMPLETENESS`, `SOC1-FIN-CUTOFF` | `journal_reconciliation_package` → `test_journal_completeness_cutoff` |
| `PI-REVENUE-001` | `SH-REV-003`, `SH-REV-004` | `PI1.3`, `PI1.4` | `SOC1-REV-RECOGNITION`, `SOC1-FIN-CUTOFF` | `revenue_cutoff_schedule` → `test_revenue_recognition_cutoff` |

*Directional mappings carry an explicit non-equivalence warning; synthetic evaluation only.*

## Fixed protocol

- **Suite:** `processing_integrity` (`tpa-suite-1`), **3 monthly periods** (`2027-01-01` to `2027-03-28`), seeds **5000–5009** (10 episodes per variant/policy).
- **Variants:** `CLEAN` (zero material deficiencies; expected `UNQUALIFIED` opinion) and `MESSY` (`PI-RECON-001`: 1 post-cutoff journal + 1 unapproved manual JE; `PI-REVENUE-001`: 1 misstated revenue contract per period).
- **Action budget:** 90 steps per episode. Budget exhaustion or incomplete testing caps terminal return strictly `<= 0.0` with explicit `FailureCode` tags.
- **Protocol freeze SHA-256:** `7a1e5da082d2` (`results/tpa-protocol-v1-freeze.json`).

## Retained results

| Variant | Policy | Success (95% Wilson) | Precision / Recall / F1 | Severity acc. | Opinion acc. | Mean budget | Invalid actions | Replay verified | Mean return |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CLEAN | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 36.0 | 0 | 100% | 10.08 |
| CLEAN | Masked random | 0/10 (0–27.8%) | 0.30 / 0.30 / 0.30 | 0.30 | 0.10 | 19.4 | 0 | 100% | -1.91 |
| MESSY | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 42.0 | 0 | 100% | 10.20 |
| MESSY | Masked random | 0/10 (0–27.8%) | 0.50 / 0.12 / 0.18 | 0.23 | 0.30 | 21.3 | 0 | 100% | -1.74 |

## Reproduce

```bash
python environments/enterprise/examples/tpa_benchmark.py \
  --freeze-from environments/enterprise/results/tpa-protocol-v1-freeze.json \
  --output /tmp/tpa-benchmark-v1.json

sable-tpa run --suite processing_integrity --variant MESSY --seed 5000 --periods 3 --output /tmp/pi.json
sable-tpa replay /tmp/pi.json
sable-tpa report /tmp/pi.json
```

Small public synthetic population. Not a real-world SOC 1/SOC 2 attestation or transfer claim.
