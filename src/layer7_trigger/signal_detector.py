from __future__ import annotations

from src.common.enums import (
    Direction,
    DirectionalContext,
    RawTriggerSignal,
    StructuralState,
)
from src.common.schemas import Layer7Input


def _is_bullish_confirming(
    structural_state: StructuralState,
    directional_context: DirectionalContext,
    fp_permitted: bool,
) -> bool:
    if directional_context != DirectionalContext.Bullish:
        return False
    if structural_state == StructuralState.Trend:
        return True
    if structural_state == StructuralState.Pullback:
        return True
    if structural_state == StructuralState.Failed_Pullback and fp_permitted:
        return True
    return False


def _is_bearish_confirming(
    structural_state: StructuralState,
    directional_context: DirectionalContext,
    fp_permitted: bool,
) -> bool:
    if directional_context != DirectionalContext.Bearish:
        return False
    if structural_state == StructuralState.Trend:
        return True
    if structural_state == StructuralState.Pullback:
        return True
    if structural_state == StructuralState.Failed_Pullback and fp_permitted:
        return True
    return False


def detect_raw_trigger_signal(inp: Layer7Input) -> RawTriggerSignal:
    """
    Detect the raw 5M trigger signal for the current bar.

    A shift is detected when the current bar enters a directionally confirming
    structural state that the prior bar did not occupy.  Formation-only:
    no same-bar death, suspension, invalidation, decay, or consumption checks
    are performed here — those are resolved downstream in trigger state resolution.
    """
    fp_permitted = inp.five_minute_failed_pullback_trigger_permitted

    current_bullish = _is_bullish_confirming(
        inp.five_minute_structural_state_current,
        inp.five_minute_directional_context_current,
        fp_permitted,
    )
    prior_bullish = _is_bullish_confirming(
        inp.five_minute_structural_state_prior,
        inp.five_minute_directional_context_prior,
        fp_permitted,
    )

    current_bearish = _is_bearish_confirming(
        inp.five_minute_structural_state_current,
        inp.five_minute_directional_context_current,
        fp_permitted,
    )
    prior_bearish = _is_bearish_confirming(
        inp.five_minute_structural_state_prior,
        inp.five_minute_directional_context_prior,
        fp_permitted,
    )

    if inp.direction == Direction.LONG:
        if current_bullish and not prior_bullish:
            return RawTriggerSignal.RAW_TRIGGER_BULLISH_SHIFT
        return RawTriggerSignal.RAW_TRIGGER_NONE

    # Direction.SHORT
    if current_bearish and not prior_bearish:
        return RawTriggerSignal.RAW_TRIGGER_BEARISH_SHIFT
    return RawTriggerSignal.RAW_TRIGGER_NONE
