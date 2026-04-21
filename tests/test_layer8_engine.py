import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from src.common.enums import (
    CandidateClass, DPStatus, ReadinessCause, ReadinessState,
    ThirtyMProfile, TriggerState, UsabilityClass, ZoneQuality,
)
from src.common.schemas import Layer8Input, Layer8Output
from src.layer8_readiness.engine import evaluate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _inp(
    bar_index: int = 0,
    candidate_class: CandidateClass = CandidateClass.ACTIVE,
    candidate_usability: UsabilityClass = UsabilityClass.ACTIVE_TRIGGERABLE,
    zone_quality: ZoneQuality = ZoneQuality.ZONE_VALID,
    raw_trigger_state: TriggerState = TriggerState.NO_TRIGGER,
    resolved_30m_profile: ThirtyMProfile = ThirtyMProfile.P1,
    directional_permission: DPStatus = DPStatus.DP_PERMITTED,
    recovery_requirement_attached: bool = False,
    recovery_requirement_satisfied: bool = False,
    post_event_reset_incomplete: bool = False,
    current_bar_close: float = 2000.0,
    candidate_invalidation_boundary: float | None = None,
    recovery_reference_level: float | None = None,
) -> Layer8Input:
    return Layer8Input(
        bar_index=bar_index,
        candidate_class=candidate_class,
        candidate_usability=candidate_usability,
        zone_quality=zone_quality,
        raw_trigger_state=raw_trigger_state,
        resolved_30m_profile=resolved_30m_profile,
        directional_permission=directional_permission,
        recovery_requirement_attached=recovery_requirement_attached,
        recovery_requirement_satisfied=recovery_requirement_satisfied,
        post_event_reset_incomplete=post_event_reset_incomplete,
        current_bar_close=current_bar_close,
        candidate_invalidation_boundary=candidate_invalidation_boundary,
        recovery_reference_level=recovery_reference_level,
    )


# ---------------------------------------------------------------------------
# Output schema
# ---------------------------------------------------------------------------

def test_output_is_layer8output():
    out = evaluate(_inp())
    assert isinstance(out, Layer8Output)


def test_bar_index_echoed():
    out = evaluate(_inp(bar_index=99))
    assert out.bar_index == 99


def test_output_has_all_fields():
    out = evaluate(_inp())
    assert isinstance(out.readiness_state, ReadinessState)
    assert isinstance(out.readiness_cause, ReadinessCause)
    assert isinstance(out.pre_overlay_readiness_state, ReadinessState)
    assert isinstance(out.pre_overlay_readiness_cause, ReadinessCause)
    assert isinstance(out.overlay_applied, bool)
    assert isinstance(out.recovery_exception_applied, bool)
    # overlay_reason is Optional[ReadinessCause]
    assert out.overlay_reason is None or isinstance(out.overlay_reason, ReadinessCause)


# ---------------------------------------------------------------------------
# Sanity check — ACTIVE_TRIGGERABLE + ZONE_INVALID
# ---------------------------------------------------------------------------

def test_sanity_failure_active_triggerable_zone_invalid():
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        zone_quality=ZoneQuality.ZONE_INVALID,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE


def test_sanity_failure_pre_overlay_equals_final():
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        zone_quality=ZoneQuality.ZONE_INVALID,
    ))
    assert out.pre_overlay_readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.pre_overlay_readiness_cause == ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE


def test_sanity_failure_overlay_not_applied():
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        zone_quality=ZoneQuality.ZONE_INVALID,
    ))
    assert out.overlay_applied is False
    assert out.recovery_exception_applied is False
    assert out.overlay_reason is None


def test_active_suspended_zone_valid_is_not_sanity_failure():
    # ACTIVE_SUSPENDED + ZONE_VALID is valid (mode-driven suspension)
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        zone_quality=ZoneQuality.ZONE_VALID,
        raw_trigger_state=TriggerState.SUSPENDED,
    ))
    assert out.readiness_cause != ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE


# ---------------------------------------------------------------------------
# Trigger normalization — AGED_OUT → NO_TRIGGER
# ---------------------------------------------------------------------------

def test_aged_out_treated_as_no_trigger():
    out_aged = evaluate(_inp(raw_trigger_state=TriggerState.AGED_OUT))
    out_no   = evaluate(_inp(raw_trigger_state=TriggerState.NO_TRIGGER))
    assert out_aged.readiness_state == out_no.readiness_state
    assert out_aged.readiness_cause == out_no.readiness_cause


def test_aged_out_never_produces_trigger_pending_differently_from_no_trigger():
    out = evaluate(_inp(raw_trigger_state=TriggerState.AGED_OUT))
    assert out.readiness_state == ReadinessState.TRIGGER_PENDING
    assert out.readiness_cause == ReadinessCause.RDY_TRIGGER_PENDING


# ---------------------------------------------------------------------------
# Table E paths through the engine
# ---------------------------------------------------------------------------

def test_none_candidate_no_setup():
    out = evaluate(_inp(
        candidate_class=CandidateClass.NONE,
        candidate_usability=UsabilityClass.NO_CANDIDATE,
    ))
    assert out.readiness_state == ReadinessState.NO_SETUP
    assert out.readiness_cause == ReadinessCause.RDY_NO_CANDIDATE


def test_dormant_candidate_setup_developing():
    out = evaluate(_inp(
        candidate_class=CandidateClass.DORMANT,
        candidate_usability=UsabilityClass.DORMANT_NOT_TRIGGERABLE,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_30M_DORMANT


def test_observational_candidate_setup_developing():
    out = evaluate(_inp(
        candidate_class=CandidateClass.OBSERVATIONAL,
        candidate_usability=UsabilityClass.OBSERVATIONAL_NOT_TRIGGERABLE,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_OBSERVATIONAL_ONLY


def test_active_non_supportive_profile_setup_developing():
    out = evaluate(_inp(
        candidate_class=CandidateClass.ACTIVE,
        resolved_30m_profile=ThirtyMProfile.P6,
        raw_trigger_state=TriggerState.CONFIRMED,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_30M_RANGE


def test_active_p1_confirmed_dp_permitted_ready():
    out = evaluate(_inp(
        candidate_class=CandidateClass.ACTIVE,
        resolved_30m_profile=ThirtyMProfile.P1,
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_PERMITTED,
    ))
    assert out.readiness_state == ReadinessState.READY
    assert out.readiness_cause == ReadinessCause.NONE
    assert out.overlay_applied is False


def test_active_p1_confirmed_dp_restricted_restricted_ready():
    out = evaluate(_inp(
        candidate_class=CandidateClass.ACTIVE,
        resolved_30m_profile=ThirtyMProfile.P1,
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_RESTRICTED,
    ))
    assert out.readiness_state == ReadinessState.RESTRICTED_READY
    assert out.readiness_cause == ReadinessCause.NONE


def test_active_p1_no_trigger_dp_permitted_trigger_pending():
    out = evaluate(_inp(
        candidate_class=CandidateClass.ACTIVE,
        resolved_30m_profile=ThirtyMProfile.P1,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        directional_permission=DPStatus.DP_PERMITTED,
    ))
    assert out.readiness_state == ReadinessState.TRIGGER_PENDING
    assert out.readiness_cause == ReadinessCause.RDY_TRIGGER_PENDING


def test_active_p1_dp_blocked_context_blocked():
    out = evaluate(_inp(
        candidate_class=CandidateClass.ACTIVE,
        resolved_30m_profile=ThirtyMProfile.P1,
        directional_permission=DPStatus.DP_BLOCKED,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_DP_BLOCKED


def test_active_p1_suspended_trigger_context_blocked():
    out = evaluate(_inp(
        candidate_class=CandidateClass.ACTIVE,
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        resolved_30m_profile=ThirtyMProfile.P1,
        raw_trigger_state=TriggerState.SUSPENDED,
        zone_quality=ZoneQuality.ZONE_VALID,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED


# ---------------------------------------------------------------------------
# Pre-overlay audit fields
# ---------------------------------------------------------------------------

def test_pre_overlay_preserved_when_no_overlay():
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_PERMITTED,
    ))
    assert out.pre_overlay_readiness_state == ReadinessState.READY
    assert out.pre_overlay_readiness_cause == ReadinessCause.NONE
    assert out.readiness_state == ReadinessState.READY


def test_pre_overlay_preserved_when_overlay_fires():
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_PERMITTED,
        zone_quality=ZoneQuality.ZONE_INVALID,
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
    ))
    assert out.pre_overlay_readiness_state == ReadinessState.READY
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_ZONE_INVALID


# ---------------------------------------------------------------------------
# Overlays through engine
# ---------------------------------------------------------------------------

def test_reset_pending_overlay_fires():
    out = evaluate(_inp(post_event_reset_incomplete=True))
    assert out.readiness_state == ReadinessState.RESET_PENDING
    assert out.readiness_cause == ReadinessCause.RDY_POST_EVENT_RESET
    assert out.overlay_applied is True
    assert out.overlay_reason == ReadinessCause.RDY_POST_EVENT_RESET


def test_zone_invalid_overlay_fires():
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        zone_quality=ZoneQuality.ZONE_INVALID,
        raw_trigger_state=TriggerState.CONFIRMED,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_ZONE_INVALID
    assert out.overlay_applied is True


def test_trigger_suspended_overlay_fires_when_zone_valid():
    out = evaluate(_inp(
        candidate_usability=UsabilityClass.ACTIVE_SUSPENDED,
        zone_quality=ZoneQuality.ZONE_VALID,
        raw_trigger_state=TriggerState.SUSPENDED,
        resolved_30m_profile=ThirtyMProfile.P1,
        directional_permission=DPStatus.DP_PERMITTED,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_TRIGGER_SUSPENDED
    assert out.overlay_applied is True


# ---------------------------------------------------------------------------
# Recovery exception through engine
# ---------------------------------------------------------------------------

def test_recovery_exception_fires_when_ratio_below_threshold():
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_RESTRICTED,
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        current_bar_close=2009.0,      # numerator = 9.0
        recovery_reference_level=2000.0,
        candidate_invalidation_boundary=1900.0,  # total = 100.0; ratio = 0.09 < 0.10
    ))
    assert out.readiness_state == ReadinessState.RESTRICTED_READY
    assert out.readiness_cause == ReadinessCause.RDY_RECOVERY_INCOMPLETE
    assert out.recovery_exception_applied is True
    assert out.overlay_applied is True


def test_recovery_base_overlay_fires_when_ratio_at_threshold():
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_RESTRICTED,
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        current_bar_close=2010.0,      # numerator = 10.0; ratio = 0.1000 (exact threshold)
        recovery_reference_level=2000.0,
        candidate_invalidation_boundary=1900.0,
    ))
    # Equality does not satisfy exception → base overlay fires
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.recovery_exception_applied is False


def test_recovery_base_overlay_downscales_ready_to_restricted_ready_on_exception():
    # Pre-overlay READY (DP_PERMITTED + CONFIRMED) → exception fires → RESTRICTED_READY
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_PERMITTED,
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        current_bar_close=2005.0,
        recovery_reference_level=2000.0,
        candidate_invalidation_boundary=1900.0,  # ratio = 0.05 < 0.10
    ))
    assert out.pre_overlay_readiness_state == ReadinessState.READY
    assert out.readiness_state == ReadinessState.RESTRICTED_READY
    assert out.recovery_exception_applied is True


# ---------------------------------------------------------------------------
# Zero-denominator / missing inputs → sanity failure
# ---------------------------------------------------------------------------

def test_zero_denominator_produces_sanity_failure():
    # recovery_reference_level == candidate_invalidation_boundary → denominator=0
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_RESTRICTED,
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        current_bar_close=2000.0,
        recovery_reference_level=1900.0,
        candidate_invalidation_boundary=1900.0,  # denominator = 0
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE
    assert out.overlay_applied is False


def test_none_recovery_reference_produces_sanity_failure():
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_RESTRICTED,
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        current_bar_close=2000.0,
        recovery_reference_level=None,
        candidate_invalidation_boundary=1900.0,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE


def test_none_invalidation_boundary_produces_sanity_failure():
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_RESTRICTED,
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        current_bar_close=2000.0,
        recovery_reference_level=2000.0,
        candidate_invalidation_boundary=None,
    ))
    assert out.readiness_state == ReadinessState.CONTEXT_BLOCKED
    assert out.readiness_cause == ReadinessCause.RDY_SANITY_UNDEFINED_PREDICATE


def test_missing_recovery_inputs_not_sanity_when_overlay4_not_eligible():
    # restricted_recovery_incomplete is False → ratio never computed; no sanity failure
    out = evaluate(_inp(
        raw_trigger_state=TriggerState.CONFIRMED,
        directional_permission=DPStatus.DP_PERMITTED,
        recovery_requirement_attached=False,
        current_bar_close=2000.0,
        recovery_reference_level=None,
        candidate_invalidation_boundary=None,
    ))
    # Should be READY (no recovery requirement active, no sanity failure)
    assert out.readiness_state == ReadinessState.READY
    assert out.readiness_cause == ReadinessCause.NONE
