from __future__ import annotations
from src.common.enums import (
    CandidateClass, DPStatus, ReadinessCause, ReadinessState,
    ThirtyMProfile, TriggerState, UsabilityClass,
)

# Supportive profiles: P1, P2, P3
_SUPPORTIVE_PROFILES = {ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3}

# Non-supportive profile → cause
_PROFILE_CAUSE: dict[ThirtyMProfile, ReadinessCause] = {
    ThirtyMProfile.P4:  ReadinessCause.RDY_30M_FAILED_PULLBACK,
    ThirtyMProfile.P5:  ReadinessCause.RDY_30M_TRANSITION,
    ThirtyMProfile.P6:  ReadinessCause.RDY_30M_RANGE,
    ThirtyMProfile.P7:  ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK,
    ThirtyMProfile.P8:  ReadinessCause.RDY_30M_MODIFIER_PERMITTED_BLOCK,
    ThirtyMProfile.P9A: ReadinessCause.RDY_30M_DORMANT,
    ThirtyMProfile.P9B: ReadinessCause.RDY_30M_DORMANT,
}


def evaluate_table_e(
    candidate_class: CandidateClass,
    resolved_30m_profile: ThirtyMProfile,
    directional_permission: DPStatus,
    effective_trigger: TriggerState,  # AGED_OUT already normalized to NO_TRIGGER
) -> tuple[ReadinessState, ReadinessCause]:
    """
    Four-tier Table E lookup. Returns (readiness_state, readiness_cause).

    Tier 1: candidate_class
    Tier 2: resolved_30m_profile (ACTIVE only)
    Tier 3: directional_permission (ACTIVE + supportive)
    Tier 4: effective_trigger (ACTIVE + supportive + not DP_BLOCKED)
    """
    # Tier 1
    if candidate_class == CandidateClass.NONE:
        return ReadinessState.NO_SETUP, ReadinessCause.RDY_NO_CANDIDATE
    if candidate_class == CandidateClass.DORMANT:
        return ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_30M_DORMANT
    if candidate_class == CandidateClass.OBSERVATIONAL:
        return ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_OBSERVATIONAL_ONLY

    # ACTIVE — Tier 2
    if resolved_30m_profile not in _SUPPORTIVE_PROFILES:
        cause = _PROFILE_CAUSE[resolved_30m_profile]
        return ReadinessState.SETUP_DEVELOPING, cause

    # ACTIVE + supportive — Tier 3
    if directional_permission == DPStatus.DP_BLOCKED:
        return ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_DP_BLOCKED

    # ACTIVE + supportive + not DP_BLOCKED — Tier 4
    if effective_trigger == TriggerState.SUSPENDED:
        return ReadinessState.CONTEXT_BLOCKED, ReadinessCause.RDY_TRIGGER_SUSPENDED
    if effective_trigger == TriggerState.CONFIRMED:
        if directional_permission == DPStatus.DP_PERMITTED:
            return ReadinessState.READY, ReadinessCause.NONE
        return ReadinessState.RESTRICTED_READY, ReadinessCause.NONE
    # NO_TRIGGER (AGED_OUT already normalized)
    return ReadinessState.TRIGGER_PENDING, ReadinessCause.RDY_TRIGGER_PENDING
