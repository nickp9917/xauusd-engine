from __future__ import annotations

from src.common.enums import (
    AuthorizationResult,
    CandidateClass,
    CandidateTransition,
    DPStatus,
    ReadinessCause,
    ReadinessState,
    ThirtyMProfile,
    TriggerSignal,
)
from src.common.schemas import CandidateState

_P1_P3 = frozenset({ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3})
_P4_P7 = frozenset({ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7})
_P8_P9 = frozenset({ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B})

_OBS_CAUSE: dict[ThirtyMProfile, ReadinessCause] = {
    ThirtyMProfile.P1: ReadinessCause.RDY_OBSERVATIONAL_ONLY,
    ThirtyMProfile.P2: ReadinessCause.RDY_OBSERVATIONAL_ONLY,
    ThirtyMProfile.P3: ReadinessCause.RDY_OBSERVATIONAL_ONLY,
    ThirtyMProfile.P4: ReadinessCause.RDY_30M_FAILED_PULLBACK,
    ThirtyMProfile.P5: ReadinessCause.RDY_30M_TRANSITION,
    ThirtyMProfile.P6: ReadinessCause.RDY_30M_RANGE,
    ThirtyMProfile.P7: ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK,
}

_ACTIVE_BLOCKED_CAUSE: dict[ThirtyMProfile, ReadinessCause] = {
    ThirtyMProfile.P4: ReadinessCause.RDY_30M_FAILED_PULLBACK,
    ThirtyMProfile.P5: ReadinessCause.RDY_30M_TRANSITION,
    ThirtyMProfile.P6: ReadinessCause.RDY_30M_RANGE,
    ThirtyMProfile.P7: ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK,
}


# ---------------------------------------------------------------------------
# Table B — Candidate presence policy
# ---------------------------------------------------------------------------

def table_b_allowed(profile: ThirtyMProfile) -> bool:
    """Return True when a candidate may exist for the given profile (P1–P7 only)."""
    return profile not in _P8_P9


# ---------------------------------------------------------------------------
# Table C — Candidate transition policy
# ---------------------------------------------------------------------------

def table_c(existing: CandidateState, profile: ThirtyMProfile) -> CandidateTransition:
    """
    Determine the Table C transition for an existing candidate given the current profile.
    Applies to pre-existing candidate objects entering bucket 6 from prior bars.
    """
    if profile in _P8_P9:
        return CandidateTransition.INVALIDATE_ALL

    cls = existing.candidate_class

    if cls == CandidateClass.NONE:
        return CandidateTransition.NO_CHANGE

    if cls == CandidateClass.OBSERVATIONAL:
        return CandidateTransition.KEEP_OBSERVATIONAL

    if cls == CandidateClass.ACTIVE:
        return (
            CandidateTransition.KEEP_ACTIVE
            if profile in _P1_P3
            else CandidateTransition.ACTIVE_TO_DORMANT
        )

    # DORMANT
    if profile in _P1_P3:
        return (
            CandidateTransition.DORMANT_TO_ACTIVE
            if existing.dormant_reactivation_eligible
            else CandidateTransition.KEEP_DORMANT
        )
    return CandidateTransition.KEEP_DORMANT


# ---------------------------------------------------------------------------
# Table D — Triggerability policy
# ---------------------------------------------------------------------------

def table_d_triggerable(candidate_class: CandidateClass, profile: ThirtyMProfile) -> bool:
    """
    Return True only when the operative candidate is TRIGGERABLE_ACTIVE_ONLY:
    Active class + P1/P2/P3 profile.
    All other combinations are NON_TRIGGERABLE or INVALIDATE_TRIGGERABILITY.
    """
    if profile in _P8_P9:
        return False
    return candidate_class == CandidateClass.ACTIVE and profile in _P1_P3


# ---------------------------------------------------------------------------
# Table E — Readiness output policy
# ---------------------------------------------------------------------------

def table_e(
    profile: ThirtyMProfile,
    candidate_class: CandidateClass,
    trigger: TriggerSignal,
    dp_status: DPStatus,
) -> tuple[ReadinessState, ReadinessCause]:
    """
    Return (ReadinessState, ReadinessCause) per the locked Table E matrix.
    Called only after all overlays have been evaluated and none applied.
    T2 is always preempted by the trigger_suspension overlay before reaching here.
    DP_BLOCKED is treated as DP_RESTRICTED for the Table E row lookup;
    authorization_reducer enforces the block.
    """
    RS = ReadinessState
    RC = ReadinessCause

    # Normalise DP_BLOCKED → DP_RESTRICTED for table lookup
    dp = DPStatus.DP_RESTRICTED if dp_status == DPStatus.DP_BLOCKED else dp_status

    if candidate_class == CandidateClass.NONE:
        return RS.NO_SETUP, RC.RDY_NO_CANDIDATE

    if candidate_class == CandidateClass.DORMANT:
        return RS.SETUP_DEVELOPING, RC.RDY_30M_DORMANT

    if candidate_class == CandidateClass.OBSERVATIONAL:
        return RS.SETUP_DEVELOPING, _OBS_CAUSE.get(profile, RC.RDY_NO_CANDIDATE)

    # ACTIVE
    if profile in _ACTIVE_BLOCKED_CAUSE:
        return RS.CONTEXT_BLOCKED, _ACTIVE_BLOCKED_CAUSE[profile]

    if profile in (ThirtyMProfile.P1, ThirtyMProfile.P2):
        if trigger == TriggerSignal.T1:
            if dp == DPStatus.DP_PERMITTED:
                return RS.READY, RC.NONE
            return RS.RESTRICTED_READY, RC.NONE
        return RS.TRIGGER_PENDING, RC.RDY_TRIGGER_PENDING

    if profile == ThirtyMProfile.P3:
        if trigger == TriggerSignal.T1:
            if dp == DPStatus.DP_PERMITTED:
                return RS.RESTRICTED_READY, RC.RDY_30M_MODIFIER_PERMITTED_BLOCK
            return RS.RESTRICTED_READY, RC.NONE
        if dp == DPStatus.DP_PERMITTED:
            return RS.TRIGGER_PENDING, RC.RDY_30M_MODIFIER_PERMITTED_BLOCK
        return RS.TRIGGER_PENDING, RC.RDY_TRIGGER_PENDING

    # Fallback — P8/P9 Active should not be reachable (Table C invalidates them)
    return RS.NO_SETUP, RC.RDY_NO_CANDIDATE


# ---------------------------------------------------------------------------
# Table F — Authorization policy
# ---------------------------------------------------------------------------

def table_f_auth_allowed(profile: ThirtyMProfile) -> bool:
    """Return True for P1/P2/P3 (AUTH_ALLOWED). False for all others."""
    return profile in _P1_P3


# ---------------------------------------------------------------------------
# Overlay precedence resolver
# ---------------------------------------------------------------------------

def check_overlays(
    post_event_reset_active: bool,
    zone_quality_invalid: bool,
    trigger_suspension_active: bool,
    restricted_recovery_incomplete_active: bool,
) -> tuple[ReadinessState, ReadinessCause] | None:
    """
    Evaluate overlays in precedence order. Return (state, cause) if any fires,
    or None if Table E should be consulted.
    T2 is always preempted by trigger_suspension_active before Table E is reached.
    """
    if post_event_reset_active:
        return ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_POST_EVENT_RESET
    if zone_quality_invalid:
        return ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_ZONE_INVALID
    if trigger_suspension_active:
        return ReadinessState.TRIGGER_PENDING, ReadinessCause.RDY_TRIGGER_SUSPENDED
    if restricted_recovery_incomplete_active:
        return ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_RECOVERY_INCOMPLETE
    return None


# ---------------------------------------------------------------------------
# Authorization reducer
# ---------------------------------------------------------------------------

def authorization_reducer(
    readiness_state: ReadinessState,
    dp_status: DPStatus,
    profile: ThirtyMProfile,
) -> AuthorizationResult:
    """
    Final authorization reducer.
    - Authorized         : Ready + DP_PERMITTED + AUTH_ALLOWED + no veto
    - Authorized w/ Restriction: Restricted-Ready + DP_RESTRICTED + AUTH_ALLOWED + no veto
    - Not Authorized     : all other cases, including DP_BLOCKED
    """
    if not table_f_auth_allowed(profile):
        return AuthorizationResult.NOT_AUTHORIZED
    if dp_status == DPStatus.DP_BLOCKED:
        return AuthorizationResult.NOT_AUTHORIZED
    if readiness_state == ReadinessState.READY and dp_status == DPStatus.DP_PERMITTED:
        return AuthorizationResult.AUTHORIZED
    if (
        readiness_state == ReadinessState.RESTRICTED_READY
        and dp_status == DPStatus.DP_RESTRICTED
    ):
        return AuthorizationResult.AUTHORIZED_WITH_RESTRICTION
    return AuthorizationResult.NOT_AUTHORIZED
