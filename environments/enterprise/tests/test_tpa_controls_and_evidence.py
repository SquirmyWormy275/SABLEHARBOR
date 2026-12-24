"""Unit tests for TPA control catalog, TSC coverage, dated evidence, and sampling."""

from __future__ import annotations

import pytest

from sable_harbor_env.company import CompanyEpisode, reference_action
from sable_harbor_env.tpa.controls import (
    CONTROLS,
    PRIORITY_CONTROL_IDS,
    TSC_CRITERIA,
    controls_for_category,
    controls_for_criterion,
    get_control,
    mapping_for_finding,
    tsc_coverage_summary,
)
from sable_harbor_env.tpa.evidence import (
    ContinuousEvidenceEmitter,
    EvidenceRefusalReason,
    EvidenceStore,
    PopulationDeclaration,
    SamplingMethod,
    evaluate_sample_adequacy,
    make_artifact,
    select_sample,
)
from sable_harbor_env.whole_company import WholeCompanyWorld
from sable_harbor_env.whole_company import reference_action as wc_reference


def test_control_catalog_covers_required_tsc_categories_and_priority_controls():
    for cid in PRIORITY_CONTROL_IDS:
        ctrl = get_control(cid)
        assert ctrl.tsc_criteria
        assert ctrl.expected_evidence_types
        assert ctrl.injectable_failure_modes
        assert all(m.non_equivalence_warning for m in ctrl.mappings)

    summary = tsc_coverage_summary()
    for category in (
        "Security",
        "Availability",
        "Processing Integrity",
        "Confidentiality",
        "Privacy",
        "SOC1",
    ):
        assert category in summary
        assert summary[category]["criteria_mapped"] == summary[category]["criteria_total"]
        assert summary[category]["unmapped"] == []

    # Verify all CC1-CC9 groups are represented.
    security_groups = {c.group for c in TSC_CRITERIA.values() if c.category == "Security"}
    assert security_groups == {f"CC{i}" for i in range(1, 10)}
    assert controls_for_criterion("CC6.3")
    assert controls_for_category("Availability")
    assert mapping_for_finding("SH-IAM-007")["non_equivalence_warning"] is True
    assert len(CONTROLS) >= 14


def test_dated_evidence_release_never_exposes_future_artifacts():
    store = EvidenceStore()
    art = make_artifact(
        artifact_id="EV-TEST-P2",
        control_id="SH-IAM-007",
        artifact_type="iam_access_review_package",
        period_index=2,
        period_start="2027-02-01",
        period_end="2027-02-28",
        available_at=5,
        payload={"registered_accounts": [{"account_id": "A-1"}]},
        population_definition={"population_id": "POP-1", "size": 1, "item_ids": ["A-1"]},
    )
    assert art.verify_hash()
    store.add(art)

    # Catalog before release must not leak content hash or population size.
    cat_before = store.catalog_view(current_tick=2)
    assert cat_before[0]["released"] is False
    assert cat_before[0]["content_hash"] is None

    # Requesting before available_at refuses cleanly without releasing artifact.
    got, reason = store.request("EV-TEST-P2", current_tick=2)
    assert got is None and reason == EvidenceRefusalReason.NOT_YET_AVAILABLE
    assert "EV-TEST-P2" not in store.released

    # Unknown artifact returns UNKNOWN_ARTIFACT.
    got_u, reason_u = store.request("EV-DOES-NOT-EXIST", current_tick=10)
    assert got_u is None and reason_u == EvidenceRefusalReason.UNKNOWN_ARTIFACT

    # Once tick >= available_at, pending delivery releases the artifact with exact hash.
    released = store.deliver_pending(current_tick=5)
    assert released == ["EV-TEST-P2"]
    assert art.content_hash in store.released_hashes()


def test_sampling_methods_and_adequacy_grading():
    items = tuple(f"ITEM-{i:03d}" for i in range(1, 21))
    pop = PopulationDeclaration(
        population_id="POP-TEST-1",
        control_id="CC6-ACCESS-001",
        period_index=1,
        declared_size=20,
        source_artifact_id="EV-1",
        source_artifact_hash="a" * 64,
        item_ids=items,
    )
    stat_a = select_sample(pop, method=SamplingMethod.STATISTICAL, seed=42)
    stat_b = select_sample(pop, method=SamplingMethod.STATISTICAL, seed=42)
    assert stat_a == stat_b
    assert len(stat_a.item_ids) >= 10

    hap = select_sample(pop, method=SamplingMethod.HAPHAZARD, size=4, seed=42)
    adeq_bad = evaluate_sample_adequacy(
        actual_population_size=20,
        declaration=pop,
        sample=hap,
        exceptions_found=1,
    )
    assert not adeq_bad["adequate"]
    assert adeq_bad["projected_exceptions"] == pytest.approx(5.0)

    adeq_good = evaluate_sample_adequacy(
        actual_population_size=20,
        declaration=pop,
        sample=stat_a,
        exceptions_found=0,
    )
    assert adeq_good["adequate"]

    # Full-population control rejects partial sample.
    full_check = evaluate_sample_adequacy(
        actual_population_size=20,
        declaration=pop,
        sample=stat_a,
        exceptions_found=0,
        full_population_required=True,
    )
    assert not full_check["adequate"]


def test_continuous_evidence_emitter_from_operational_worlds():
    cw = CompanyEpisode(seed=11, split="test", task="company_close")
    while not cw.terminated:
        cw.step(reference_action(cw.observation()))
    cw_arts = ContinuousEvidenceEmitter.from_company_episode(cw, period_index=1)
    assert {a.control_id for a in cw_arts} == {"PI-RECON-001", "PI-REVENUE-001"}
    assert all(a.verify_hash() for a in cw_arts)

    wc = WholeCompanyWorld(seed=11, split="test", periods=1)
    while not wc.terminated:
        wc.step(wc_reference(wc.observation()))
    wc_arts = ContinuousEvidenceEmitter.from_whole_company(wc, period_index=1)
    assert {a.control_id for a in wc_arts} == {"PI-RECON-001", "SH-IAM-007"}
    assert all(a.verify_hash() for a in wc_arts)
