# TPA Configuration, Restore & Change Benchmark (`tpa-config-and-restore-v1`)

**Evaluates an auditor agent on configuration baseline/drift (`SH-CFG-002`), backup restore and consuming-application usability (`SH-BCM-003`), and change management (`CC8-CHANGE-001`) over three monthly periods.** Directly operationalizes the November 2026 demonstration's rule that byte equality alone does not prove consuming-application usability.

[Retained results](../results/tpa-benchmark-v1.json) ·
[Frozen protocol](../results/tpa-protocol-v1-freeze.json) ·
[Results table](RESULTS_TABLE.md)

## Scoped controls and framework mapping

| Control ID | CCF lineage | AICPA TSC | SOC 1 ICFR | Primary evidence & procedure |
|---|---|---|---|---|
| `SH-CFG-002` | `SH-CFG-002` | `CC7.1`, `CC8.1`, `CC6.6` | `SOC1-CHANGE-ICFR` | `config_baseline_export` → `test_config_baseline_drift` |
| `SH-BCM-003` | `SH-BCM-003`, `SH-BCM-002` | `A1.2`, `A1.3`, `CC7.5`, `CC9.1` | — | `backup_restore_manifest` → `test_backup_restore` |
| `CC8-CHANGE-001` | `SH-ENG-002`–`SH-ENG-005` | `CC8.1`, `CC6.8`, `CC3.4` | `SOC1-CHANGE-ICFR` | `change_ticket_population` → `test_change_management` |

## Fixed protocol

- **Suite:** `config_and_restore` (`tpa-suite-1`), **3 monthly periods**, seeds **5000–5009** (10 episodes per variant/policy).
- **Variants:** `CLEAN` (all systems within `CONFIG-CORRECTED` 120ms retry limit, all restores usable, all changes peer-reviewed and tested) and `MESSY` (`SH-CFG-002`: 2 drifted systems; `SH-BCM-003`: 1 unrestorable backup + 1 byte-equal/app-unusable restore; `CC8-CHANGE-001`: 1 self-approved change + 1 failed-test deployment per period).
- **Protocol freeze SHA-256:** `7a1e5da082d2`.

## Retained results

| Variant | Policy | Success (95% Wilson) | Precision / Recall / F1 | Severity acc. | Opinion acc. | Mean budget | Invalid actions | Replay verified | Mean return |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CLEAN | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 51.0 | 0 | 100% | 10.35 |
| CLEAN | Masked random | 0/10 (0–27.8%) | 0.70 / 0.70 / 0.70 | 0.70 | 0.40 | 20.1 | 0 | 100% | -0.94 |
| MESSY | Reference auditor | 10/10 (72.2–100%) | 1.00 / 1.00 / 1.00 | 1.00 | 1.00 | 60.0 | 0 | 100% | 10.53 |
| MESSY | Masked random | 0/10 (0–27.8%) | 0.50 / 0.06 / 0.10 | 0.20 | 0.40 | 22.7 | 0 | 100% | -1.63 |

## Reproduce

```bash
sable-tpa evaluate --suite config_and_restore --variant MESSY --start-seed 5000 --episodes 10 --periods 3
sable-tpa run --suite config_and_restore --variant MESSY --seed 5000 --periods 3 --output /tmp/cfg.json
sable-tpa replay /tmp/cfg.json
```

Small public synthetic population. Not a live infrastructure audit or enterprise recovery certification.
