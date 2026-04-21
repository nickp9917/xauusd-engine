from __future__ import annotations
from src.common.enums import (
    CandidateClass, ReadinessCause, ReadinessState, TriggerState,
    UsabilityClass, ZoneQuality,
)
from src.common.schemas import Layer8Input, Layer8Output
from src.layer8_readiness.recovery import compute_recovery_deficiency_ratio
from src.layer8_readiness.table_e import evaluate_table_e
from src.layer8_readiness.overlays import apply_overlays

_SANITY_STATE = ReadinessState.CONTEXT_BLOCKED
_SANITY_CAUSE = ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE


def _sanity_output(inp: Layer8Input) -> Layer8Output:
    return Layer8Output(
        bar_index=inp.bar_index,
        readiness_state=_SANITY_STATE,
        readiness_cause=_SANITY_CAUSE,
        pre_overlay_readiness_state=_SANITY_STATE,
        pre_overlay_readiness_cause=_SANITY_CAUSE,
        overlay_applied=False,
        recovery_exception_applied=False,
        overlay_reason=None,
    )


def evaluate(inp: Layer8Input) -> Layer8Output:
    """
    Layer 8 — Execution Readiness Engine.

    Processing order:
      Step 1a: Sanity check (usability / zone quality disagreement).
      Step 1b: Trigger normalization (AGED_OUT → NO_TRIGGER).
      Step 1c: Compute restricted_recovery_incomplete_active.
      Step 2:  Table E four-tier lookup (pre-overlay state).
      Step 3:  Recovery ratio computation (only when overlay 4 is eligible;
               None ratio at this point → sanity failure).
      Step 4:  Apply overlays (strict first-match precedence).
    """
    # Step 1a: Sanity check — ACTIVE_TRIGGERABLE with ZONE_INVALID is a contradiction
    if (
        inp.candidate_usability == UsabilityClass.ACTIVE_TRIGGERABLE
        and inp.zone_quality == ZoneQuality.ZONE_INVALID
    ):
        return _sanity_output(inp)

    # Step 1b: Trigger normalization
    effective_trigger = (
        TriggerState.NO_TRIGGER
        if inp.raw_trigger_state == TriggerState.AGED_OUT
        else inp.raw_trigger_state
    )

    # Step 1c: recovery_incomplete_active — overlay 4 eligible when recovery is attached
    # and unsatisfied, regardless of DP (exception path applies to PERMITTED too).
    recovery_incomplete_active = (
        inp.recovery_requirement_attached and not inp.recovery_requirement_satisfied
    )

    # Step 2: Table E
    pre_state, pre_cause = evaluate_table_e(
        inp.candidate_class,
        inp.resolved_30m_profile,
        inp.directional_permission,
        effective_trigger,
    )

    # Step 3: Recovery ratio — only computed when overlay 4 could be eligible.
    # Eligibility requires: recovery_incomplete_active AND pre_state in {READY, RESTRICTED_READY}.
    # None ratio when eligible → undefined predicate → sanity failure.
    recovery_ratio = None
    if recovery_incomplete_active and pre_state in (ReadinessState.READY, ReadinessState.RESTRICTED_READY):
        recovery_ratio = compute_recovery_deficiency_ratio(
            inp.current_bar_close,
            inp.recovery_reference_level,
            inp.candidate_invalidation_boundary,
        )
        if recovery_ratio is None:
            # Zero denominator or missing structural inputs → sanity failure
            return _sanity_output(inp)

    # Step 4: Apply overlays
    final_state, final_cause, overlay_applied, overlay_reason, recovery_exception_applied = apply_overlays(
        pre_state=pre_state,
        pre_cause=pre_cause,
        candidate_class=inp.candidate_class,
        zone_quality=inp.zone_quality,
        raw_trigger_state=inp.raw_trigger_state,
        post_event_reset_incomplete=inp.post_event_reset_incomplete,
        restricted_recovery_incomplete_active=recovery_incomplete_active,
        recovery_deficiency_ratio=recovery_ratio,
    )

    return Layer8Output(
        bar_index=inp.bar_index,
        readiness_state=final_state,
        readiness_cause=final_cause,
        pre_overlay_readiness_state=pre_state,
        pre_overlay_readiness_cause=pre_cause,
        overlay_applied=overlay_applied,
        recovery_exception_applied=recovery_exception_applied,
        overlay_reason=overlay_reason,
    )
