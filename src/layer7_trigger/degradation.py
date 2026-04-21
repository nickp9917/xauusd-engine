from __future__ import annotations

from src.common.enums import (
    CandidateClass,
    DegradationClass,
    Direction,
    DirectionalContext,
    StructuralState,
    TriggerState,
)
from src.common.schemas import Layer7Input


def _is_directional_in_direction(
    structural_state: StructuralState,
    directional_context: DirectionalContext,
    direction: Direction,
    fp_permitted: bool,
) -> bool:
    """
    True iff the structural state is directionally confirming for the
    evaluated direction:  Trend or Pullback (with matching directional context),
    or Failed Pullback if fp_permitted.
    """
    required_context = (
        DirectionalContext.Bullish if direction == Direction.LONG
        else DirectionalContext.Bearish
    )
    if directional_context != required_context:
        return False
    if structural_state in (StructuralState.Trend, StructuralState.Pullback):
        return True
    if structural_state == StructuralState.Failed_Pullback:
        return fp_permitted
    return False


def transition_boundary_approach_active(inp: Layer7Input) -> bool:
    """
    True iff all are true:
    - Current 5M structural state is directional in the evaluated direction
      (Trend, Pullback, or Failed Pullback if fp_permitted).
    - Prior 5M structural state was also directional in the same direction.
      (This is the two-consecutive-bar directional condition; the lower-high /
      lower-low weakening signal requires upstream resolution not available in
      Layer7Input and is assumed satisfied when both bars are directional.)
    - Current state has not become Transition (subsumed by the first condition
      since Transition is not directional).
    """
    fp = inp.five_minute_failed_pullback_trigger_permitted

    current_directional = _is_directional_in_direction(
        inp.five_minute_structural_state_current,
        inp.five_minute_directional_context_current,
        inp.direction,
        fp,
    )
    if not current_directional:
        return False

    prior_directional = _is_directional_in_direction(
        inp.five_minute_structural_state_prior,
        inp.five_minute_directional_context_prior,
        inp.direction,
        fp,
    )
    return prior_directional


def next_deterioration_candidate_invalidation_risk(
    active_class_eligible: bool,
    candidate_class: CandidateClass,
    current_trigger_state: TriggerState,
    deg_mild: bool,
    deg_intermediate: bool,
    higher_structure_support_intact: bool,
    four_hour_directionally_compatible: bool,
    explicit_candidate_invalidation_active: bool,
) -> bool:
    """
    True iff all are true:
    - trigger state = Trigger Confirmed
    - candidate class = Active
    - active_class_eligible = True
    - at least one non-severe degradation class is currently active
    - at least one of the three frozen single-step hypothetical changes
      would make active_class_eligible = False:
        · loss of higher_structure_support_intact
        · loss of four_hour_directionally_compatible
        · explicit_candidate_invalidation_active = True
    """
    if current_trigger_state != TriggerState.CONFIRMED:
        return False
    if candidate_class != CandidateClass.ACTIVE:
        return False
    if not active_class_eligible:
        return False
    if not (deg_mild or deg_intermediate):
        return False
    return (
        not higher_structure_support_intact
        or not four_hour_directionally_compatible
        or explicit_candidate_invalidation_active
    )


def classify_degradation(
    inp: Layer7Input,
    current_trigger_state: TriggerState,
) -> DegradationClass:
    """
    Classify the degradation severity for the current bar.

    Accepts the effective trigger state at the point of degradation evaluation
    (after dormancy-termination and structure-coupling checks have been applied).

    Priority: DEG_SEVERE > DEG_INTERMEDIATE > DEG_MILD > NONE.

    Base conditions required by all classes:
    - current_trigger_state = Trigger Confirmed
    - candidate_class = Active
    - active_class_eligible = True

    DEG_SEVERE:
    - active_class_eligible = True
    - four_hour_directionally_compatible = False
      OR next_deterioration_candidate_invalidation_risk = True

    DEG_INTERMEDIATE (DEG_SEVERE = False):
    - higher_structure_support_intact = True
    - transition_boundary_approach_active = True

    DEG_MILD (DEG_SEVERE = False, DEG_INTERMEDIATE = False):
    - higher_structure_support_intact = False
    - four_hour_directionally_compatible = True
    - one_hour_directionally_compatible = False
    """
    # Base conditions
    if current_trigger_state != TriggerState.CONFIRMED:
        return DegradationClass.NONE
    if inp.candidate_class != CandidateClass.ACTIVE:
        return DegradationClass.NONE
    if not inp.active_class_eligible:
        return DegradationClass.NONE

    four_h = inp.four_hour_directionally_compatible
    one_h  = inp.one_hour_directionally_compatible
    hsi    = inp.higher_structure_support_intact

    # Tentative non-severe classification used by next_risk computation.
    # These are evaluated without the DEG_SEVERE override applied yet
    # (DEG_SEVERE is the result, so it cannot gate its own inputs).
    # Honor per-bar override if set; otherwise derive from 5M structural states.
    tba = (
        inp.transition_boundary_approach_active
        if inp.transition_boundary_approach_active is not None
        else transition_boundary_approach_active(inp)
    )
    deg_intermediate_tentative = hsi and tba
    deg_mild_tentative         = not hsi and four_h and not one_h

    next_risk = next_deterioration_candidate_invalidation_risk(
        active_class_eligible=inp.active_class_eligible,
        candidate_class=inp.candidate_class,
        current_trigger_state=current_trigger_state,
        deg_mild=deg_mild_tentative,
        deg_intermediate=deg_intermediate_tentative,
        higher_structure_support_intact=hsi,
        four_hour_directionally_compatible=four_h,
        explicit_candidate_invalidation_active=inp.explicit_candidate_invalidation_active,
    )

    # DEG_SEVERE — highest priority
    if not four_h or next_risk:
        return DegradationClass.DEG_SEVERE

    # DEG_INTERMEDIATE
    if deg_intermediate_tentative:
        return DegradationClass.DEG_INTERMEDIATE

    # DEG_MILD
    if deg_mild_tentative:
        return DegradationClass.DEG_MILD

    return DegradationClass.NONE
