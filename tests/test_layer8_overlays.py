import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from src.common.enums import (
    CandidateClass, ReadinessCause, ReadinessState, TriggerState, ZoneQuality,
)
from src.layer8_readiness.overlays import apply_overlays


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _apply(
    pre_state: ReadinessState = ReadinessState.READY,
    pre_cause: ReadinessCause = ReadinessCause.NONE,
    candidate_class: CandidateClass = CandidateClass.ACTIVE,
    zone_quality: ZoneQuality = ZoneQuality.ZONE_VALID,
    raw_trigger_state: TriggerState = TriggerState.CONFIRMED,
    post_event_reset_incomplete: bool = False,
    restricted_recovery_incomplete_active: bool = False,
    recovery_deficiency_ratio: Decimal | None = None,
):
    return apply_overlays(
        pre_state=pre_state,
        pre_cause=pre_cause,
        candidate_class=candidate_class,
        zone_quality=zone_quality,
        raw_trigger_state=raw_trigger_state,
        post_event_reset_incomplete=post_event_reset_incomplete,
        restricted_recovery_incomplete_active=restricted_recovery_incomplete_active,
        recovery_deficiency_ratio=recovery_deficiency_ratio,
    )


# ---------------------------------------------------------------------------
# No overlay path
# ---------------------------------------------------------------------------

def test_no_overlay_returns_pre_overlay_state():
    state, cause, applied, reason, exc = _apply()
    assert state == ReadinessState.READY
    assert cause == ReadinessCause.NONE
    assert applied is False
    assert reason is None
    assert exc is False


def test_no_overlay_trigger_pending_passthrough():
    state, cause, applied, reason, exc = _apply(
        pre_state=ReadinessState.TRIGGER_PENDING,
        pre_cause=ReadinessCause.RDY_TRIGGER_PENDING,
    )
    assert state == ReadinessState.TRIGGER_PENDING
    assert applied is False


# ---------------------------------------------------------------------------
# Overlay 1 — RDY_POST_EVENT_RESET
# ---------------------------------------------------------------------------

def test_overlay1_fires_when_reset_incomplete_and_candidate_exists():
    state, cause, applied, reason, exc = _apply(post_event_reset_incomplete=True)
    assert state == ReadinessState.RESET_PENDING
    assert cause == ReadinessCause.RDY_POST_EVENT_RESET
    assert applied is True
    assert reason == ReadinessCause.RDY_POST_EVENT_RESET
    assert exc is False


def test_overlay1_does_not_fire_when_candidate_none():
    state, cause, applied, _, _ = _apply(
        post_event_reset_incomplete=True,
        candidate_class=CandidateClass.NONE,
    )
    assert applied is False
    assert state == ReadinessState.READY


def test_overlay1_overrides_any_pre_state():
    for pre in (ReadinessState.READY, ReadinessState.TRIGGER_PENDING, ReadinessState.CONTEXT_BLOCKED, ReadinessState.SETUP_DEVELOPING):
        state, _, applied, _, _ = _apply(
            pre_state=pre,
            post_event_reset_incomplete=True,
        )
        assert state == ReadinessState.RESET_PENDING
        assert applied is True


def test_overlay1_fires_for_observational_candidate():
    state, _, applied, _, _ = _apply(
        candidate_class=CandidateClass.OBSERVATIONAL,
        post_event_reset_incomplete=True,
    )
    assert state == ReadinessState.RESET_PENDING
    assert applied is True


# ---------------------------------------------------------------------------
# Overlay 2 — RDY_ZONE_INVALID
# ---------------------------------------------------------------------------

def test_overlay2_fires_when_zone_invalid():
    state, cause, applied, reason, exc = _apply(zone_quality=ZoneQuality.ZONE_INVALID)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_ZONE_INVALID
    assert applied is True
    assert reason == ReadinessCause.RDY_ZONE_INVALID
    assert exc is False


def test_overlay2_does_not_fire_when_candidate_none():
    state, _, applied, _, _ = _apply(
        candidate_class=CandidateClass.NONE,
        zone_quality=ZoneQuality.ZONE_INVALID,
    )
    assert applied is False


def test_overlay1_takes_priority_over_overlay2():
    # Both reset incomplete AND zone invalid — overlay 1 wins
    state, cause, _, reason, _ = _apply(
        post_event_reset_incomplete=True,
        zone_quality=ZoneQuality.ZONE_INVALID,
    )
    assert state == ReadinessState.RESET_PENDING
    assert cause == ReadinessCause.RDY_POST_EVENT_RESET
    assert reason == ReadinessCause.RDY_POST_EVENT_RESET


# ---------------------------------------------------------------------------
# Overlay 3 — RDY_TRIGGER_SUSPENDED
# ---------------------------------------------------------------------------

def test_overlay3_fires_when_suspended_and_zone_valid():
    state, cause, applied, reason, exc = _apply(
        raw_trigger_state=TriggerState.SUSPENDED,
        zone_quality=ZoneQuality.ZONE_VALID,
    )
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_TRIGGER_SUSPENDED
    assert applied is True
    assert reason == ReadinessCause.RDY_TRIGGER_SUSPENDED
    assert exc is False


def test_overlay3_does_not_fire_when_zone_invalid():
    # zone invalid → overlay 2 fires first; overlay 3 not reached
    state, cause, _, reason, _ = _apply(
        raw_trigger_state=TriggerState.SUSPENDED,
        zone_quality=ZoneQuality.ZONE_INVALID,
    )
    assert cause == ReadinessCause.RDY_ZONE_INVALID
    assert reason == ReadinessCause.RDY_ZONE_INVALID


def test_overlay3_does_not_fire_when_candidate_none():
    state, _, applied, _, _ = _apply(
        candidate_class=CandidateClass.NONE,
        raw_trigger_state=TriggerState.SUSPENDED,
    )
    assert applied is False


def test_overlay3_does_not_fire_when_trigger_not_suspended():
    state, _, applied, _, _ = _apply(raw_trigger_state=TriggerState.CONFIRMED)
    assert applied is False


def test_overlay2_takes_priority_over_overlay3():
    # zone invalid AND trigger suspended — overlay 2 wins
    state, cause, _, _, _ = _apply(
        raw_trigger_state=TriggerState.SUSPENDED,
        zone_quality=ZoneQuality.ZONE_INVALID,
    )
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_ZONE_INVALID


# ---------------------------------------------------------------------------
# Overlay 4 — RDY_RECOVERY_INCOMPLETE (base)
# ---------------------------------------------------------------------------

def test_overlay4_base_fires_when_eligible_and_no_exception():
    state, cause, applied, reason, exc = _apply(
        pre_state=ReadinessState.READY,
        restricted_recovery_incomplete_active=True,
        raw_trigger_state=TriggerState.CONFIRMED,
        recovery_deficiency_ratio=Decimal("0.5000"),  # above threshold
    )
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_RECOVERY_INCOMPLETE
    assert applied is True
    assert reason == ReadinessCause.RDY_RECOVERY_INCOMPLETE
    assert exc is False


def test_overlay4_base_fires_on_restricted_ready_pre_state():
    state, cause, applied, _, exc = _apply(
        pre_state=ReadinessState.RESTRICTED_READY,
        restricted_recovery_incomplete_active=True,
        raw_trigger_state=TriggerState.CONFIRMED,
        recovery_deficiency_ratio=Decimal("0.5000"),
    )
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert exc is False


def test_overlay4_does_not_fire_when_pre_state_trigger_pending():
    state, _, applied, _, _ = _apply(
        pre_state=ReadinessState.TRIGGER_PENDING,
        pre_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        restricted_recovery_incomplete_active=True,
        recovery_deficiency_ratio=Decimal("0.5000"),
    )
    assert applied is False
    assert state == ReadinessState.TRIGGER_PENDING


def test_overlay4_does_not_fire_when_not_restricted_recovery():
    state, _, applied, _, _ = _apply(
        pre_state=ReadinessState.READY,
        restricted_recovery_incomplete_active=False,
    )
    assert applied is False


# ---------------------------------------------------------------------------
# Overlay 4 — RDY_RECOVERY_INCOMPLETE (exception path)
# ---------------------------------------------------------------------------

def test_overlay4_exception_fires_when_ratio_below_threshold():
    state, cause, applied, reason, exc = _apply(
        pre_state=ReadinessState.READY,
        restricted_recovery_incomplete_active=True,
        raw_trigger_state=TriggerState.CONFIRMED,
        recovery_deficiency_ratio=Decimal("0.0999"),  # below 0.1000
    )
    assert state == ReadinessState.RESTRICTED_READY
    assert cause == ReadinessCause.RDY_RECOVERY_INCOMPLETE
    assert applied is True
    assert exc is True


def test_overlay4_exception_not_satisfied_at_threshold():
    # Equality does not satisfy — base fires instead
    state, _, _, _, exc = _apply(
        pre_state=ReadinessState.READY,
        restricted_recovery_incomplete_active=True,
        raw_trigger_state=TriggerState.CONFIRMED,
        recovery_deficiency_ratio=Decimal("0.1000"),
    )
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert exc is False


def test_overlay4_exception_requires_trigger_confirmed():
    # NO_TRIGGER → exception cannot fire even with low ratio
    state, _, _, _, exc = _apply(
        pre_state=ReadinessState.READY,
        restricted_recovery_incomplete_active=True,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        recovery_deficiency_ratio=Decimal("0.0500"),
    )
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert exc is False


def test_overlay4_exception_downscales_ready_to_restricted_ready():
    # Pre-overlay was READY; exception fires → RESTRICTED_READY (not READY)
    state, _, _, _, exc = _apply(
        pre_state=ReadinessState.READY,
        restricted_recovery_incomplete_active=True,
        raw_trigger_state=TriggerState.CONFIRMED,
        recovery_deficiency_ratio=Decimal("0.0000"),
    )
    assert state == ReadinessState.RESTRICTED_READY
    assert exc is True


def test_overlay1_takes_priority_over_overlay4():
    # Reset incomplete + recovery overlay eligible — overlay 1 wins
    state, cause, _, _, _ = _apply(
        pre_state=ReadinessState.READY,
        post_event_reset_incomplete=True,
        restricted_recovery_incomplete_active=True,
        recovery_deficiency_ratio=Decimal("0.5000"),
    )
    assert state == ReadinessState.RESET_PENDING
    assert cause == ReadinessCause.RDY_POST_EVENT_RESET
