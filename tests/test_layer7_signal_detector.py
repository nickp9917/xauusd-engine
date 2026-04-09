import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import (
    CandidateClass, Direction, DirectionalContext, RawTriggerSignal,
    StructuralState, UsabilityClass, ZoneState,
)
from src.common.schemas import Layer7Input, Layer7TriggerState
from src.layer7_trigger.signal_detector import detect_raw_trigger_signal


def _inp(
    direction: Direction = Direction.LONG,
    ss_current: StructuralState = StructuralState.Range,
    dc_current: DirectionalContext = DirectionalContext.Neutral,
    ss_prior: StructuralState = StructuralState.Range,
    dc_prior: DirectionalContext = DirectionalContext.Neutral,
    fp_permitted: bool = False,
) -> Layer7Input:
    return Layer7Input(
        bar_index=0,
        direction=direction,
        candidate_class=CandidateClass.ACTIVE,
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        active_class_eligible=True,
        higher_structure_support_intact=True,
        four_hour_directionally_compatible=True,
        one_hour_directionally_compatible=True,
        zone_state=ZoneState.ZONE_STRONG,
        five_minute_structural_state_current=ss_current,
        five_minute_structural_state_prior=ss_prior,
        five_minute_directional_context_current=dc_current,
        five_minute_directional_context_prior=dc_prior,
        five_minute_failed_pullback_trigger_permitted=fp_permitted,
        explicit_candidate_invalidation_active=False,
        execution_consumed_trigger=False,
        prior_trigger_state=Layer7TriggerState(),
    )


# ---------------------------------------------------------------------------
# LONG direction — bullish shift
# ---------------------------------------------------------------------------

def test_long_trend_bullish_from_non_confirming_prior():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_BULLISH_SHIFT


def test_long_pullback_bullish_from_non_confirming_prior():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Pullback,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Chop,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_BULLISH_SHIFT


def test_long_fp_permitted_from_non_confirming_prior():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Failed_Pullback,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
        fp_permitted=True,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_BULLISH_SHIFT


def test_long_fp_not_permitted_returns_none():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Failed_Pullback,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
        fp_permitted=False,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


def test_long_no_shift_when_prior_already_bullish_trend():
    # Both bars confirming — no new shift
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Trend,
        dc_prior=DirectionalContext.Bullish,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


def test_long_no_shift_when_prior_already_bullish_pullback():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Pullback,
        dc_prior=DirectionalContext.Bullish,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


def test_long_bearish_structural_state_is_none():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


def test_long_current_not_confirming_returns_none():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Transition,
        dc_current=DirectionalContext.Neutral,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


# ---------------------------------------------------------------------------
# SHORT direction — bearish shift
# ---------------------------------------------------------------------------

def test_short_trend_bearish_from_non_confirming_prior():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.SHORT,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_BEARISH_SHIFT


def test_short_pullback_bearish_from_non_confirming_prior():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.SHORT,
        ss_current=StructuralState.Pullback,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Chop,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_BEARISH_SHIFT


def test_short_fp_permitted_bearish_from_non_confirming_prior():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.SHORT,
        ss_current=StructuralState.Failed_Pullback,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
        fp_permitted=True,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_BEARISH_SHIFT


def test_short_no_shift_when_prior_already_bearish():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.SHORT,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Trend,
        dc_prior=DirectionalContext.Bearish,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


def test_short_bullish_structural_state_is_none():
    # Bullish shift is not trigger-relevant for SHORT pass
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.SHORT,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig == RawTriggerSignal.RAW_TRIGGER_NONE


# ---------------------------------------------------------------------------
# Direction scoping — cross-direction isolation
# ---------------------------------------------------------------------------

def test_long_direction_never_emits_bearish_shift():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.LONG,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bearish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig != RawTriggerSignal.RAW_TRIGGER_BEARISH_SHIFT


def test_short_direction_never_emits_bullish_shift():
    sig = detect_raw_trigger_signal(_inp(
        direction=Direction.SHORT,
        ss_current=StructuralState.Trend,
        dc_current=DirectionalContext.Bullish,
        ss_prior=StructuralState.Range,
        dc_prior=DirectionalContext.Neutral,
    ))
    assert sig != RawTriggerSignal.RAW_TRIGGER_BULLISH_SHIFT
