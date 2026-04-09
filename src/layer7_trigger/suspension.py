from __future__ import annotations

from decimal import Decimal

from src.common.enums import (
    CandidateClass,
    TriggerDiagnosticReason,
    TriggerState,
    ZoneState,
)
from src.layer7_trigger.aging import TRIGGER_AGE_RESET


# ---------------------------------------------------------------------------
# Suspension resolution
# ---------------------------------------------------------------------------

def resolve_suspension(
    active_class_eligible: bool,
    candidate_class: CandidateClass,
    current_zone_state: ZoneState,
    prior_zone_state: ZoneState,
) -> tuple[TriggerState, Decimal, TriggerDiagnosticReason | None]:
    """
    Resolve a currently-suspended trigger.

    Called only when the carry-forward trigger state is SUSPENDED.

    Invariant: suspended triggers never resume directly.
    Re-triggering always requires fresh confirmation.

    Case A — Structural integrity preserved:
      All of the following must be true:
        - zone transitions from ZONE_INVALID → ZONE_STRONG or ZONE_DEGRADED
        - candidate_class = Active
        - active_class_eligible = True
      Result: trigger resets to No Trigger (age 0.0); fresh confirmation required.
              diagnostic = None (clean reset, not an invalidation).

    Case B — Structural degradation:
      active_class_eligible = False
      Result: trigger permanently invalidated → No Trigger; age 0.0.
              diagnostic = TRG_INVALIDATE.

    If neither Case A nor Case B applies on this bar, the trigger remains
    SUSPENDED (no state mutation).

    The same logic applies regardless of whether the original suspension source
    was ZONE_INVALID or TRIGGER_ENGINE_MODE_UNUSABLE.

    Returns (new_trigger_state, new_trigger_age, diagnostic_reason).
    """
    # Case B — structural degradation takes priority
    if not active_class_eligible:
        return (
            TriggerState.NO_TRIGGER,
            TRIGGER_AGE_RESET,
            TriggerDiagnosticReason.TRG_INVALIDATE,
        )

    # Case A — structural integrity preserved
    zone_cleared = (
        prior_zone_state == ZoneState.ZONE_INVALID
        and current_zone_state in (ZoneState.ZONE_STRONG, ZoneState.ZONE_DEGRADED)
    )
    if zone_cleared and candidate_class == CandidateClass.ACTIVE:
        return (
            TriggerState.NO_TRIGGER,
            TRIGGER_AGE_RESET,
            None,
        )

    # Neither case applies — suspension persists
    return (
        TriggerState.SUSPENDED,
        TRIGGER_AGE_RESET,
        None,
    )
