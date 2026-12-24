"""Unit tests for CLEAN/MESSY defect injection, named procedures, and workpaper hash chain."""

from __future__ import annotations

import pytest

from sable_harbor_env.tpa.injection import DefectInjector, InjectionConfig, Severity
from sable_harbor_env.tpa.procedures import (
    PROCEDURES,
    DeficiencyEvaluation,
    ProcedureOutcome,
    WorkpaperBook,
    classify_severity_from_exceptions,
    run_procedure,
)
from sable_harbor_env.tpa.scenarios import SUITES, TPAScenarioConfig, generate_tpa_scenario


@pytest.mark.parametrize("suite_name", sorted(SUITES))
def test_clean_scenarios_have_zero_deficiencies_and_pass_all_procedures(suite_name):
    bundle = generate_tpa_scenario(
        TPAScenarioConfig(suite_name=suite_name, variant="CLEAN", seed=17, periods=2)
    )
    assert bundle.ground_truth == []
    for art in bundle.artifacts:
        assert art.verify_hash()
        res = run_procedure(art.control_id, art)
        assert res.outcome == ProcedureOutcome.PASS, (art.control_id, res.summary)
        assert res.exceptions == ()


@pytest.mark.parametrize("suite_name", sorted(SUITES))
def test_messy_scenarios_inject_detectable_defects_with_valid_hashes(suite_name):
    bundle = generate_tpa_scenario(
        TPAScenarioConfig(suite_name=suite_name, variant="MESSY", seed=17, periods=2)
    )
    assert len(bundle.ground_truth) > 0
    gt_cells = {(gt.control_id, gt.period_index): gt for gt in bundle.ground_truth}

    for art in bundle.artifacts:
        assert art.verify_hash()
        res = run_procedure(art.control_id, art)
        key = (art.control_id, art.period_index)
        if key in gt_cells:
            assert res.outcome == ProcedureOutcome.EXCEPTION, (key, res.summary)
            assert art.content_hash in gt_cells[key].supporting_evidence_hashes
            inferred = classify_severity_from_exceptions(
                art.control_id,
                len(res.exceptions),
                art.population_definition["size"],
            )
            assert inferred == gt_cells[key].severity
        else:
            assert res.outcome == ProcedureOutcome.PASS


def test_bcm_restore_flags_byte_equal_but_app_unusable_restore():
    """Enforces November demo principle: byte equality alone does not prove app usability."""
    bundle = generate_tpa_scenario(
        TPAScenarioConfig(
            suite_name="config_and_restore",
            variant="MESSY",
            seed=5,
            periods=1,
            controls=("SH-BCM-003",),
            injection_params={
                "SH-BCM-003": {"unrestorable_backups": 0, "app_usability_failures": 1}
            },
        )
    )
    assert len(bundle.ground_truth) == 1
    assert bundle.ground_truth[0].defect_type == "app_usability_failure"
    art = bundle.artifacts[0]
    res = run_procedure("SH-BCM-003", art)
    assert res.outcome == ProcedureOutcome.EXCEPTION
    assert any("consuming_app_unusable" in e.description for e in res.exceptions)


def test_all_registered_procedures_and_workpaper_hash_chain():
    bundle = generate_tpa_scenario(
        TPAScenarioConfig(suite_name="multi_criterion", variant="MESSY", seed=9, periods=1)
    )
    book = WorkpaperBook()
    heads = [book.head]
    for art in bundle.artifacts:
        assert art.control_id in PROCEDURES
        res = run_procedure(art.control_id, art)
        entry = book.add_entry(
            control_id=art.control_id,
            period_index=art.period_index,
            result=res,
            population_id=art.population_definition["population_id"],
            sample_id=None,
            parameters={"mode": "full"},
            tick=1,
        )
        assert entry.evidence_hashes == (art.content_hash,)
        heads.append(book.head)
        if res.exceptions:
            book.record_exceptions(res.exceptions)
            book.evaluate_deficiency(
                DeficiencyEvaluation(
                    control_id=art.control_id,
                    period_index=art.period_index,
                    kind=bundle.ground_truth[0].kind,
                    severity=Severity.SIGNIFICANT_DEFICIENCY,
                    supporting_workpaper_ids=(entry.workpaper_id,),
                    rationale="Test evaluation",
                    recorded_at_tick=2,
                )
            )
    assert len(set(heads)) == len(heads)
    assert len(book.entries) == len(bundle.artifacts)
    assert DefectInjector().inject(bundle.artifacts, InjectionConfig(variant="CLEAN"))[1] == []
