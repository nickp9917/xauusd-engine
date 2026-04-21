from __future__ import annotations

from src.common.enums import (
    AuthorizationSanityCause,
    CandidateClass,
    ReadinessCause,
    ReadinessState,
    TriggerState,
)
from src.common.schemas import Layer9Input

# Valid (readiness_state, readiness_cause) pairings.
_VALID_STATE_CAUSE_PAIRS: set[tuple[ReadinessState, ReadinessCause]] = {
    # NO_SETUP
    (ReadinessState.NO_SETUP, ReadinessCause.RDY_NO_CANDIDATE),
    # SETUP_DEVELOPING
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_OBSERVATIONAL_ONLY),
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_FAILED_PULLBACK),
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_TRANSITION),
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_RANGE),
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK),
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_MODIFIER_PERMITTED_BLOCK),
    (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_DORMANT),
    # CONTEXT_BLOCKED
    (ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_DP_BLOCKED),
    (ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_ZONE_INVALID),
    (ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_TRIGGER_SUSPENDED),
    (ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_RECOVERY_INCOMPLETE),
    (ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE),
    # TRIGGER_PENDING
    (ReadinessState.TRIGGER_PENDING, ReadinessCause.RDY_TRIGGER_PENDING),
    # READY
    (ReadinessState.READY, ReadinessCause.NONE),
    # RESTRICTED_READY
    (ReadinessState.RESTRICTED_READY, ReadinessCause.NONE),
    (ReadinessState.RESTRICTED_READY, ReadinessCause.RDY_RECOVERY_INCOMPLETE),
    # RESET_PENDING
    (ReadinessState.RESET_PENDING, ReadinessCause.RDY_POST_EVENT_RESET),
}


def check_schema(inp: Layer9Input) -> AuthorizationSanityCause | None:
    """
    Validate schema-level integrity of Layer9Input.

    Since Pydantic v2 guarantees type validity at construction time, this is
    a passthrough stub that always returns None. Kept for completeness.
    """
    return None


def check_scope(inp: Layer9Input) -> AuthorizationSanityCause | None:
    """
    Check that readiness_state / readiness_cause pairings are structurally valid
    for both the final (post-overlay) and pre-overlay fields.
    """
    if (inp.readiness_state, inp.readiness_cause) not in _VALID_STATE_CAUSE_PAIRS:
        return AuthorizationSanityCause.SANITY_SCOPE_VIOLATION
    if (inp.pre_overlay_readiness_state, inp.pre_overlay_readiness_cause) not in _VALID_STATE_CAUSE_PAIRS:
        return AuthorizationSanityCause.SANITY_SCOPE_VIOLATION
    return None


def check_trigger_class_mismatch(inp: Layer9Input) -> AuthorizationSanityCause | None:
    """
    Detect structural mismatches between raw_trigger_state and candidate_class.

    Rules:
    - CONFIRMED + candidate_class != ACTIVE → mismatch
    - SUSPENDED + candidate_class == NONE   → mismatch
    - AGED_OUT  + candidate_class == NONE   → mismatch
    """
    if inp.raw_trigger_state == TriggerState.CONFIRMED and inp.candidate_class != CandidateClass.ACTIVE:
        return AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH
    if inp.raw_trigger_state == TriggerState.SUSPENDED and inp.candidate_class == CandidateClass.NONE:
        return AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH
    if inp.raw_trigger_state == TriggerState.AGED_OUT and inp.candidate_class == CandidateClass.NONE:
        return AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH
    return None


def check_readiness_trigger_conflict(inp: Layer9Input) -> AuthorizationSanityCause | None:
    """
    Detect conflicts between readiness_state and raw_trigger_state.

    Rules:
    - READY + raw_trigger_state != CONFIRMED          → conflict
    - RESTRICTED_READY + raw_trigger_state != CONFIRMED → conflict
    - TRIGGER_PENDING + raw_trigger_state == CONFIRMED → conflict
    """
    if inp.readiness_state == ReadinessState.READY and inp.raw_trigger_state != TriggerState.CONFIRMED:
        return AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT
    if inp.readiness_state == ReadinessState.RESTRICTED_READY and inp.raw_trigger_state != TriggerState.CONFIRMED:
        return AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT
    if inp.readiness_state == ReadinessState.TRIGGER_PENDING and inp.raw_trigger_state == TriggerState.CONFIRMED:
        return AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT
    return None


def evaluate_sanity(inp: Layer9Input) -> AuthorizationSanityCause | None:
    """Returns the first (highest-priority) sanity cause that fires, or None."""
    # Priority 1: schema violation (always None — Pydantic v2 passthrough)
    result = check_schema(inp)
    if result is not None:
        return result

    # Priority 2: scope violation
    result = check_scope(inp)
    if result is not None:
        return result

    # Priority 3: trigger class mismatch
    result = check_trigger_class_mismatch(inp)
    if result is not None:
        return result

    # Priority 4: readiness / trigger conflict
    result = check_readiness_trigger_conflict(inp)
    if result is not None:
        return result

    # Priority 5: catch-all undefined predicate (never fires in this version)
    return None
