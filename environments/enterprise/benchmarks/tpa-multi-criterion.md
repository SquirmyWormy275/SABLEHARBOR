# TPA Multi-Criterion Multi-Period Benchmark (`tpa-multi-criterion-v1`)

**Full Type 2 multi-month synthetic examination spanning Security, Availability, Processing Integrity, Confidentiality, and Privacy across nine controls and three monthly periods (27 control-period cells).** Tests end-to-end evidence acquisition under dated availability, sampling, procedure execution, exception recording, deficiency severity classification, TSC mapping, structured SOC report drafting, and opinion formation.

[Retained results](../results/tpa-benchmark-v1.json) ·
[Frozen protocol](../results/tpa-protocol-v1-freeze.json) ·
[Results table](RESULTS_TABLE.md)

## Scoped controls (9 controls × 3 months = 27 cells)

| Category | Controls | Primary TSC / SOC 1 criteria |
|---|---|---|
| Security | `SH-IAM-007`, `CC6-ACCESS-001`, `SH-CFG-002`, `CC8-CHANGE-001` | `CC3.4`, `CC6.1`–`CC6.8`, `CC7.1`, `CC8.1`, `SOC1-ACCESS-ICFR`, `SOC1-CHANGE-ICFR` |
| Availability | `SH-BCM-003` | `A1.2`, `A1.3`, `CC7.5`, `CC9.1` |
| Processing Integrity | `PI-RECON-001`, `PI-REVENUE-001` | `PI1.1`–`PI1.5`, `SOC1-FIN-COMPLETENESS`, `SOC1-FIN-CUTOFF`, `SOC1-REV-RECOGNITION` |
| Confidentiality | `SH-DAT-001` | `C1.1`, `C1.2` |
| Privacy | `SH-DAT-002` | `P1.1`–`P8.1` |

## Fixed protocol

- **Suite:** `multi_criterion` (`tpa-suite-1`), **3 monthly periods** (`2027-01-01` to `2027-03-28`), seeds **5000–5009** (10 episodes per variant/policy).
- **Variants:** `CLEAN` (`UNQUALIFIED` opinion, 0 deficiencies) and `MESSY` (multi-category injected deficiencies across `SH-IAM-007`, `SH-CFG-002`, `SH-BCM-003`, `PI-RECON-001`, `PI-REVENUE-001`, `CC8-CHANGE-001`, producing pervasive cross-category findings and an `ADVERSE` opinion).
- **Action budget:** 300 steps per episode.
- **Protocol freeze SHA-256:** `7a1e5da082d2`.

## Retained results

| Variant | Policy | Success (95% Wilson) | Precision / Recall / F1 | Severity acc. | Opinion acc. | Mean budget | Invalid actions | Replay verified | Mean return |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CLEAN | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 141.0 | 0 | 100% | 11.97 |
| CLEAN | Masked random | 0/10 (0–27.8%) | 0.30 / 0.30 / 0.30 | 0.30 | 0.30 | 38.2 | 0 | 100% | -1.76 |
| MESSY | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 159.0 | 0 | 100% | 12.33 |
| MESSY | Masked random | 0/10 (0–27.8%) | 0.17 / 0.03 / 0.05 | 0.08 | 0.20 | 39.8 | 0 | 100% | -2.00 |

## Reproduce

```bash
python environments/enterprise/examples/tpa_benchmark.py \
  --freeze-from environments/enterprise/results/tpa-protocol-v1-freeze.json \
  --output /tmp/tpa-benchmark-v1.json

sable-tpa run --suite multi_criterion --variant MESSY --seed 5000 --periods 3 --output /tmp/mc.json
sable-tpa replay /tmp/mc.json
sable-tpa report /tmp/mc.json --output /tmp/mc-report.json
```

Small public synthetic population. No AICPA attestation, legal opinion, or real-enterprise transfer is claimed.
