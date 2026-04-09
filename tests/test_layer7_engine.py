import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from src.common.enums import (
    CandidateClass, DegradationClass, Direction, DirectionalContext,
    NormalizedTrigger, StructuralState, TriggerDiagnosticReason,
    TriggerState, UsabilityClass, ZoneState,
)
from src.common.schemas import Layer7Input, Layer7Output, Layer7TriggerState
from src.layer7_trigger.engine import evaluate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _prior(
    trigger_state: TriggerState = TriggerState.NO_TRIGGER,
    trigger_age: Decimal = Decimal("0.0"),
    non_severe_prior: bool = False,
    prior_zone: ZoneState = ZoneState.ZONE_STRONG,
    prior_candidate_class: CandidateClass = CandidateClass.ACTIVE,
) -> Layer7TriggerState:
    return Layer7TriggerState(
        trigger_state=trigger_state,
        trigger_age=trigger_age,
        non_severe_degradation_active_prior_bar=non_severe_prior,
        prior_zone_state=prior_zone,
        prior_candidate_class=prior_candidate_class,
    )


def _inp(
    direction: Direction = Direction.LONG,
    bar_index: int = 0,
    candidate_class: CandidateClass = CandidateClass.ACTIVE,
    candidate_usability: UsabilityClass = UsabilityClass.ACTIVE_TRIGGERABLE,
    active_class_eligible: bool = True,
    higher_structure_support_intact: bool = True,
    four_hour_directionally_compatible: bool = True,
    one_hour_directionally_compatible: bool = True,
    zone_state: ZoneState = ZoneState.ZONE_STRONG,
    ss_current: StructuralState = StructuralState.Range,
    dc_current: DirectionalContext = DirectionalContext.Neutral,
    ss_prior: StructuralState = StructuralState.Range,
    dc_prior: DirectionalContext = DirectionalContext.Neutral,
    fp_permitted: bool = False,
    explicit_candidate_invalidation_active: bool = False,
    execution_consumed_trigger: bool = False,
    prior_trigger_state: Layer7TriggerState | None = None,
) -> Layer7Input:
    return Layer7Input(
        bar_index=bar_index,
        direction=direction,
        candidate_class=candidate_class,
        candidate_usability=candidate_usability,
        active_class_eligible=active_class_eligible,
        higher_structure_support_intact=higher_structure_support_intact,
        four_hour_directionally_compatible=four_hour_directionally_compatible,
        one_hour_directionally_compatible=one_hour_directionally_compatible,
        zone_state=zone_state,
        five_minute_structural_state_current=ss_current,
        five_minute_structural_state_prior=ss_prior,
        five_minute_directional_context_current=dc_current,
        five_minute_directional_context_prior=dc_prior,
        five_minute_failed_pullback_trigger_permitted=fp_permitted,
        explicit_candidate_invalidation_active=explicit_candidate_invalidation_active,
        execution_consumed_trigger=execution_consumed_trigger,
        prior_trigger_state=prior_trigger_state or _prior(),
    )


def _with_shift(direction: Direction = Direction.LONG, **kwargs) -> Layer7Input:
    """Standard input with a fresh directional shift on the current bar."""
    if direction == Direction.LONG:
        return _inp(
            direction=direction,
            ss_current=StructuralState.Trend,
            dc_current=DirectionalContext.Bullish,
            ss_prior=StructuralState.Range,
            dc_prior=DirectionalContext.Neutral,
            **kwargs,
        )
    return _inp(
        direction=direction,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Output schema
# ---------------------------------------------------------------------------

def test_output_is_layer7output_with_all_fields():
    out = evaluate(_inp())
    assert isinstance(out, Layer7Output)
    assert isinstance(out.bar_index, int)
    assert isinstance(out.direction, Direction)
    assert isinstance(out.trigger_state_raw, TriggerState)
    assert isinstance(out.trigger_state_normalized, NormalizedTrigger)
    assert isinstance(out.trigger_age, Decimal)
    assert isinstance(out.degradation_class, DegradationClass)
    assert isinstance(out.execution_consumed_trigger_rejected, bool)
    assert isinstance(out.execution_consumed_trigger_late, bool)
    assert isinstance(out.updated_trigger_state, Layer7TriggerState)
    assert out.structural_diagnostic_reason is None
    assert out.execution_diagnostic_reason is None


def test_bar_index_echoed():
    out = evaluate(_inp(bar_index=42))
    assert out.bar_index == 42


def test_direction_echoed():
    out = evaluate(_inp(direction=Direction.SHORT))
    assert out.direction == Direction.SHORT


# ---------------------------------------------------------------------------
# Trigger confirmation
# ---------------------------------------------------------------------------

def test_shift_with_active_triggerable_confirms_trigger():
    out = evaluate(_with_shift())
    assert out.trigger_state_raw == TriggerState.CONFIRMED


def test_confirmed_trigger_age_starts_at_zero():
    out = evaluate(_with_shift())
    assert out.trigger_age == Decimal("0.0")


def test_no_shift_stays_no_trigger():
    out = evaluate(_inp())
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER


def test_shift_not_confirmed_when_not_active_triggerable():
    # Observational candidate — shift present but not triggerable
    out = evaluate(_with_shift(
        candidate_class=CandidateClass.OBSERVATIONAL,
        candidate_usability=UsabilityClass.OBSERVATIONAL_NOT_TRIGGERABLE,
    ))
    assert out.trigger_state_raw != TriggerState.CONFIRMED


def test_short_shift_confirms_on_short_pass():
    out = evaluate(_with_shift(direction=Direction.SHORT))
    assert out.trigger_state_raw == TriggerState.CONFIRMED


# ---------------------------------------------------------------------------
# Trigger normalization
# ---------------------------------------------------------------------------

def test_confirmed_normalizes_to_confirmed():
    out = evaluate(_with_shift())
    assert out.trigger_state_normalized == NormalizedTrigger.CONFIRMED


def test_no_trigger_normalizes_to_absent():
    out = evaluate(_inp())
    assert out.trigger_state_normalized == NormalizedTrigger.ABSENT


def test_aged_out_normalizes_to_absent():
    # Prior CONFIRMED, age=2.0; accumulates to 3.0 → AGED_OUT
    out = evaluate(_inp(prior_trigger_state=_prior(
        trigger_state=TriggerState.CONFIRMED,
        trigger_age=Decimal("2.0"),
    )))
    assert out.trigger_state_raw == TriggerState.AGED_OUT
    assert out.trigger_state_normalized == NormalizedTrigger.ABSENT


def test_suspended_normalizes_to_suspended():
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        zone_state=ZoneState.ZONE_INVALID,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            prior_zone=ZoneState.ZONE_STRONG,
        ),
    ))
    assert out.trigger_state_normalized == NormalizedTrigger.SUSPENDED


# ---------------------------------------------------------------------------
# Trigger aging
# ---------------------------------------------------------------------------

def test_confirmed_trigger_age_increments_by_one_per_clean_bar():
    # Prior CONFIRMED at age=0.0; no degradation → age becomes 1.0
    out = evaluate(_inp(prior_trigger_state=_prior(
        trigger_state=TriggerState.CONFIRMED,
        trigger_age=Decimal("0.0"),
    )))
    assert out.trigger_state_raw == TriggerState.CONFIRMED
    assert out.trigger_age == Decimal("1.0")


def test_confirmed_trigger_at_age_two_increments_to_three_and_expires():
    out = evaluate(_inp(prior_trigger_state=_prior(
        trigger_state=TriggerState.CONFIRMED,
        trigger_age=Decimal("2.0"),
    )))
    assert out.trigger_state_raw == TriggerState.AGED_OUT
    assert out.trigger_age == Decimal("0.0")
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_DECAY


def test_confirmed_trigger_at_age_one_survives():
    out = evaluate(_inp(prior_trigger_state=_prior(
        trigger_state=TriggerState.CONFIRMED,
        trigger_age=Decimal("1.0"),
    )))
    assert out.trigger_state_raw == TriggerState.CONFIRMED
    assert out.trigger_age == Decimal("2.0")


# ---------------------------------------------------------------------------
# Zone suspension
# ---------------------------------------------------------------------------

def test_confirmed_trigger_suspended_when_zone_invalid():
    out = evaluate(_inp(
        zone_state=ZoneState.ZONE_INVALID,
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            prior_zone=ZoneState.ZONE_STRONG,
        ),
    ))
    assert out.trigger_state_raw == TriggerState.SUSPENDED


def test_new_shift_suspended_when_zone_invalid():
    out = evaluate(_with_shift(
        zone_state=ZoneState.ZONE_INVALID,
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
    ))
    assert out.trigger_state_raw == TriggerState.SUSPENDED


# ---------------------------------------------------------------------------
# Suspension resolution — Case A
# ---------------------------------------------------------------------------

def test_suspension_case_a_resets_to_no_trigger():
    out = evaluate(_inp(
        zone_state=ZoneState.ZONE_STRONG,
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.SUSPENDED,
            prior_zone=ZoneState.ZONE_INVALID,
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER


def test_suspension_case_a_no_diagnostic():
    out = evaluate(_inp(
        zone_state=ZoneState.ZONE_STRONG,
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.SUSPENDED,
            prior_zone=ZoneState.ZONE_INVALID,
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.diagnostic_reason is None


# ---------------------------------------------------------------------------
# Suspension resolution — Case B
# ---------------------------------------------------------------------------

def test_suspension_case_b_invalidates_trigger():
    out = evaluate(_inp(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.SUSPENDED,
            prior_zone=ZoneState.ZONE_INVALID,
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_INVALIDATE


# ---------------------------------------------------------------------------
# Structure-trigger coupling
# ---------------------------------------------------------------------------

def test_structure_coupling_invalidates_confirmed_when_not_eligible():
    out = evaluate(_inp(
        active_class_eligible=False,
        candidate_class=CandidateClass.ACTIVE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("0.0"),
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_INVALIDATE


# ---------------------------------------------------------------------------
# Dormancy termination
# ---------------------------------------------------------------------------

def test_dormancy_termination_kills_confirmed_trigger():
    # Prior candidate was Active; current bar candidate is Dormant
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("0.0"),
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_DORMANCY_TERMINATION


def test_dormancy_termination_age_resets():
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("1.0"),
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.trigger_age == Decimal("0.0")


def test_no_dormancy_termination_when_prior_was_not_active():
    # Prior candidate was Observational, not Active → no termination event
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("0.0"),
            prior_candidate_class=CandidateClass.OBSERVATIONAL,
        ),
    ))
    assert out.diagnostic_reason != TriggerDiagnosticReason.TRG_DORMANCY_TERMINATION


def test_dormancy_termination_kills_suspended_trigger():
    # Revision 1: prior SUSPENDED + prior_candidate_class=ACTIVE + current=DORMANT → NO_TRIGGER
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.SUSPENDED,
            trigger_age=Decimal("0.0"),
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_DORMANCY_TERMINATION


def test_dormancy_termination_suspended_age_resets():
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.SUSPENDED,
            trigger_age=Decimal("0.0"),
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    assert out.trigger_age == Decimal("0.0")


# ---------------------------------------------------------------------------
# DEG_SEVERE — immediate invalidation
# ---------------------------------------------------------------------------

def test_deg_severe_immediately_invalidates_confirmed():
    out = evaluate(_inp(
        four_hour_directionally_compatible=False,
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("0.0"),
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_INVALIDATE


# ---------------------------------------------------------------------------
# Non-severe degradation persistence
# ---------------------------------------------------------------------------

def _mild_conditions() -> dict:
    """Input overrides that produce DEG_MILD (hsi=False, 4h=True, 1h=False).
    Note: per classify_degradation, this actually triggers DEG_SEVERE via next_risk
    when hsi=False. To test non-severe persistence, use intermediate (hsi=True, tba=True)."""
    return dict(
        higher_structure_support_intact=True,
        four_hour_directionally_compatible=True,
        one_hour_directionally_compatible=True,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Trend,
        dc_prior=DirectionalContext.Bullish,
    )


def test_non_severe_deg_bar_0_trigger_survives():
    # First bar with DEG_INTERMEDIATE; prior bar had no non-severe degradation
    out = evaluate(_inp(
        **_mild_conditions(),
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("0.0"),
            non_severe_prior=False,
        ),
    ))
    # Bar 0 of degradation: trigger survives
    assert out.trigger_state_raw == TriggerState.CONFIRMED


def test_non_severe_deg_bar_1_trigger_invalidated():
    # Second consecutive bar with non-severe degradation → invalidated
    out = evaluate(_inp(
        **_mild_conditions(),
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("1.5"),  # already accumulated one intermediate bar
            non_severe_prior=True,       # prior bar had non-severe degradation
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_INVALIDATE


# ---------------------------------------------------------------------------
# Execution consumption
# ---------------------------------------------------------------------------

def test_timely_execution_consumption_clears_confirmed_trigger():
    out = evaluate(_inp(
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("1.0"),
        ),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER
    assert out.execution_consumed_trigger_rejected is False
    assert out.execution_consumed_trigger_late is False


def test_late_consumption_rejected_when_trigger_dead():
    # Prior trigger is NO_TRIGGER, no shift on this bar → lifecycle ended
    out = evaluate(_inp(
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(trigger_state=TriggerState.NO_TRIGGER),
    ))
    assert out.execution_consumed_trigger_rejected is True
    assert out.execution_consumed_trigger_late is True
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH


def test_late_consumption_does_not_mutate_trigger_state():
    # Trigger was already dead; state must not change due to late consumption
    out = evaluate(_inp(
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(trigger_state=TriggerState.NO_TRIGGER),
    ))
    assert out.trigger_state_raw == TriggerState.NO_TRIGGER


def test_no_late_flags_when_consumption_not_requested():
    out = evaluate(_inp(execution_consumed_trigger=False))
    assert out.execution_consumed_trigger_rejected is False
    assert out.execution_consumed_trigger_late is False


# ---------------------------------------------------------------------------
# Diagnostic overwrite priority
# ---------------------------------------------------------------------------

def test_dormancy_termination_priority_over_decay():
    # Trigger at age=2.0 would age out (TRG_DECAY), but dormancy termination fires first
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
        prior_trigger_state=_prior(
            trigger_state=TriggerState.CONFIRMED,
            trigger_age=Decimal("2.0"),
            prior_candidate_class=CandidateClass.ACTIVE,
        ),
    ))
    # TRG_DORMANCY_TERMINATION > TRG_DECAY in priority
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_DORMANCY_TERMINATION


# ---------------------------------------------------------------------------
# Updated trigger state carry-forward
# ---------------------------------------------------------------------------

def test_updated_trigger_state_reflects_confirmed():
    out = evaluate(_with_shift())
    assert out.updated_trigger_state.trigger_state == TriggerState.CONFIRMED
    assert out.updated_trigger_state.trigger_age == Decimal("0.0")


def test_updated_trigger_state_reflects_aged_out_reset():
    out = evaluate(_inp(prior_trigger_state=_prior(
        trigger_state=TriggerState.CONFIRMED,
        trigger_age=Decimal("2.0"),
    )))
    assert out.updated_trigger_state.trigger_state == TriggerState.AGED_OUT
    assert out.updated_trigger_state.trigger_age == Decimal("0.0")


def test_updated_trigger_state_carries_zone_state_forward():
    out = evaluate(_inp(zone_state=ZoneState.ZONE_DEGRADED))
    assert out.updated_trigger_state.prior_zone_state == ZoneState.ZONE_DEGRADED


def test_updated_trigger_state_carries_candidate_class_forward():
    out = evaluate(_inp(candidate_class=CandidateClass.ACTIVE))
    assert out.updated_trigger_state.prior_candidate_class == CandidateClass.ACTIVE


# ---------------------------------------------------------------------------
# Revision 2 — structural_diagnostic_reason and execution_diagnostic_reason
# ---------------------------------------------------------------------------

def test_structural_diagnostic_populated_on_structural_death():
    # DEG_SEVERE kills trigger → structural_diagnostic = TRG_INVALIDATE
    out = evaluate(_inp(
        four_hour_directionally_compatible=False,
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        prior_trigger_state=_prior(trigger_state=TriggerState.CONFIRMED),
    ))
    assert out.structural_diagnostic_reason == TriggerDiagnosticReason.TRG_INVALIDATE
    assert out.execution_diagnostic_reason is None


def test_structural_diagnostic_populated_on_decay():
    # Age expires → structural_diagnostic = TRG_DECAY
    out = evaluate(_inp(prior_trigger_state=_prior(
        trigger_state=TriggerState.CONFIRMED,
        trigger_age=Decimal("2.0"),
    )))
    assert out.structural_diagnostic_reason == TriggerDiagnosticReason.TRG_DECAY
    assert out.execution_diagnostic_reason is None


def test_execution_diagnostic_populated_on_late_consumption():
    # Dead trigger consumed late → execution_diagnostic = TRG_CONSUMPTION_AFTER_TRIGGER_DEATH
    out = evaluate(_inp(
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(trigger_state=TriggerState.NO_TRIGGER),
    ))
    assert out.execution_diagnostic_reason == TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH
    assert out.structural_diagnostic_reason is None


def test_both_diagnostics_preserved_when_structural_death_and_late_consumption_coincide():
    # DEG_SEVERE kills trigger; execution layer also tries to consume → both diagnostics set
    out = evaluate(_inp(
        four_hour_directionally_compatible=False,
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(trigger_state=TriggerState.CONFIRMED),
    ))
    assert out.structural_diagnostic_reason == TriggerDiagnosticReason.TRG_INVALIDATE
    assert out.execution_diagnostic_reason == TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH


def test_diagnostic_reason_is_execution_when_both_fire():
    # diagnostic_reason must remain the highest-priority merged view
    out = evaluate(_inp(
        four_hour_directionally_compatible=False,
        active_class_eligible=True,
        candidate_class=CandidateClass.ACTIVE,
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(trigger_state=TriggerState.CONFIRMED),
    ))
    assert out.diagnostic_reason == TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH


def test_no_structural_diagnostic_on_timely_consumption():
    # Clean consumption of live trigger → no structural or execution diagnostic
    out = evaluate(_inp(
        execution_consumed_trigger=True,
        prior_trigger_state=_prior(trigger_state=TriggerState.CONFIRMED),
    ))
    assert out.structural_diagnostic_reason is None
    assert out.execution_diagnostic_reason is None
    assert out.diagnostic_reason is None
