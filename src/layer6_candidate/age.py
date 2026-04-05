from __future__ import annotations

from src.common.enums import CandidateClass
from src.common.schemas import Layer6CandidateState

# ---------------------------------------------------------------------------
# Lifetime constants (locked)
# ---------------------------------------------------------------------------

OBSERVATIONAL_MAX_LIFETIME: int = 3
DORMANT_MAX_LIFETIME:       int = 5

assert DORMANT_MAX_LIFETIME >= OBSERVATIONAL_MAX_LIFETIME


def increment_age(state: Layer6CandidateState) -> Layer6CandidateState:
    """
    Increment the age counter for the current class by +1.

    Rules (locked):
    - Only Observational and Dormant classes have expiry-relevant age counters.
    - Active class carries no age counter for expiry purposes.
    - Age on the creation/transition bar is 0; increment is applied on each
      subsequent fully closed survival bar.
    - Observational age and Dormant age are separate; never summed or inherited.
    """
    cls = state.candidate_class

    if cls == CandidateClass.OBSERVATIONAL:
        return state.model_copy(update={"observational_age": state.observational_age + 1})

    if cls == CandidateClass.DORMANT:
        return state.model_copy(update={"dormant_age": state.dormant_age + 1})

    # ACTIVE and NONE: no age increment
    return state
