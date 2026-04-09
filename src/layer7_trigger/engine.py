from __future__ import annotations

from decimal import Decimal

from src.common.enums import (
    CandidateClass,
    DegradationClass,
    Direction,
    NormalizedTrigger,
    RawTriggerSignal,
    TriggerDiagnosticReason,
    TriggerState,
    UsabilityClass,
    ZoneState,
)
from src.common.schemas import Layer7Input, Layer7Output, Layer7TriggerState
from src.layer7_trigger.aging import TRIGGER_AGE_RESET, accumulate_age, apply_expiry
from src.layer7_trigger.degradation import classify_degradation
from src.layer7_trigger.signal_detector import detect_raw_trigger_signal
from src.layer7_trigger.suspension import resolve_suspension

# ---------------------------------------------------------------------------
# Diagnostic overwrite priority (highest index wins)
# ---------------------------------------------------------------------------

_DIAG_PRIORITY: dict[TriggerDiagnosticReason, int] = {
    TriggerDiagnosticReason.TRG_DECAY:                           1,
    TriggerDiagnosticReason.TRG_INVALIDATE:                      2,
    TriggerDiagnosticReason.TRG_DORMANCY_TERMINATION:            3,
    TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH: 4,
}


def _overwrite(
    current: TriggerDiagnosticReason | None,
    new: TriggerDiagnosticReason | None,
) -> TriggerDiagnosticReason | None:
    if new is None:
        return current
    if current is None:
        return new
    return new if _DIAG_PRIORITY[new] > _DIAG_PRIORITY[current] else current


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

def _normalize(state: TriggerState) -> NormalizedTrigger:
    if state == TriggerState.CONFIRMED:
        return NormalizedTrigger.CONFIRMED
    if state == TriggerState.SUSPENDED:
        return NormalizedTrigger.SUSPENDED
    return NormalizedTrigger.ABSENT


# ---------------------------------------------------------------------------
# Direction-gated signal check
# ---------------------------------------------------------------------------

def _direction_confirming(signal: RawTriggerSignal, direction: Direction) -> bool:
    if direction == Direction.LONG:
        return signal == RawTriggerSignal.RAW_TRIGGER_BULLISH_SHIFT
    return signal == RawTriggerSignal.RAW_TRIGGER_BEARISH_SHIFT


# ---------------------------------------------------------------------------
# Main evaluation
# ---------------------------------------------------------------------------

def evaluate(inp: Layer7Input) -> Layer7Output:
    """
    Layer 7 — 5M Trigger Engine.

    Evaluation order (each step may only mutate state if the guard condition
    is met; once a step kills the trigger the subsequent death-path steps
    are skipped naturally because state ≠ CONFIRMED):

      1.  Dormancy termination          (prior Active → current Dormant)
      2.  Structure-trigger coupling    (Confirmed + eligible = False)
      3.  Suspension resolution         (prior state = Suspended)
      4.  Raw trigger signal detection  (formation only, no same-bar death)
      5.  Trigger confirmation          (No Trigger/Aged-Out + valid shift + Triggerable)
          5b. Zone/mode suspension of newly-confirmed trigger
      6.  Zone/mode suspension          (Confirmed + zone invalid / mode unusable)
      7.  Degradation → aging → persistence → expiry   (only while Confirmed)
      8.  Timely execution consumption  (Confirmed + consumed flag)
      9.  Late consumption detection    (consumed flag after lifecycle ended)
    """
    prior = inp.prior_trigger_state
    state: TriggerState = prior.trigger_state
    age: Decimal = prior.trigger_age
    structural_diagnostic: TriggerDiagnosticReason | None = None
    execution_diagnostic: TriggerDiagnosticReason | None = None
    degradation: DegradationClass = DegradationClass.NONE
    rejected: bool = False
    late: bool = False

    # -----------------------------------------------------------------------
    # Step 1 — Dormancy termination
    # -----------------------------------------------------------------------
    if (
        state in (TriggerState.CONFIRMED, TriggerState.SUSPENDED)
        and prior.prior_candidate_class == CandidateClass.ACTIVE
        and inp.candidate_class == CandidateClass.DORMANT
    ):
        state = TriggerState.NO_TRIGGER
        age = TRIGGER_AGE_RESET
        structural_diagnostic = _overwrite(structural_diagnostic, TriggerDiagnosticReason.TRG_DORMANCY_TERMINATION)

    # -----------------------------------------------------------------------
    # Step 2 — Structure-trigger coupling
    # -----------------------------------------------------------------------
    if (
        state == TriggerState.CONFIRMED
        and inp.candidate_class == CandidateClass.ACTIVE
        and not inp.active_class_eligible
    ):
        state = TriggerState.NO_TRIGGER
        age = TRIGGER_AGE_RESET
        structural_diagnostic = _overwrite(structural_diagnostic, TriggerDiagnosticReason.TRG_INVALIDATE)

    # -----------------------------------------------------------------------
    # Step 3 — Suspension resolution
    # -----------------------------------------------------------------------
    if state == TriggerState.SUSPENDED:
        state, age, susp_diag = resolve_suspension(
            active_class_eligible=inp.active_class_eligible,
            candidate_class=inp.candidate_class,
            current_zone_state=inp.zone_state,
            prior_zone_state=prior.prior_zone_state,
        )
        structural_diagnostic = _overwrite(structural_diagnostic, susp_diag)

    # -----------------------------------------------------------------------
    # Step 4 — Raw trigger signal (formation only)
    # -----------------------------------------------------------------------
    raw_signal = detect_raw_trigger_signal(inp)

    # -----------------------------------------------------------------------
    # Step 5 — Trigger confirmation or zone-suspended formation
    # -----------------------------------------------------------------------
    if state in (TriggerState.NO_TRIGGER, TriggerState.AGED_OUT):
        if _direction_confirming(raw_signal, inp.direction):
            if inp.candidate_usability == UsabilityClass.ACTIVE_TRIGGERABLE:
                state = TriggerState.CONFIRMED
                age = TRIGGER_AGE_RESET
            elif inp.candidate_usability == UsabilityClass.ACTIVE_SUSPENDED:
                # Trigger would form but zone/mode suspends it immediately
                state = TriggerState.SUSPENDED
                age = TRIGGER_AGE_RESET

    # -----------------------------------------------------------------------
    # Step 6 — Zone/mode suspension of a carry-forward confirmed trigger
    # -----------------------------------------------------------------------
    if state == TriggerState.CONFIRMED and (
        inp.zone_state == ZoneState.ZONE_INVALID
        or inp.candidate_usability == UsabilityClass.ACTIVE_SUSPENDED
    ):
        state = TriggerState.SUSPENDED
        age = TRIGGER_AGE_RESET

    # -----------------------------------------------------------------------
    # Step 7 — Degradation, aging, persistence, expiry  (Confirmed only)
    # -----------------------------------------------------------------------
    if state == TriggerState.CONFIRMED:
        degradation = classify_degradation(inp, TriggerState.CONFIRMED)

        if degradation == DegradationClass.DEG_SEVERE:
            state = TriggerState.NO_TRIGGER
            age = TRIGGER_AGE_RESET
            structural_diagnostic = _overwrite(structural_diagnostic, TriggerDiagnosticReason.TRG_INVALIDATE)
        else:
            # Age accumulation: only on bars where trigger was already confirmed
            # (on the confirmation bar itself, age stays at 0.0)
            if prior.trigger_state == TriggerState.CONFIRMED:
                age = accumulate_age(age, degradation)

            # Non-severe persistence: both current and prior bar non-severe
            non_severe = degradation in (
                DegradationClass.DEG_INTERMEDIATE,
                DegradationClass.DEG_MILD,
            )
            if non_severe and prior.non_severe_degradation_active_prior_bar:
                state = TriggerState.NO_TRIGGER
                age = TRIGGER_AGE_RESET
                structural_diagnostic = _overwrite(structural_diagnostic, TriggerDiagnosticReason.TRG_INVALIDATE)
            else:
                # Expiry check (>= 3.0)
                state, age, expiry_diag = apply_expiry(age)
                structural_diagnostic = _overwrite(structural_diagnostic, expiry_diag)

    # -----------------------------------------------------------------------
    # Step 8 — Timely execution consumption
    # -----------------------------------------------------------------------
    timely_consumed = False
    if state == TriggerState.CONFIRMED and inp.execution_consumed_trigger:
        state = TriggerState.NO_TRIGGER
        age = TRIGGER_AGE_RESET
        timely_consumed = True

    # -----------------------------------------------------------------------
    # Step 9 — Late consumption detection
    # -----------------------------------------------------------------------
    if inp.execution_consumed_trigger and not timely_consumed:
        rejected = True
        late = True
        execution_diagnostic = TriggerDiagnosticReason.TRG_CONSUMPTION_AFTER_TRIGGER_DEATH

    # -----------------------------------------------------------------------
    # Merge diagnostics (highest priority wins)
    # -----------------------------------------------------------------------
    diagnostic_reason = _overwrite(structural_diagnostic, execution_diagnostic)

    # -----------------------------------------------------------------------
    # Build carry-forward state
    # -----------------------------------------------------------------------
    non_severe_this_bar = (
        state == TriggerState.CONFIRMED
        and degradation in (DegradationClass.DEG_INTERMEDIATE, DegradationClass.DEG_MILD)
    )

    updated = Layer7TriggerState(
        trigger_state=state,
        trigger_age=age,
        non_severe_degradation_active_prior_bar=non_severe_this_bar,
        prior_zone_state=inp.zone_state,
        prior_candidate_class=inp.candidate_class,
    )

    return Layer7Output(
        bar_index=inp.bar_index,
        direction=inp.direction,
        trigger_state_raw=state,
        trigger_state_normalized=_normalize(state),
        trigger_age=age,
        degradation_class=degradation,
        diagnostic_reason=diagnostic_reason,
        structural_diagnostic_reason=structural_diagnostic,
        execution_diagnostic_reason=execution_diagnostic,
        execution_consumed_trigger_rejected=rejected,
        execution_consumed_trigger_late=late,
        updated_trigger_state=updated,
    )
