import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import (
    CandidateClass, TriggerDiagnosticReason, TriggerState, ZoneState,
)
from src.layer7_trigger.aging import TRIGGER_AGE_RESET
from src.layer7_trigger.suspension import resolve_suspension


# ---------------------------------------------------------------------------
# Case B — structural degradation (active_class_eligible = False)
# ---------------------------------------------------------------------------

def test_case_b_returns_no_trigger():
    state, age, diag = resolve_suspension(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.NO_TRIGGER


def test_case_b_diagnostic_is_trg_invalidate():
    _, _, diag = resolve_suspension(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert diag == TriggerDiagnosticReason.TRG_INVALIDATE


def test_case_b_takes_priority_over_case_a():
    # Zone clears (INVALID→STRONG) and candidate=Active, but eligible=False
    # Case B must win
    state, _, diag = resolve_suspension(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.NO_TRIGGER
    assert diag == TriggerDiagnosticReason.TRG_INVALIDATE


def test_case_b_age_resets():
    _, age, _ = resolve_suspension(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert age == TRIGGER_AGE_RESET


# ---------------------------------------------------------------------------
# Case A — zone transitions ZONE_INVALID → ZONE_STRONG / ZONE_DEGRADED
# ---------------------------------------------------------------------------

def test_case_a_invalid_to_strong_active_eligible_resets_to_no_trigger():
    state, age, diag = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.NO_TRIGGER
    assert age == TRIGGER_AGE_RESET
    assert diag is None


def test_case_a_invalid_to_degraded_active_eligible_resets_to_no_trigger():
    state, age, diag = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_DEGRADED,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.NO_TRIGGER
    assert age == TRIGGER_AGE_RESET
    assert diag is None


def test_case_a_resets_to_no_trigger_not_confirmed():
    # Invariant: suspended triggers never resume directly
    # Case A produces NO_TRIGGER, not CONFIRMED
    state, _, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.NO_TRIGGER
    assert state != TriggerState.CONFIRMED


def test_case_a_no_diagnostic():
    _, _, diag = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert diag is None


# ---------------------------------------------------------------------------
# Suspension persists — neither case applies
# ---------------------------------------------------------------------------

def test_suspension_persists_zone_still_invalid():
    state, _, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_INVALID,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.SUSPENDED


def test_suspension_persists_no_zone_transition_strong_to_strong():
    # Prior was ZONE_STRONG (not ZONE_INVALID) — no qualifying transition
    state, _, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_STRONG,
    )
    assert state == TriggerState.SUSPENDED


def test_suspension_persists_degraded_to_strong_not_qualifying():
    # Prior was ZONE_DEGRADED (not ZONE_INVALID) — Case A requires INVALID origin
    state, _, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_DEGRADED,
    )
    assert state == TriggerState.SUSPENDED


def test_suspension_persists_when_candidate_not_active():
    # Zone clears but candidate is Observational — Case A not satisfied
    state, _, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.OBSERVATIONAL,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert state == TriggerState.SUSPENDED


def test_suspension_persists_no_diagnostic():
    _, _, diag = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_INVALID,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert diag is None


# ---------------------------------------------------------------------------
# Age is always TRIGGER_AGE_RESET in all outcomes
# ---------------------------------------------------------------------------

def test_age_reset_in_case_a():
    _, age, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_STRONG,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert age == TRIGGER_AGE_RESET


def test_age_reset_in_case_b():
    _, age, _ = resolve_suspension(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_INVALID,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert age == TRIGGER_AGE_RESET


def test_age_reset_when_suspension_persists():
    _, age, _ = resolve_suspension(
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        current_zone_state=ZoneState.ZONE_INVALID,
        prior_zone_state=ZoneState.ZONE_INVALID,
    )
    assert age == TRIGGER_AGE_RESET
