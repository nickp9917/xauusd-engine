"""
Validation runner.

Comparison mode:
    compare(expected_path, actual_path) -> CertificationReport

The runner:
1. Loads expected and actual JSON files.
2. Validates metadata consistency.
3. Compares bar records field-by-field using the authoritative/audit-only split.
4. Aggregates: field → bar → case → certification.
5. Reconstructs metrics from expected data (validator-authoritative).
6. Writes report to validation/reports/.

Authoritative fields (mismatch = FAIL):
    candidate_lifecycle: candidate_present, candidate_class,
                         candidate_invalidation_boundary, recovery_reference_level,
                         candidate_lifecycle_events
    trigger_state: all 7 fields
    readiness: readiness_state, readiness_cause
    authorization: authorization_state

Audit-only fields (mismatch = WARN, never fails bar/case/certification):
    readiness: pre_overlay_readiness_state, pre_overlay_readiness_cause,
               overlay_applied, recovery_exception_applied, overlay_reason
    authorization: technical_authorization_state, macro_regime_applied,
                   macro_reducer_fired, sanity_failure, sanity_cause

Bar identity requires exact match of both bar_index and bar_timestamp.
Mismatch in either fails bar identity (bar result = FAIL immediately).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from validation.schemas import (
    BarRecord, BarResult, CaseResult, CertificationReport, CertificationStatus,
    FieldResult, FieldStatus, MetricResult, TestCaseActual, TestCaseExpected,
)
from validation.metrics import compute_metrics
from src.common.enums import BehaviorClassification


# ---------------------------------------------------------------------------
# Authoritative and audit-only field registries
# ---------------------------------------------------------------------------

_AUTHORITATIVE_CANDIDATE = {
    "candidate_present",
    "candidate_class",
    "candidate_invalidation_boundary",
    "recovery_reference_level",
    "candidate_lifecycle_events",
}

_AUTHORITATIVE_TRIGGER = {
    "trigger_state_raw",
    "trigger_age",
    "degradation_class",
    "diagnostic_reason",
    "structural_diagnostic_reason",
    "execution_diagnostic_reason",
    "execution_consumed_trigger_rejected",
    "execution_consumed_trigger_late",
}

_AUTHORITATIVE_READINESS = {"readiness_state", "readiness_cause"}

_AUDIT_READINESS = {
    "pre_overlay_readiness_state",
    "pre_overlay_readiness_cause",
    "overlay_applied",
    "recovery_exception_applied",
    "overlay_reason",
}

_AUTHORITATIVE_AUTHORIZATION = {"authorization_state"}

_AUDIT_AUTHORIZATION = {
    "technical_authorization_state",
    "macro_regime_applied",
    "macro_reducer_fired",
    "sanity_failure",
    "sanity_cause",
}


# ---------------------------------------------------------------------------
# Field comparison helpers
# ---------------------------------------------------------------------------

def _compare_field(
    field: str,
    expected: Any,
    actual: Any,
    is_authoritative: bool,
) -> FieldResult:
    match = expected == actual
    if match:
        status = FieldStatus.PASS
    elif is_authoritative:
        status = FieldStatus.FAIL
    else:
        status = FieldStatus.WARN
    return FieldResult(field=field, status=status, expected=expected, actual=actual)


def _section_fields(
    expected_section: dict,
    actual_section: dict,
    authoritative_keys: set[str],
    audit_keys: set[str],
) -> tuple[list[FieldResult], list[FieldResult]]:
    """Returns (authoritative_results, audit_results)."""
    auth_results: list[FieldResult] = []
    audit_results: list[FieldResult] = []

    for key in authoritative_keys:
        exp_val = expected_section.get(key)
        act_val = actual_section.get(key)
        auth_results.append(_compare_field(key, exp_val, act_val, is_authoritative=True))

    for key in audit_keys:
        exp_val = expected_section.get(key)
        act_val = actual_section.get(key)
        if exp_val is not None or act_val is not None:
            audit_results.append(_compare_field(key, exp_val, act_val, is_authoritative=False))

    return auth_results, audit_results


# ---------------------------------------------------------------------------
# Bar comparison
# ---------------------------------------------------------------------------

def _compare_bar(expected_bar: BarRecord, actual_bar: BarRecord) -> BarResult:
    all_auth: list[FieldResult] = []
    all_audit: list[FieldResult] = []

    # Bar identity check
    identity_ok = (
        expected_bar.bar_index == actual_bar.bar_index
        and expected_bar.bar_timestamp == actual_bar.bar_timestamp
    )
    if not identity_ok:
        return BarResult(
            bar_index=expected_bar.bar_index,
            bar_timestamp=expected_bar.bar_timestamp,
            result=CertificationStatus.FAIL,
            field_results=[
                FieldResult(
                    field="bar_identity",
                    status=FieldStatus.FAIL,
                    expected=f"{expected_bar.bar_index}@{expected_bar.bar_timestamp}",
                    actual=f"{actual_bar.bar_index}@{actual_bar.bar_timestamp}",
                )
            ],
            warnings=[],
        )

    # Candidate lifecycle
    exp_cl = expected_bar.candidate_lifecycle.model_dump()
    act_cl = actual_bar.candidate_lifecycle.model_dump()
    a, w = _section_fields(exp_cl, act_cl, _AUTHORITATIVE_CANDIDATE, set())
    all_auth.extend(a)
    all_audit.extend(w)

    # Trigger state
    exp_tr = expected_bar.trigger_state.model_dump()
    act_tr = actual_bar.trigger_state.model_dump()
    a, w = _section_fields(exp_tr, act_tr, _AUTHORITATIVE_TRIGGER, set())
    all_auth.extend(a)
    all_audit.extend(w)

    # Readiness
    exp_rd = expected_bar.readiness.model_dump()
    act_rd = actual_bar.readiness.model_dump()
    a, w = _section_fields(exp_rd, act_rd, _AUTHORITATIVE_READINESS, _AUDIT_READINESS)
    all_auth.extend(a)
    all_audit.extend(w)

    # Authorization
    exp_az = expected_bar.authorization.model_dump()
    act_az = actual_bar.authorization.model_dump()
    a, w = _section_fields(exp_az, act_az, _AUTHORITATIVE_AUTHORIZATION, _AUDIT_AUTHORIZATION)
    all_auth.extend(a)
    all_audit.extend(w)

    # Bar result: FAIL if any authoritative field failed
    bar_pass = all(r.status == FieldStatus.PASS for r in all_auth)
    return BarResult(
        bar_index=expected_bar.bar_index,
        bar_timestamp=expected_bar.bar_timestamp,
        result=CertificationStatus.PASS if bar_pass else CertificationStatus.FAIL,
        field_results=all_auth,
        warnings=all_audit,
    )


# ---------------------------------------------------------------------------
# Case comparison
# ---------------------------------------------------------------------------

def _compare_case(expected: TestCaseExpected, actual: TestCaseActual) -> CaseResult:
    bar_results: list[BarResult] = []

    # Index actual bars by bar_index for lookup
    actual_by_index: dict[int, BarRecord] = {b.bar_index: b for b in actual.bars}

    for exp_bar in expected.bars:
        act_bar = actual_by_index.get(exp_bar.bar_index)
        if act_bar is None:
            # Missing bar in actual → FAIL
            bar_results.append(BarResult(
                bar_index=exp_bar.bar_index,
                bar_timestamp=exp_bar.bar_timestamp,
                result=CertificationStatus.FAIL,
                field_results=[FieldResult(
                    field="bar_present",
                    status=FieldStatus.FAIL,
                    expected=exp_bar.bar_index,
                    actual=None,
                )],
                warnings=[],
            ))
        else:
            bar_results.append(_compare_bar(exp_bar, act_bar))

    passed = [b for b in bar_results if b.result == CertificationStatus.PASS]
    failed = [b for b in bar_results if b.result == CertificationStatus.FAIL]

    return CaseResult(
        test_case_id=expected.test_case_id,
        result=CertificationStatus.PASS if not failed else CertificationStatus.FAIL,
        bars_passed=len(passed),
        bars_failed=len(failed),
        bars=bar_results,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compare(
    expected_path: str | Path,
    actual_path: str | Path,
    report_dir: str | Path = "validation/reports",
    behavior_classification: BehaviorClassification = BehaviorClassification.BEHAVIOR_ACCEPTABLE,
) -> CertificationReport:
    """
    Load expected and actual JSON files, compare, produce and save report.
    Returns the CertificationReport.
    """
    with open(expected_path) as f:
        expected = TestCaseExpected.model_validate(json.load(f))
    with open(actual_path) as f:
        actual = TestCaseActual.model_validate(json.load(f))

    case_result = _compare_case(expected, actual)
    metrics = compute_metrics([expected])

    cert = CertificationStatus.PASS if case_result.result == CertificationStatus.PASS else CertificationStatus.FAIL

    report = CertificationReport(
        certification_result=cert,
        behavior_classification=behavior_classification,
        test_cases=[case_result],
        metrics=metrics,
    )

    # Write report
    Path(report_dir).mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = Path(report_dir) / f"{expected.test_case_id}_{ts}.report.json"
    with open(report_path, "w") as f:
        f.write(report.model_dump_json(indent=2))

    return report


def compare_all(
    expected_dir: str | Path = "validation/expected_outputs",
    actual_dir: str | Path = "validation/test_cases",
    report_dir: str | Path = "validation/reports",
    behavior_classification: BehaviorClassification = BehaviorClassification.BEHAVIOR_ACCEPTABLE,
) -> CertificationReport:
    """
    Compare all test cases found in expected_dir that have a matching actual file.
    Actual files are looked up as TC_<id>.actual.json in actual_dir.
    """
    expected_dir = Path(expected_dir)
    actual_dir = Path(actual_dir)
    Path(report_dir).mkdir(parents=True, exist_ok=True)

    case_results: list[CaseResult] = []
    all_expected: list[TestCaseExpected] = []

    for expected_file in sorted(expected_dir.glob("*.expected.json")):
        case_id = expected_file.name.replace(".expected.json", "")
        actual_file = actual_dir / f"{case_id}.actual.json"
        if not actual_file.exists():
            continue

        with open(expected_file) as f:
            expected = TestCaseExpected.model_validate(json.load(f))
        with open(actual_file) as f:
            actual = TestCaseActual.model_validate(json.load(f))

        all_expected.append(expected)
        case_results.append(_compare_case(expected, actual))

    if not case_results:
        # No comparable cases found
        metrics = MetricResult(
            candidate_count_total=0,
            density_efficiency_ratio=0.0,
            trigger_efficiency_ratio=0.0,
        )
        report = CertificationReport(
            certification_result=CertificationStatus.PASS,
            behavior_classification=behavior_classification,
            test_cases=[],
            metrics=metrics,
        )
    else:
        metrics = compute_metrics(all_expected)
        any_failed = any(c.result == CertificationStatus.FAIL for c in case_results)
        report = CertificationReport(
            certification_result=CertificationStatus.FAIL if any_failed else CertificationStatus.PASS,
            behavior_classification=behavior_classification,
            test_cases=case_results,
            metrics=metrics,
        )

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = Path(report_dir) / f"certification_{ts}.report.json"
    with open(report_path, "w") as f:
        f.write(report.model_dump_json(indent=2))

    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validation runner")
    parser.add_argument("--expected", required=True, help="Path to expected JSON")
    parser.add_argument("--actual", required=True, help="Path to actual JSON")
    parser.add_argument("--report-dir", default="validation/reports")
    args = parser.parse_args()

    report = compare(args.expected, args.actual, args.report_dir)
    print(f"Certification: {report.certification_result.value}")
    print(f"Behavior: {report.behavior_classification.value}")
    for tc in report.test_cases:
        print(f"  {tc.test_case_id}: {tc.result.value} ({tc.bars_passed} passed, {tc.bars_failed} failed)")
