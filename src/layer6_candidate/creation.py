from __future__ import annotations

from src.common.enums import CandidateClass, DPStatus, ThirtyMProfile
from src.common.schemas import Layer6CandidateState, MTFOutput

_P1_P3 = frozenset({ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3})

_DORMANT_TRIGGER_PROFILES: frozenset = frozenset({
    ThirtyMProfile.P4, ThirtyMProfile.P5,
    ThirtyMProfile.P6, ThirtyMProfile.P7,
})
_CANDIDATE_ALLOWED_PROFILES = frozenset({
    ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3,
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
})


def apply_active_to_dormant(
    state: Layer6CandidateState,
    profile: ThirtyMProfile,
) -> Layer6CandidateState:
    """
    ACTIVE_TO_DORMANT: fires when an Active candidate's 30M profile exits P1–P3.
    Guard: candidate_class must be ACTIVE and profile must be in {P4, P5, P6, P7}.
    Preserves bar_index_created, candidate_invalidation_boundary, recovery_reference_level.
    """
    if state.candidate_class != CandidateClass.ACTIVE:
        return state
    if profile not in _DORMANT_TRIGGER_PROFILES:
        return state
    return Layer6CandidateState(
        candidate_class=CandidateClass.DORMANT,
        observational_age=0,
        dormant_age=0,
        dormant_reactivation_eligible=True,
        bar_index_created=state.bar_index_created,
        candidate_invalidation_boundary=state.candidate_invalidation_boundary,
        recovery_reference_level=state.recovery_reference_level,
    )


def compute_active_class_eligible(
    profile: ThirtyMProfile,
    dp_status: DPStatus,
) -> bool:
    """
    active_class_eligible = True iff ALL:
    - resolved_30m_profile ∈ {P1, P2, P3}
    - candidate_presence_policy = CANDIDATE_ALLOWED  (i.e. profile ∈ P1-P7)
    - dp_status ≠ DP_BLOCKED
    """
    return (
        profile in _P1_P3
        and profile in _CANDIDATE_ALLOWED_PROFILES
        and dp_status != DPStatus.DP_BLOCKED
    )


def compute_observational_class_eligible(
    profile: ThirtyMProfile,
    active_class_eligible: bool,
) -> bool:
    """
    observational_class_eligible = True iff ALL:
    - candidate_presence_policy = CANDIDATE_ALLOWED
    - active_class_eligible = False

    Invariant: active_class_eligible and observational_class_eligible are
    mutually exclusive — never both True on the same bar.
    """
    return (
        profile in _CANDIDATE_ALLOWED_PROFILES
        and not active_class_eligible
    )


def try_create_candidate(
    profile: ThirtyMProfile,
    dp_status: DPStatus,
    bar_index: int,
    hard_block_active: bool,
    shock_block_active: bool,
    prior_candidate: Layer6CandidateState,
    candidate_invalidation_boundary: float | None = None,
    recovery_reference_level: float | None = None,
) -> Layer6CandidateState | None:
    """
    Attempt to create a new candidate in bucket 6 under generational independence.

    Returns a new Layer6CandidateState if a candidate should be created,
    or None if no new candidate is warranted.

    hard_block_active and shock_block_active gate initial creation only.
    Existing candidate degradation does not suppress new candidate formation.
    """
    if hard_block_active or shock_block_active:
        return None

    active_eligible = compute_active_class_eligible(profile, dp_status)
    obs_eligible    = compute_observational_class_eligible(profile, active_eligible)

    if active_eligible:
        return Layer6CandidateState(
            candidate_class=CandidateClass.ACTIVE,
            observational_age=0,
            dormant_age=0,
            dormant_reactivation_eligible=False,
            bar_index_created=bar_index,
            candidate_invalidation_boundary=candidate_invalidation_boundary,
            recovery_reference_level=recovery_reference_level,
        )

    if obs_eligible:
        return Layer6CandidateState(
            candidate_class=CandidateClass.OBSERVATIONAL,
            observational_age=0,
            dormant_age=0,
            dormant_reactivation_eligible=False,
            bar_index_created=bar_index,
            candidate_invalidation_boundary=candidate_invalidation_boundary,
            recovery_reference_level=recovery_reference_level,
        )

    return None


def try_upgrade_observational_to_active(
    state: Layer6CandidateState,
    profile: ThirtyMProfile,
    dp_status: DPStatus,
) -> Layer6CandidateState:
    """
    Bucket 6: upgrade existing Observational candidate to Active iff:
    - prior_candidate_class = Observational
    - active_class_eligible = True

    Result: class → Active, observational_age resets, dormant_age = 0,
    dormant_reactivation_eligible = False.
    bar_index_created is preserved from the original Observational creation.
    """
    if state.candidate_class != CandidateClass.OBSERVATIONAL:
        return state

    if not compute_active_class_eligible(profile, dp_status):
        return state

    return Layer6CandidateState(
        candidate_class=CandidateClass.ACTIVE,
        observational_age=0,
        dormant_age=0,
        dormant_reactivation_eligible=False,
        bar_index_created=state.bar_index_created,
    )


def try_reactivate_dormant(
    state: Layer6CandidateState,
    profile: ThirtyMProfile,
    dp_status: DPStatus,
) -> Layer6CandidateState:
    """
    Bucket 6: DORMANT_TO_ACTIVE reactivation iff ALL:
    - prior_candidate_class = Dormant
    - prior_dormant_reactivation_eligible = True
    - active_class_eligible = True

    Result: class → Active, dormant_age resets to 0,
    dormant_reactivation_eligible = False.
    """
    if state.candidate_class != CandidateClass.DORMANT:
        return state

    if not state.dormant_reactivation_eligible:
        return state

    if not compute_active_class_eligible(profile, dp_status):
        return state

    return Layer6CandidateState(
        candidate_class=CandidateClass.ACTIVE,
        observational_age=0,
        dormant_age=0,
        dormant_reactivation_eligible=False,
        bar_index_created=state.bar_index_created,
    )
