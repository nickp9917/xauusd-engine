"""
Tests for the validation framework itself.
Uses placeholder fixtures TC_BASIC_001 and TC_MACRO_002.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

EXPECTED_001 = Path("validation/expected_outputs/TC_BASIC_001.expected.json")
EXPECTED_002 = Path("validation/expected_outputs/TC_MACRO_002.expected.json")


def load_expected(path: Path):
    from validation.schemas import TestCaseExpected
    with open(path) as f:
        return TestCaseExpected.model_validate(json.load(f))


def load_as_actual(path: Path):
    from validation.schemas import TestCaseActual
    with open(path) as f:
        return TestCaseActual.model_validate(json.load(f))


def load_raw(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 1. Schema loading — TC_BASIC_001
# ---------------------------------------------------------------------------

def test_load_expected_basic_001():
    """TestCaseExpected.model_validate successfully loads TC_BASIC_001.expected.json."""
    tc = load_expected(EXPECTED_001)
    assert tc.test_case_id == "TC_BASIC_001"
    assert tc.bar_count == 2
    assert len(tc.bars) == 2


# ---------------------------------------------------------------------------
# 2. Schema loading — TC_MACRO_002
# ---------------------------------------------------------------------------

def test_load_expected_macro_002():
    """TestCaseExpected.model_validate successfully loads TC_MACRO_002.expected.json."""
    tc = load_expected(EXPECTED_002)
    assert tc.test_case_id == "TC_MACRO_002"
    assert tc.bar_count == 1
    assert len(tc.bars) == 1


# ---------------------------------------------------------------------------
# 3. Self-comparison → PASS
# ---------------------------------------------------------------------------

def test_self_comparison_passes():
    """Comparing expected against itself (as both expected and actual) → PASS, bars_failed=0."""
    from validation.runner import _compare_case
    from validation.schemas import CertificationStatus

    expected = load_expected(EXPECTED_001)
    actual = load_as_actual(EXPECTED_001)

    result = _compare_case(expected, actual)
    assert result.result == CertificationStatus.PASS
    assert result.bars_failed == 0
    assert result.bars_passed == 2


# ---------------------------------------------------------------------------
# 4. Authorization mismatch → FAIL
# ---------------------------------------------------------------------------

def test_authorization_state_mismatch_fails():
    """Field mismatch in authorization_state → certification FAIL, bar failed."""
    from validation.runner import _compare_case
    from validation.schemas import CertificationStatus, TestCaseActual

    expected = load_expected(EXPECTED_001)

    raw = load_raw(EXPECTED_001)
    # Mutate bar 0 authorization_state
    raw["bars"][0]["authorization"]["authorization_state"] = "Not-Authorized"
    actual = TestCaseActual.model_validate(raw)

    result = _compare_case(expected, actual)
    assert result.result == CertificationStatus.FAIL
    assert result.bars_failed >= 1

    # Find the failed bar
    failed_bars = [b for b in result.bars if b.result == CertificationStatus.FAIL]
    assert len(failed_bars) >= 1
    failed_fields = {fr.field for b in failed_bars for fr in b.field_results if fr.status.value == "FAIL"}
    assert "authorization_state" in failed_fields


# ---------------------------------------------------------------------------
# 5. Audit-only mismatch → PASS with warning
# ---------------------------------------------------------------------------

def test_audit_only_mismatch_passes_with_warning():
    """Audit-only mismatch (technical_authorization_state) → PASS, bar passed, warning emitted."""
    from validation.runner import _compare_case
    from validation.schemas import CertificationStatus, FieldStatus, TestCaseActual

    expected = load_expected(EXPECTED_001)

    raw = load_raw(EXPECTED_001)
    # Mutate audit-only field in bar 0
    raw["bars"][0]["authorization"]["technical_authorization_state"] = "Not-Authorized"
    actual = TestCaseActual.model_validate(raw)

    result = _compare_case(expected, actual)
    assert result.result == CertificationStatus.PASS
    assert result.bars_failed == 0

    # Warning should be present on bar 0
    bar0 = result.bars[0]
    assert bar0.result == CertificationStatus.PASS
    warn_fields = {w.field for w in bar0.warnings if w.status == FieldStatus.WARN}
    assert "technical_authorization_state" in warn_fields


# ---------------------------------------------------------------------------
# 6. Metric reconstruction: candidate_count_total >= 1
# ---------------------------------------------------------------------------

def test_metric_candidate_count_total():
    """TC_BASIC_001 has candidate_count_total >= 1."""
    from validation.metrics import compute_metrics

    tc = load_expected(EXPECTED_001)
    metrics = compute_metrics([tc])
    assert metrics.candidate_count_total >= 1


# ---------------------------------------------------------------------------
# 7. density_efficiency_ratio > 0 when candidate present on all bars
# ---------------------------------------------------------------------------

def test_density_efficiency_ratio_positive():
    """density_efficiency_ratio > 0 when candidate is present on all bars."""
    from validation.metrics import compute_metrics

    tc = load_expected(EXPECTED_001)
    # Both bars have candidate_present = True
    assert all(b.candidate_lifecycle.candidate_present for b in tc.bars)
    metrics = compute_metrics([tc])
    assert metrics.density_efficiency_ratio > 0.0


# ---------------------------------------------------------------------------
# 8. trigger_efficiency_ratio > 0 when trigger confirmed and authorized on all bars
# ---------------------------------------------------------------------------

def test_trigger_efficiency_ratio_positive():
    """trigger_efficiency_ratio > 0 when trigger is confirmed and authorized on all bars."""
    from validation.metrics import compute_metrics

    tc = load_expected(EXPECTED_001)
    # All bars have trigger_state_raw = "Confirmed" and authorization_state = "Authorized"
    assert all(b.trigger_state.trigger_state_raw == "Confirmed" for b in tc.bars)
    assert all(
        b.authorization.authorization_state in ("Authorized", "Authorized-With-Restriction")
        for b in tc.bars
    )
    metrics = compute_metrics([tc])
    assert metrics.trigger_efficiency_ratio > 0.0


# ---------------------------------------------------------------------------
# 9. Zero-safe: candidate_count_total=0 → density_efficiency_ratio=0.0
# ---------------------------------------------------------------------------

def test_zero_safe_density_when_no_candidates():
    """candidate_count_total=0 → density_efficiency_ratio=0.0."""
    from validation.schemas import (
        TestCaseExpected, CandidateLifecycleRecord, TriggerStateRecord,
        ReadinessRecord, AuthorizationRecord, BarRecord,
    )
    from validation.metrics import compute_metrics
    from src.common.enums import BehavioralControlMode

    bar = BarRecord(
        bar_index=1,
        bar_timestamp="2024-01-01T00:00:00+00:00",
        candidate_lifecycle=CandidateLifecycleRecord(
            candidate_present=False,
            candidate_class=None,
            candidate_invalidation_boundary=None,
            recovery_reference_level=None,
            candidate_lifecycle_events=[],
        ),
        trigger_state=TriggerStateRecord(
            trigger_state_raw="No Trigger",
            trigger_age=None,
            degradation_class=None,
            diagnostic_reason=None,
            structural_diagnostic_reason=None,
            execution_diagnostic_reason=None,
            execution_consumed_trigger_rejected=False,
            execution_consumed_trigger_late=False,
        ),
        readiness=ReadinessRecord(
            readiness_state="No Setup",
            readiness_cause="RDY_NO_CANDIDATE",
        ),
        authorization=AuthorizationRecord(
            authorization_state="Not-Authorized",
        ),
    )

    tc = TestCaseExpected(
        test_case_id="TC_ZERO",
        title="Zero candidate test",
        scope="test",
        behavioral_control_mode=BehavioralControlMode.DISABLED,
        price_precision=2,
        timezone="UTC",
        bar_count=1,
        bars=[bar],
    )

    metrics = compute_metrics([tc])
    assert metrics.candidate_count_total == 0
    assert metrics.density_efficiency_ratio == 0.0


# ---------------------------------------------------------------------------
# 10. Zero-safe: no confirmed triggers → trigger_efficiency_ratio=0.0
# ---------------------------------------------------------------------------

def test_zero_safe_trigger_efficiency_when_no_confirmed_triggers():
    """No confirmed triggers → trigger_efficiency_ratio=0.0."""
    from validation.schemas import (
        TestCaseExpected, CandidateLifecycleRecord, TriggerStateRecord,
        ReadinessRecord, AuthorizationRecord, BarRecord,
    )
    from validation.metrics import compute_metrics
    from src.common.enums import BehavioralControlMode

    bar = BarRecord(
        bar_index=1,
        bar_timestamp="2024-01-01T00:00:00+00:00",
        candidate_lifecycle=CandidateLifecycleRecord(
            candidate_present=False,
            candidate_class=None,
            candidate_invalidation_boundary=None,
            recovery_reference_level=None,
            candidate_lifecycle_events=[],
        ),
        trigger_state=TriggerStateRecord(
            trigger_state_raw="No Trigger",
            trigger_age=None,
            degradation_class=None,
            diagnostic_reason=None,
            structural_diagnostic_reason=None,
            execution_diagnostic_reason=None,
            execution_consumed_trigger_rejected=False,
            execution_consumed_trigger_late=False,
        ),
        readiness=ReadinessRecord(
            readiness_state="No Setup",
            readiness_cause="RDY_NO_CANDIDATE",
        ),
        authorization=AuthorizationRecord(
            authorization_state="Not-Authorized",
        ),
    )

    tc = TestCaseExpected(
        test_case_id="TC_NOTRIG",
        title="No trigger test",
        scope="test",
        behavioral_control_mode=BehavioralControlMode.DISABLED,
        price_precision=2,
        timezone="UTC",
        bar_count=1,
        bars=[bar],
    )

    metrics = compute_metrics([tc])
    assert metrics.trigger_efficiency_ratio == 0.0


# ---------------------------------------------------------------------------
# 11. Bar identity mismatch → FAIL with bar_identity field
# ---------------------------------------------------------------------------

def test_bar_identity_mismatch_fails():
    """Bar identity mismatch (bar_index wrong) → bar fails with bar_identity field."""
    from validation.runner import _compare_bar
    from validation.schemas import CertificationStatus, FieldStatus, TestCaseActual

    expected = load_expected(EXPECTED_001)
    exp_bar = expected.bars[0]

    raw = load_raw(EXPECTED_001)
    # Change bar_index of bar 0 in actual to a wrong value
    raw["bars"][0]["bar_index"] = 99
    actual = TestCaseActual.model_validate(raw)
    act_bar = actual.bars[0]

    bar_result = _compare_bar(exp_bar, act_bar)
    assert bar_result.result == CertificationStatus.FAIL
    identity_fails = [fr for fr in bar_result.field_results if fr.field == "bar_identity"]
    assert len(identity_fails) == 1
    assert identity_fails[0].status == FieldStatus.FAIL


# ---------------------------------------------------------------------------
# 12. CandidateChurnEventType enum values
# ---------------------------------------------------------------------------

def test_candidate_churn_event_type_all_values():
    """All CandidateChurnEventType members are valid."""
    from src.common.enums import CandidateChurnEventType

    assert CandidateChurnEventType.CND_CREATE == "CND_CREATE"
    assert CandidateChurnEventType.CND_UPGRADE == "CND_UPGRADE"
    assert CandidateChurnEventType.CND_DORMANCY_SHIFT == "CND_DORMANCY_SHIFT"
    assert CandidateChurnEventType.CND_SUPERSESSION == "CND_SUPERSESSION"
    assert CandidateChurnEventType.CND_EXPIRY == "CND_EXPIRY"
    assert CandidateChurnEventType.CND_TERMINALIZATION == "CND_TERMINALIZATION"


# ---------------------------------------------------------------------------
# 13. BehavioralControlMode values
# ---------------------------------------------------------------------------

def test_behavioral_control_mode_values():
    """BehavioralControlMode.DISABLED and ENABLED both valid."""
    from src.common.enums import BehavioralControlMode

    assert BehavioralControlMode.DISABLED == "DISABLED"
    assert BehavioralControlMode.ENABLED == "ENABLED"


# ---------------------------------------------------------------------------
# 14. BehaviorClassification all three values
# ---------------------------------------------------------------------------

def test_behavior_classification_all_values():
    """BehaviorClassification has all three expected values."""
    from src.common.enums import BehaviorClassification

    assert BehaviorClassification.BEHAVIOR_ACCEPTABLE == "BEHAVIOR_ACCEPTABLE"
    assert BehaviorClassification.BEHAVIOR_DEGRADED == "BEHAVIOR_DEGRADED"
    assert BehaviorClassification.BEHAVIOR_UNSTABLE == "BEHAVIOR_UNSTABLE"


# ---------------------------------------------------------------------------
# 15. Missing bar in actual → bar FAIL
# ---------------------------------------------------------------------------

def test_missing_bar_in_actual_fails():
    """Missing bar in actual → bar FAIL."""
    from validation.runner import _compare_case
    from validation.schemas import CertificationStatus, TestCaseActual

    expected = load_expected(EXPECTED_001)

    raw = load_raw(EXPECTED_001)
    # Remove bar 0 from actual
    raw["bars"] = [raw["bars"][1]]
    actual = TestCaseActual.model_validate(raw)

    result = _compare_case(expected, actual)
    assert result.result == CertificationStatus.FAIL

    # The missing bar (bar_index=1) should be in failed bars
    failed_bars = [b for b in result.bars if b.result == CertificationStatus.FAIL]
    missing_bar_indices = {b.bar_index for b in failed_bars}
    assert 1 in missing_bar_indices


# ---------------------------------------------------------------------------
# 16. Audit-only mismatches never fail certification (regardless of quantity)
# ---------------------------------------------------------------------------

def test_many_audit_only_mismatches_never_fail_certification():
    """audit-only mismatches never fail certification regardless of how many there are."""
    from validation.runner import _compare_case
    from validation.schemas import CertificationStatus, TestCaseActual

    expected = load_expected(EXPECTED_001)

    raw = load_raw(EXPECTED_001)
    # Mutate all audit-only fields in all bars
    for bar in raw["bars"]:
        bar["readiness"]["pre_overlay_readiness_state"] = "Context Blocked"
        bar["readiness"]["pre_overlay_readiness_cause"] = "RDY_DP_BLOCKED"
        bar["readiness"]["overlay_applied"] = True
        bar["readiness"]["recovery_exception_applied"] = True
        bar["readiness"]["overlay_reason"] = "RDY_ZONE_INVALID"
        bar["authorization"]["technical_authorization_state"] = "Not-Authorized"
        bar["authorization"]["macro_regime_applied"] = "MACRO_BLOCKED"
        bar["authorization"]["macro_reducer_fired"] = True
        bar["authorization"]["sanity_failure"] = True
        bar["authorization"]["sanity_cause"] = "SANITY_SCHEMA_VIOLATION"

    actual = TestCaseActual.model_validate(raw)

    result = _compare_case(expected, actual)
    # Must still PASS despite all audit-only mismatches
    assert result.result == CertificationStatus.PASS
    assert result.bars_failed == 0
