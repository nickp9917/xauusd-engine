"""
Validation framework schemas.
All expected and actual bar records use the same structure.
Authoritative vs audit-only field classification is enforced by the runner, not by schema separation.
"""
from __future__ import annotations
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel

from src.common.enums import BehavioralControlMode, BehaviorClassification


class FieldStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"  # audit-only mismatch


class CertificationStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"


# ---------------------------------------------------------------------------
# Expected / Actual bar record sections
# ---------------------------------------------------------------------------

class CandidateLifecycleRecord(BaseModel):
    """Authoritative fields: all five."""
    candidate_present: bool
    candidate_class: Optional[str]  # CandidateClass enum value string or null
    candidate_invalidation_boundary: Optional[float]
    recovery_reference_level: Optional[float]
    candidate_lifecycle_events: list[dict]  # list of CandidateChurnEvent-shaped dicts

class TriggerStateRecord(BaseModel):
    """All seven fields are authoritative."""
    trigger_state_raw: str
    trigger_age: Optional[int]
    degradation_class: Optional[str]
    diagnostic_reason: Optional[str]
    structural_diagnostic_reason: Optional[str]
    execution_diagnostic_reason: Optional[str]
    execution_consumed_trigger_rejected: bool
    execution_consumed_trigger_late: bool

class ReadinessRecord(BaseModel):
    """Authoritative: readiness_state, readiness_cause. All others: audit-only."""
    readiness_state: str
    readiness_cause: str
    # Audit-only
    pre_overlay_readiness_state: Optional[str] = None
    pre_overlay_readiness_cause: Optional[str] = None
    overlay_applied: Optional[bool] = None
    recovery_exception_applied: Optional[bool] = None
    overlay_reason: Optional[str] = None

class AuthorizationRecord(BaseModel):
    """Authoritative: authorization_state only. All others: audit-only."""
    authorization_state: str
    # Audit-only
    technical_authorization_state: Optional[str] = None
    macro_regime_applied: Optional[str] = None
    macro_reducer_fired: Optional[bool] = None
    sanity_failure: Optional[bool] = None
    sanity_cause: Optional[str] = None

class BarRecord(BaseModel):
    bar_index: int
    bar_timestamp: str  # exact ISO-8601 UTC string
    candidate_lifecycle: CandidateLifecycleRecord
    trigger_state: TriggerStateRecord
    readiness: ReadinessRecord
    authorization: AuthorizationRecord


# ---------------------------------------------------------------------------
# Test case file schemas
# ---------------------------------------------------------------------------

class TestCaseMetadata(BaseModel):
    test_case_id: str
    title: str
    scope: str
    behavioral_control_mode: BehavioralControlMode
    price_precision: int
    timezone: str
    bar_count: int

class TestCaseExpected(TestCaseMetadata):
    bars: list[BarRecord]

class TestCaseActual(TestCaseMetadata):
    bars: list[BarRecord]


# ---------------------------------------------------------------------------
# Validation result schemas
# ---------------------------------------------------------------------------

class FieldResult(BaseModel):
    field: str
    status: FieldStatus
    expected: Any
    actual: Any

class BarResult(BaseModel):
    bar_index: int
    bar_timestamp: str
    result: CertificationStatus
    field_results: list[FieldResult]   # authoritative field comparisons
    warnings: list[FieldResult]        # audit-only mismatches (WARN only)

class CaseResult(BaseModel):
    test_case_id: str
    result: CertificationStatus
    bars_passed: int
    bars_failed: int
    bars: list[BarResult]

class MetricResult(BaseModel):
    candidate_count_total: int
    density_efficiency_ratio: float
    trigger_efficiency_ratio: float

class CertificationReport(BaseModel):
    certification_result: CertificationStatus
    behavior_classification: BehaviorClassification  # report-only, never certification-affecting
    test_cases: list[CaseResult]
    metrics: MetricResult
