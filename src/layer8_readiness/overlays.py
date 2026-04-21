from __future__ import annotations
from decimal import Decimal
from src.common.enums import (
    CandidateClass, ReadinessCause, ReadinessState, TriggerState, ZoneQuality,
)
from src.layer8_readiness.recovery import exception_condition_satisfied

_CANDIDATE_EXISTS = {CandidateClass.ACTIVE, CandidateClass.OBSERVATIONAL, CandidateClass.DORMANT}


def apply_overlays(
    pre_state: ReadinessState,
    pre_cause: ReadinessCause,
    candidate_class: CandidateClass,
    zone_quality: ZoneQuality,
    raw_trigger_state: TriggerState,
    post_event_reset_incomplete: bool,
    restricted_recovery_incomplete_active: bool,
    recovery_deficiency_ratio: Decimal | None,  # None = sanity failure
) -> tuple[ReadinessState, ReadinessCause, bool, ReadinessCause | None, bool]:
    """
    Returns: (final_state, final_cause, overlay_applied, overlay_reason, recovery_exception_applied)

    Overlay precedence (strict first-match):
    1. RDY_POST_EVENT_RESET
    2. RDY_ZONE_INVALID
    3. RDY_TRIGGER_SUSPENDED
    4. RDY_RECOVERY_INCOMPLETE
    """
    candidate_exists = candidate_class in _CANDIDATE_EXISTS

    # Overlay 1
    if post_event_reset_incomplete and candidate_exists:
        return (
            ReadinessState.RESET_PENDING,
            ReadinessCause.RDY_POST_EVENT_RESET,
            True,
            ReadinessCause.RDY_POST_EVENT_RESET,
            False,
        )

    # Overlay 2
    if candidate_exists and zone_quality == ZoneQuality.ZONE_INVALID:
        return (
            ReadinessState.CONTEXT_BLOCKED,
            ReadinessCause.RDY_ZONE_INVALID,
            True,
            ReadinessCause.RDY_ZONE_INVALID,
            False,
        )

    # Overlay 3
    if (
        candidate_exists
        and raw_trigger_state == TriggerState.SUSPENDED
        and zone_quality != ZoneQuality.ZONE_INVALID
    ):
        return (
            ReadinessState.CONTEXT_BLOCKED,
            ReadinessCause.RDY_TRIGGER_SUSPENDED,
            True,
            ReadinessCause.RDY_TRIGGER_SUSPENDED,
            False,
        )

    # Overlay 4
    if (
        candidate_exists
        and restricted_recovery_incomplete_active
        and pre_state in (ReadinessState.READY, ReadinessState.RESTRICTED_READY)
    ):
        # Check exception
        if (
            raw_trigger_state == TriggerState.CONFIRMED
            and recovery_deficiency_ratio is not None
            and exception_condition_satisfied(recovery_deficiency_ratio)
        ):
            return (
                ReadinessState.RESTRICTED_READY,
                ReadinessCause.RDY_RECOVERY_INCOMPLETE,
                True,
                ReadinessCause.RDY_RECOVERY_INCOMPLETE,
                True,
            )
        return (
            ReadinessState.CONTEXT_BLOCKED,
            ReadinessCause.RDY_RECOVERY_INCOMPLETE,
            True,
            ReadinessCause.RDY_RECOVERY_INCOMPLETE,
            False,
        )

    # No overlay
    return pre_state, pre_cause, False, None, False
