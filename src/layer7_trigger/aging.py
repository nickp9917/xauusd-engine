from __future__ import annotations

from decimal import Decimal

from src.common.enums import DegradationClass, TriggerDiagnosticReason, TriggerState

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TRIGGER_MAX_AGE:   Decimal = Decimal("3.0")
TRIGGER_AGE_RESET: Decimal = Decimal("0.0")

_INCREMENT: dict[DegradationClass, Decimal] = {
    DegradationClass.NONE:             Decimal("1.0"),
    DegradationClass.DEG_INTERMEDIATE: Decimal("1.5"),
    DegradationClass.DEG_MILD:         Decimal("2.0"),
    # DEG_SEVERE causes immediate invalidation upstream; accumulation never reached.
    DegradationClass.DEG_SEVERE:       Decimal("0.0"),
}


# ---------------------------------------------------------------------------
# Accumulation
# ---------------------------------------------------------------------------

def accumulate_age(
    prior_age: Decimal,
    degradation_class: DegradationClass,
) -> Decimal:
    """
    Advance trigger age by one bar under the given degradation class.

    Increments (no rounding applied during accumulation):
      NONE             → +1.0
      DEG_INTERMEDIATE → +1.5
      DEG_MILD         → +2.0
      DEG_SEVERE       → +0.0  (engine invalidates before this is called)
    """
    return prior_age + _INCREMENT[degradation_class]


# ---------------------------------------------------------------------------
# Expiry check
# ---------------------------------------------------------------------------

def is_aged_out(trigger_age: Decimal) -> bool:
    """
    True iff trigger_age >= TRIGGER_MAX_AGE (3.0).

    Caller must only invoke when trigger is Confirmed, not consumed,
    not invalidated, not suspended.
    """
    return trigger_age >= TRIGGER_MAX_AGE


def apply_expiry(
    trigger_age: Decimal,
) -> tuple[TriggerState, Decimal, TriggerDiagnosticReason | None]:
    """
    Evaluate expiry for a Confirmed trigger after age accumulation.

    Returns (new_state, new_age, diagnostic).

    Aged out → (AGED_OUT, 0.0, TRG_DECAY).
    Alive    → (CONFIRMED, trigger_age, None).
    """
    if is_aged_out(trigger_age):
        return TriggerState.AGED_OUT, TRIGGER_AGE_RESET, TriggerDiagnosticReason.TRG_DECAY
    return TriggerState.CONFIRMED, trigger_age, None
