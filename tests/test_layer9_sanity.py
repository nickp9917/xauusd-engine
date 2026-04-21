import pytest

from src.common.enums import (
    CandidateClass,
    DPStatus,
    MacroRegime,
    ReadinessCause,
    ReadinessState,
    TriggerState,
    UsabilityClass,
    ZoneQuality,
)
from src.common.schemas import Layer9Input
from src.layer9_authorization.sanity import evaluate_sanity
from src.common.enums import AuthorizationSanityCause


def _inp(**overrides):
    defaults = dict(
        bar_index=1,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        directional_permission=DPStatus.DP_PERMITTED,
        macro_regime=MacroRegime.MACRO_CLEAR,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        zone_quality=ZoneQuality.ZONE_VALID,
    )
    defaults.update(overrides)
    return Layer9Input(**defaults)


# ── 1. Valid input returns None ──────────────────────────────────────────────

def test_valid_input_returns_none():
    """Fully valid input: no sanity cause should fire."""
    assert evaluate_sanity(_inp()) is None


# ── 2-3. SANITY_SCOPE_VIOLATION ─────────────────────────────────────────────

def test_scope_violation_readiness_cause_mismatch():
    """READY state paired with RDY_TRIGGER_PENDING cause is invalid."""
    inp = _inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        # keep raw_trigger_state CONFIRMED so mismatch/conflict don't fire first
        raw_trigger_state=TriggerState.CONFIRMED,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_SCOPE_VIOLATION


def test_scope_violation_pre_overlay_cause_mismatch():
    """Valid post-overlay pair but invalid pre-overlay pair → SCOPE_VIOLATION."""
    inp = _inp(
        pre_overlay_readiness_state=ReadinessState.TRIGGER_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,  # wrong for TRIGGER_PENDING
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_SCOPE_VIOLATION


def test_scope_violation_no_setup_wrong_cause():
    """NO_SETUP must use RDY_NO_CANDIDATE; any other cause is a scope violation."""
    inp = _inp(
        readiness_state=ReadinessState.NO_SETUP,
        readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.NONE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_SCOPE_VIOLATION


def test_scope_violation_context_blocked_wrong_cause():
    """CONTEXT_BLOCKED with a cause not in its valid set → SCOPE_VIOLATION."""
    inp = _inp(
        readiness_state=ReadinessState.CONTEXT_BLOCKED,
        readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.NONE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_SCOPE_VIOLATION


# ── 4-9. SANITY_TRIGGER_CLASS_MISMATCH ──────────────────────────────────────

def test_trigger_class_mismatch_confirmed_observational():
    """CONFIRMED trigger with OBSERVATIONAL candidate is a mismatch."""
    inp = _inp(
        candidate_class=CandidateClass.OBSERVATIONAL,
        readiness_state=ReadinessState.SETUP_DEVELOPING,
        readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        pre_overlay_readiness_state=ReadinessState.SETUP_DEVELOPING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        raw_trigger_state=TriggerState.CONFIRMED,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH


def test_trigger_class_mismatch_confirmed_dormant():
    """CONFIRMED trigger with DORMANT candidate is a mismatch."""
    inp = _inp(
        candidate_class=CandidateClass.DORMANT,
        readiness_state=ReadinessState.SETUP_DEVELOPING,
        readiness_cause=ReadinessCause.RDY_30M_DORMANT,
        pre_overlay_readiness_state=ReadinessState.SETUP_DEVELOPING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_30M_DORMANT,
        raw_trigger_state=TriggerState.CONFIRMED,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH


def test_trigger_class_mismatch_confirmed_none():
    """CONFIRMED trigger with NONE candidate is a mismatch."""
    inp = _inp(
        candidate_class=CandidateClass.NONE,
        readiness_state=ReadinessState.NO_SETUP,
        readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        pre_overlay_readiness_state=ReadinessState.NO_SETUP,
        pre_overlay_readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        raw_trigger_state=TriggerState.CONFIRMED,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH


def test_trigger_class_mismatch_suspended_none():
    """SUSPENDED trigger with NONE candidate is a mismatch."""
    inp = _inp(
        candidate_class=CandidateClass.NONE,
        readiness_state=ReadinessState.NO_SETUP,
        readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        pre_overlay_readiness_state=ReadinessState.NO_SETUP,
        pre_overlay_readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        raw_trigger_state=TriggerState.SUSPENDED,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH


def test_trigger_class_mismatch_aged_out_none():
    """AGED_OUT trigger with NONE candidate is a mismatch."""
    inp = _inp(
        candidate_class=CandidateClass.NONE,
        readiness_state=ReadinessState.NO_SETUP,
        readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        pre_overlay_readiness_state=ReadinessState.NO_SETUP,
        pre_overlay_readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        raw_trigger_state=TriggerState.AGED_OUT,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH


def test_suspended_active_is_not_mismatch():
    """SUSPENDED trigger with ACTIVE candidate is valid — not a mismatch."""
    inp = _inp(
        candidate_class=CandidateClass.ACTIVE,
        readiness_state=ReadinessState.CONTEXT_BLOCKED,
        readiness_cause=ReadinessCause.RDY_TRIGGER_SUSPENDED,
        pre_overlay_readiness_state=ReadinessState.CONTEXT_BLOCKED,
        pre_overlay_readiness_cause=ReadinessCause.RDY_TRIGGER_SUSPENDED,
        raw_trigger_state=TriggerState.SUSPENDED,
    )
    assert evaluate_sanity(inp) is None


# ── 10-14. SANITY_READINESS_TRIGGER_CONFLICT ────────────────────────────────

def test_readiness_trigger_conflict_ready_no_trigger():
    """READY state with NO_TRIGGER is a conflict."""
    inp = _inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT


def test_readiness_trigger_conflict_ready_suspended():
    """READY state with SUSPENDED trigger is a conflict."""
    inp = _inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.SUSPENDED,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT


def test_readiness_trigger_conflict_ready_aged_out():
    """READY state with AGED_OUT trigger is a conflict."""
    inp = _inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.AGED_OUT,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT


def test_readiness_trigger_conflict_restricted_ready_no_trigger():
    """RESTRICTED_READY state with NO_TRIGGER is a conflict."""
    inp = _inp(
        readiness_state=ReadinessState.RESTRICTED_READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.RESTRICTED_READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        directional_permission=DPStatus.DP_RESTRICTED,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT


def test_readiness_trigger_conflict_trigger_pending_confirmed():
    """TRIGGER_PENDING state with CONFIRMED trigger is a conflict."""
    inp = _inp(
        readiness_state=ReadinessState.TRIGGER_PENDING,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        pre_overlay_readiness_state=ReadinessState.TRIGGER_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT


# ── 15-16. Priority ordering ─────────────────────────────────────────────────

def test_priority_scope_before_trigger_class_mismatch():
    """
    When both SCOPE_VIOLATION and TRIGGER_CLASS_MISMATCH would fire,
    SCOPE_VIOLATION (higher priority) must be returned.
    """
    # READY + RDY_TRIGGER_PENDING → SCOPE_VIOLATION
    # CONFIRMED + OBSERVATIONAL   → TRIGGER_CLASS_MISMATCH
    # SCOPE_VIOLATION wins.
    inp = _inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,   # invalid pair
        pre_overlay_readiness_state=ReadinessState.READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.OBSERVATIONAL,         # mismatch with CONFIRMED
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_SCOPE_VIOLATION


def test_priority_trigger_class_before_readiness_conflict():
    """
    When both TRIGGER_CLASS_MISMATCH and READINESS_TRIGGER_CONFLICT would fire,
    TRIGGER_CLASS_MISMATCH (higher priority) must be returned.

    Scenario: READY (valid state/cause) + CONFIRMED + OBSERVATIONAL candidate.
    - TRIGGER_CLASS_MISMATCH: CONFIRMED + OBSERVATIONAL → fires
    - READINESS_TRIGGER_CONFLICT: READY + CONFIRMED → does NOT fire (CONFIRMED is correct for READY)
    Use a different scenario: READY + AGED_OUT + ACTIVE (no mismatch, but conflict).
    Then swap to READY + AGED_OUT + NONE: mismatch (AGED_OUT+NONE) AND conflict (READY+AGED_OUT).
    """
    # READY + AGED_OUT + NONE:
    # TRIGGER_CLASS_MISMATCH: AGED_OUT + NONE → fires (priority 3)
    # READINESS_TRIGGER_CONFLICT: READY + AGED_OUT → fires (priority 4)
    # TRIGGER_CLASS_MISMATCH wins.
    inp = _inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.AGED_OUT,
        candidate_class=CandidateClass.NONE,
    )
    assert evaluate_sanity(inp) == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH


# ── 17. CONTEXT_BLOCKED + CONFIRMED is not a readiness/trigger conflict ──────

def test_context_blocked_confirmed_no_conflict():
    """
    CONTEXT_BLOCKED with CONFIRMED trigger is not a READINESS_TRIGGER_CONFLICT.
    The conflict rules only cover READY, RESTRICTED_READY, and TRIGGER_PENDING.
    """
    inp = _inp(
        readiness_state=ReadinessState.CONTEXT_BLOCKED,
        readiness_cause=ReadinessCause.RDY_DP_BLOCKED,
        pre_overlay_readiness_state=ReadinessState.CONTEXT_BLOCKED,
        pre_overlay_readiness_cause=ReadinessCause.RDY_DP_BLOCKED,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) is None


# ── 18. Various valid combinations return None ───────────────────────────────

def test_valid_no_setup():
    inp = _inp(
        readiness_state=ReadinessState.NO_SETUP,
        readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        pre_overlay_readiness_state=ReadinessState.NO_SETUP,
        pre_overlay_readiness_cause=ReadinessCause.RDY_NO_CANDIDATE,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.NONE,
        candidate_usability=UsabilityClass.NO_CANDIDATE,
    )
    assert evaluate_sanity(inp) is None


def test_valid_setup_developing_observational():
    inp = _inp(
        readiness_state=ReadinessState.SETUP_DEVELOPING,
        readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        pre_overlay_readiness_state=ReadinessState.SETUP_DEVELOPING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.OBSERVATIONAL,
        candidate_usability=UsabilityClass.OBSERVATIONAL_NOT_TRIGGERABLE,
    )
    assert evaluate_sanity(inp) is None


def test_valid_trigger_pending():
    inp = _inp(
        readiness_state=ReadinessState.TRIGGER_PENDING,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        pre_overlay_readiness_state=ReadinessState.TRIGGER_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
    )
    assert evaluate_sanity(inp) is None


def test_valid_restricted_ready_recovery():
    inp = _inp(
        readiness_state=ReadinessState.RESTRICTED_READY,
        readiness_cause=ReadinessCause.RDY_RECOVERY_INCOMPLETE,
        pre_overlay_readiness_state=ReadinessState.RESTRICTED_READY,
        pre_overlay_readiness_cause=ReadinessCause.RDY_RECOVERY_INCOMPLETE,
        directional_permission=DPStatus.DP_RESTRICTED,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) is None


def test_valid_reset_pending():
    inp = _inp(
        readiness_state=ReadinessState.RESET_PENDING,
        readiness_cause=ReadinessCause.RDY_POST_EVENT_RESET,
        pre_overlay_readiness_state=ReadinessState.RESET_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_POST_EVENT_RESET,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.NONE,
        candidate_usability=UsabilityClass.NO_CANDIDATE,
    )
    assert evaluate_sanity(inp) is None


def test_valid_context_blocked_zone_invalid():
    inp = _inp(
        readiness_state=ReadinessState.CONTEXT_BLOCKED,
        readiness_cause=ReadinessCause.RDY_ZONE_INVALID,
        pre_overlay_readiness_state=ReadinessState.CONTEXT_BLOCKED,
        pre_overlay_readiness_cause=ReadinessCause.RDY_ZONE_INVALID,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
        zone_quality=ZoneQuality.ZONE_INVALID,
    )
    assert evaluate_sanity(inp) is None


def test_valid_context_blocked_sanity_undefined():
    """CONTEXT_BLOCKED + RDY_SANITY_UNDEFINED_PREDICATE is a valid pair (Layer 8 sanity output)."""
    inp = _inp(
        readiness_state=ReadinessState.CONTEXT_BLOCKED,
        readiness_cause=ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE,
        pre_overlay_readiness_state=ReadinessState.CONTEXT_BLOCKED,
        pre_overlay_readiness_cause=ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
    )
    assert evaluate_sanity(inp) is None
