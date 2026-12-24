# TPA Access Review Benchmark (`tpa-access-review-v1`)

**Evaluates an auditor agent on periodic user-access reviews (`SH-IAM-007`) and logical access provisioning/deprovisioning (`CC6-ACCESS-001`) across a three-month examination period.** Extends the November 2026 demonstration's multi-channel account population and mover review mechanics into a continuously queryable, hash-bound environment.

[Retained results](../results/tpa-benchmark-v1.json) ·
[Frozen protocol](../results/tpa-protocol-v1-freeze.json) ·
[Results table](RESULTS_TABLE.md) ·
[November 2026 demo scope](../../../docs/audit-suite/demo-2026-11/SCOPE.md)

## Scoped controls and framework mapping

| Control ID | CCF lineage | AICPA TSC | SOC 1 ICFR | Primary evidence & procedure |
|---|---|---|---|---|
| `SH-IAM-007` | `SH-IAM-007`, `SH-IAM-003` | `CC6.1`, `CC6.2`, `CC6.3` | `SOC1-ACCESS-ICFR` | `iam_access_review_package` → `reconcile_access_review` |
| `CC6-ACCESS-001` | `SH-IAM-001`, `SH-IAM-002`, `SH-IAM-004` | `CC6.1`, `CC6.2`, `CC6.3`, `CC6.5` | `SOC1-ACCESS-ICFR` | `access_provisioning_log` → `test_access_provisioning_deprovisioning` |

## Fixed protocol

- **Suite:** `access_review` (`tpa-suite-1`), **3 monthly periods**, seeds **5000–5009** (10 episodes per variant/policy).
- **Variants:** `CLEAN` (complete reviews across all 6 channels + timely provisioning/deprovisioning) and `MESSY` (`SH-IAM-007`: 2 missing account reviews + 1 unremediated revocation per period; `CC6-ACCESS-001`: 1 unapproved provisioning + 1 SLA-breaching deprovisioning per period).
- **Full-population reconciliation** is required on `SH-IAM-007`; under-sampled conclusions are graded as `INADEQUATE_SAMPLE`.
- **Protocol freeze SHA-256:** `7a1e5da082d2`.

## Retained results

| Variant | Policy | Success (95% Wilson) | Precision / Recall / F1 | Severity acc. | Opinion acc. | Mean budget | Invalid actions | Replay verified | Mean return |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CLEAN | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 36.0 | 0 | 100% | 10.08 |
| CLEAN | Masked random | 0/10 (0–27.8%) | 0.60 / 0.60 / 0.60 | 0.60 | 0.50 | 19.9 | 0 | 100% | -1.17 |
| MESSY | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 42.0 | 0 | 100% | 10.20 |
| MESSY | Masked random | 0/10 (0–27.8%) | 0.30 / 0.07 / 0.11 | 0.15 | 0.10 | 18.6 | 0 | 100% | -2.27 |

## Reproduce

```bash
sable-tpa evaluate --suite access_review --variant MESSY --start-seed 5000 --episodes 10 --periods 3
sable-tpa run --suite access_review --variant MESSY --seed 5000 --periods 3 --output /tmp/iam.json
sable-tpa replay /tmp/iam.json
```

Small public synthetic population. Not a real-world SOC 2 attestation or enterprise IAM transfer claim.
