from __future__ import annotations

from src.common.enums import CandidateClass, CandidateTransition
from src.common.schemas import CandidateState


def apply_transition(prior: CandidateState, transition: CandidateTransition) -> CandidateState:
    """
    Apply a Table C transition result to a CandidateState and return the new state.

    dormant_reactivation_eligible is fixed at the time a candidate enters Dormant
    (always True on ACTIVE_TO_DORMANT) and is not mutated by subsequent KEEP_DORMANT
    transitions — eligibility is a property of the Dormant entry event, not of time elapsed.
    """
    if transition == CandidateTransition.INVALIDATE_ALL:
        return CandidateState()

    if transition in (
        CandidateTransition.NO_CHANGE,
        CandidateTransition.KEEP_OBSERVATIONAL,
        CandidateTransition.KEEP_ACTIVE,
        CandidateTransition.KEEP_DORMANT,
    ):
        return prior

    if transition == CandidateTransition.ACTIVE_TO_DORMANT:
        return CandidateState(
            candidate_class=CandidateClass.DORMANT,
            dormant_reactivation_eligible=True,
            bar_index_created=prior.bar_index_created,
        )

    if transition == CandidateTransition.DORMANT_TO_ACTIVE:
        return CandidateState(
            candidate_class=CandidateClass.ACTIVE,
            dormant_reactivation_eligible=False,
            bar_index_created=prior.bar_index_created,
        )

    raise ValueError(f"Unhandled CandidateTransition: {transition!r}")
