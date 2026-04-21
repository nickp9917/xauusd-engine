from __future__ import annotations
from decimal import Decimal, ROUND_HALF_UP
from src.common.enums import DPStatus

RECOVERY_EXCEPTION_THRESHOLD = Decimal("0.1000")
_ROUNDING_PLACES = Decimal("0.0001")


def compute_restricted_recovery_incomplete_active(
    recovery_requirement_attached: bool,
    recovery_requirement_satisfied: bool,
    directional_permission: DPStatus,
) -> bool:
    return (
        recovery_requirement_attached
        and not recovery_requirement_satisfied
        and directional_permission == DPStatus.DP_RESTRICTED
    )


def compute_recovery_deficiency_ratio(
    current_bar_close: float,
    recovery_reference_level: float | None,
    candidate_invalidation_boundary: float | None,
) -> Decimal | None:
    """
    Returns None if inputs are missing or denominator is zero (sanity failure).
    Returns the rounded Decimal ratio otherwise.
    """
    if recovery_reference_level is None or candidate_invalidation_boundary is None:
        return None
    denominator = abs(recovery_reference_level - candidate_invalidation_boundary)
    if denominator == 0.0:
        return None
    numerator = abs(current_bar_close - recovery_reference_level)
    raw = Decimal(str(numerator)) / Decimal(str(denominator))
    return raw.quantize(_ROUNDING_PLACES, rounding=ROUND_HALF_UP)


def exception_condition_satisfied(
    ratio: Decimal,
) -> bool:
    """Strict less-than. Equality does not satisfy."""
    return ratio < RECOVERY_EXCEPTION_THRESHOLD
