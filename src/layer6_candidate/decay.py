from __future__ import annotations

from src.common.enums import CandidateClass, CandidateEvent, TriggerSignal
from src.common.schemas import Layer6CandidateState
from src.layer6_candidate.age import DORMANT_MAX_LIFETIME, OBSERVATIONAL_MAX_LIFETIME

_EXPIRED = Layer6CandidateState()  # NONE class, all counters reset


def evaluate_expiry(
    state: Layer6CandidateState,
    trigger: TriggerSignal,
) -> tuple[Layer6CandidateState, CandidateEvent]:
    """
    Bucket 4 expiry evaluation using only pre-bucket-4 resolved state.

    Observational expiry — iff ALL true:
      - candidate_class = Observational
      - observational_age >= OBSERVATIONAL_MAX_LIFETIME
      - trigger != T1

    Dormant expiry — iff ALL true:
      - candidate_class = Dormant
      - dormant_age >= DORMANT_MAX_LIFETIME

    Returns (updated_state, event).
    If expiry fires, updated_state is a fresh NONE state and event = CND_EXPIRY.
    Otherwise returns (state, NONE) unchanged.

    Bucket-local purity: same-bar bucket 6 outcomes cannot rescue from expiry here.
    """
    cls = state.candidate_class

    if cls == CandidateClass.OBSERVATIONAL:
        if (
            state.observational_age >= OBSERVATIONAL_MAX_LIFETIME
            and trigger != TriggerSignal.T1
        ):
            return _EXPIRED, CandidateEvent.CND_EXPIRY

    if cls == CandidateClass.DORMANT:
        if state.dormant_age >= DORMANT_MAX_LIFETIME:
            return _EXPIRED, CandidateEvent.CND_EXPIRY

    return state, CandidateEvent.NONE
