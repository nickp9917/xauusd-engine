import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import DirectionalContext, FPMode, MatrixResult, StructuralState
from src.common.schemas import StructureOutput
from src.layer4_mtf.predicates import (
    daily_4h_matrix_result,
    failed_pullback_condition_active,
    four_h_1h_matrix_result,
    four_hour_directionally_compatible,
    one_hour_directionally_compatible,
    supportive_pullback_30m,
)


# ---------------------------------------------------------------------------
# failed_pullback_condition_active
# ---------------------------------------------------------------------------

def test_fpa_primary_failed_pullback_true():
    output = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert failed_pullback_condition_active(output, FPMode.PRIMARY) is True


def test_fpa_primary_non_failed_pullback_false():
    output = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert failed_pullback_condition_active(output, FPMode.PRIMARY) is False


def test_fpa_modifier_flag_true():
    output = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=True,
    )
    assert failed_pullback_condition_active(output, FPMode.MODIFIER) is True


def test_fpa_modifier_flag_false():
    output = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert failed_pullback_condition_active(output, FPMode.MODIFIER) is False


# ---------------------------------------------------------------------------
# supportive_pullback_30m
# ---------------------------------------------------------------------------

def test_supportive_pb_pullback_evaluated_direction_true():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is True


def test_supportive_pb_pullback_opposite_direction_false():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is False


def test_supportive_pb_trend_false():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is False


def test_supportive_pb_transition_false():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Transition,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is False


def test_supportive_pb_range_false():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Range,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is False


def test_supportive_pb_chop_false():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Chop,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is False


def test_supportive_pb_true_while_fp_active_modifier():
    # In MODIFIER mode, fp_flag can be True while state = Pullback.
    # supportive_pullback_30m must still be True — the FP flag does not suppress it.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=True,
    )
    assert supportive_pullback_30m(m30, DirectionalContext.Bullish) is True


# ---------------------------------------------------------------------------
# four_hour_directionally_compatible
# ---------------------------------------------------------------------------

def test_4h_compat_trend_evaluated_direction_true():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_hour_directionally_compatible(h4, DirectionalContext.Bullish) is True


def test_4h_compat_pullback_evaluated_direction_true():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_hour_directionally_compatible(h4, DirectionalContext.Bullish) is True


def test_4h_compat_trend_opposite_direction_false():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert four_hour_directionally_compatible(h4, DirectionalContext.Bullish) is False


def test_4h_compat_transition_false():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Transition,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert four_hour_directionally_compatible(h4, DirectionalContext.Bullish) is False


def test_4h_compat_range_false():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Range,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert four_hour_directionally_compatible(h4, DirectionalContext.Bullish) is False


def test_4h_compat_chop_false():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Chop,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert four_hour_directionally_compatible(h4, DirectionalContext.Bullish) is False


# ---------------------------------------------------------------------------
# one_hour_directionally_compatible
# ---------------------------------------------------------------------------

def test_1h_compat_transition_false():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Transition,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is False


def test_1h_compat_range_false():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Range,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is False


def test_1h_compat_chop_false():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Chop,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is False


def test_1h_compat_trend_evaluated_direction_true():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is True


def test_1h_compat_pullback_evaluated_direction_true():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is True


def test_1h_compat_fp_active_primary_evaluated_direction_true():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is True


def test_1h_compat_fp_active_modifier_evaluated_direction_true():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=True,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.MODIFIER) is True


def test_1h_compat_trend_opposite_direction_false():
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert one_hour_directionally_compatible(h1, DirectionalContext.Bullish, FPMode.PRIMARY) is False


# ---------------------------------------------------------------------------
# daily_4h_matrix_result
# ---------------------------------------------------------------------------

def test_daily_4h_pass_same_direction_bullish():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.PASS


def test_daily_4h_pass_same_direction_bearish():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.PASS


def test_daily_4h_pass_daily_neutral_h4_bullish():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.PASS


def test_daily_4h_conflict_opposite_direction_trend():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.CONFLICT


def test_daily_4h_conflict_opposite_direction_pullback():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.CONFLICT


def test_daily_4h_conflict_opposite_direction_failed_pullback():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.CONFLICT


def test_daily_4h_conflict_daily_chop():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Chop,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.CONFLICT


def test_daily_4h_pass_daily_transition():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Transition,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.PASS


def test_daily_4h_pass_daily_range():
    daily = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Range,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert daily_4h_matrix_result(daily, h4) == MatrixResult.PASS


# ---------------------------------------------------------------------------
# four_h_1h_matrix_result
# ---------------------------------------------------------------------------

def test_4h_1h_pass_trend_trend():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_h_1h_matrix_result(h4, h1) == MatrixResult.PASS


def test_4h_1h_pass_trend_pullback():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_h_1h_matrix_result(h4, h1) == MatrixResult.PASS


def test_4h_1h_pass_trend_fp_active_primary():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_h_1h_matrix_result(h4, h1) == MatrixResult.PASS


def test_4h_1h_pass_pullback_trend():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_h_1h_matrix_result(h4, h1) == MatrixResult.PASS


def test_4h_1h_pass_pullback_pullback():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_h_1h_matrix_result(h4, h1) == MatrixResult.PASS


def test_4h_1h_conflict_pullback_fp_active_primary():
    h4 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    h1 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert four_h_1h_matrix_result(h4, h1) == MatrixResult.CONFLICT
