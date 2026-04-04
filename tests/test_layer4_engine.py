import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import DirectionalContext, FPMode, MatrixResult, StructuralState, ThirtyMProfile
from src.common.schemas import MTFInput, MTFOutput, StructureOutput
from src.layer4_mtf.engine import evaluate


def _so(
    state: StructuralState,
    ctx: DirectionalContext = DirectionalContext.Neutral,
    fp_flag: bool = False,
    bar_index: int = 0,
) -> StructureOutput:
    return StructureOutput(
        bar_index=bar_index,
        structural_state=state,
        directional_context=ctx,
        failed_pullback_modifier_flag=fp_flag,
    )


# ---------------------------------------------------------------------------
# 1. Full MTFOutput schema completeness
# ---------------------------------------------------------------------------

def test_output_schema_all_fields_present_and_typed():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish, bar_index=42),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert isinstance(out, MTFOutput)
    assert isinstance(out.bar_index, int)
    assert isinstance(out.resolved_30m_profile, ThirtyMProfile)
    assert isinstance(out.four_hour_directionally_compatible, bool)
    assert isinstance(out.one_hour_directionally_compatible, bool)
    assert isinstance(out.supportive_pullback_30m, bool)
    assert isinstance(out.failed_pullback_condition_active, bool)
    assert isinstance(out.daily_4h_matrix_result, MatrixResult)
    assert isinstance(out.four_h_1h_matrix_result, MatrixResult)


def test_output_bar_index_taken_from_m30():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish, bar_index=0),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish, bar_index=0),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish, bar_index=0),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish, bar_index=99),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)
    assert out.bar_index == 99


# ---------------------------------------------------------------------------
# 2. Long-direction evaluation (Bullish)
# ---------------------------------------------------------------------------

def test_long_direction_all_aligned_bullish():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.resolved_30m_profile == ThirtyMProfile.P1
    assert out.four_hour_directionally_compatible is True
    assert out.one_hour_directionally_compatible is True
    assert out.supportive_pullback_30m is False
    assert out.failed_pullback_condition_active is False
    assert out.daily_4h_matrix_result == MatrixResult.PASS
    assert out.four_h_1h_matrix_result == MatrixResult.PASS


def test_long_direction_m30_supportive_pullback():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Pullback, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.resolved_30m_profile == ThirtyMProfile.P2
    assert out.supportive_pullback_30m is True
    assert out.failed_pullback_condition_active is False


# ---------------------------------------------------------------------------
# 3. Short-direction evaluation
# ---------------------------------------------------------------------------

def test_short_direction_same_snapshot_produces_different_output():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out_long  = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)
    out_short = evaluate(snap, DirectionalContext.Bearish, FPMode.PRIMARY)

    assert out_long.resolved_30m_profile  != out_short.resolved_30m_profile
    assert out_long.four_hour_directionally_compatible != out_short.four_hour_directionally_compatible
    assert out_long.one_hour_directionally_compatible  != out_short.one_hour_directionally_compatible


def test_short_direction_m30_trend_opposite_resolves_p9a():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bearish, FPMode.PRIMARY)

    assert out.resolved_30m_profile == ThirtyMProfile.P9A
    assert out.four_hour_directionally_compatible is False
    assert out.one_hour_directionally_compatible  is False
    assert out.supportive_pullback_30m is False


# ---------------------------------------------------------------------------
# 4. FP_MODE global behavior
# ---------------------------------------------------------------------------

def test_fp_mode_primary_pullback_with_flag_gives_p2():
    # In PRIMARY mode, fp flag is ignored; state=Pullback → fpa=False → P2
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Pullback, DirectionalContext.Bullish, fp_flag=True),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.failed_pullback_condition_active is False
    assert out.resolved_30m_profile == ThirtyMProfile.P2


def test_fp_mode_modifier_pullback_with_flag_gives_p3():
    # In MODIFIER mode, fp flag=True → fpa=True → supportive pullback → P3
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Pullback, DirectionalContext.Bullish, fp_flag=True),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.MODIFIER)

    assert out.failed_pullback_condition_active is True
    assert out.resolved_30m_profile == ThirtyMProfile.P3


def test_fp_mode_primary_failed_pullback_state_gives_p4():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Failed_Pullback, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.failed_pullback_condition_active is True
    assert out.resolved_30m_profile == ThirtyMProfile.P4


# ---------------------------------------------------------------------------
# 5. Bootstrap-state input handling
# ---------------------------------------------------------------------------

def test_bootstrap_all_transition_neutral_no_error():
    snap = MTFInput(
        daily=_so(StructuralState.Transition, DirectionalContext.Neutral),
        h4=_so(StructuralState.Transition, DirectionalContext.Neutral),
        h1=_so(StructuralState.Transition, DirectionalContext.Neutral),
        m30=_so(StructuralState.Transition, DirectionalContext.Neutral),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert isinstance(out, MTFOutput)
    assert out.resolved_30m_profile == ThirtyMProfile.P5
    assert out.four_hour_directionally_compatible is False
    assert out.one_hour_directionally_compatible  is False
    assert out.supportive_pullback_30m is False
    assert out.failed_pullback_condition_active is False
    assert out.daily_4h_matrix_result == MatrixResult.PASS
    assert out.four_h_1h_matrix_result == MatrixResult.PASS


# ---------------------------------------------------------------------------
# 6. Matrix integration
# ---------------------------------------------------------------------------

def test_matrix_daily_chop_produces_conflict():
    snap = MTFInput(
        daily=_so(StructuralState.Chop, DirectionalContext.Neutral),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.daily_4h_matrix_result == MatrixResult.CONFLICT


def test_matrix_4h_pullback_1h_fp_active_produces_conflict():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Pullback, DirectionalContext.Bullish),
        h1=_so(StructuralState.Failed_Pullback, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.four_h_1h_matrix_result == MatrixResult.CONFLICT


def test_matrix_opposing_daily_h4_directions_produces_conflict():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bearish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.daily_4h_matrix_result == MatrixResult.CONFLICT


def test_matrix_daily_range_passes():
    snap = MTFInput(
        daily=_so(StructuralState.Range, DirectionalContext.Neutral),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Trend, DirectionalContext.Bullish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.daily_4h_matrix_result == MatrixResult.PASS


# ---------------------------------------------------------------------------
# 7. Profile integration
# ---------------------------------------------------------------------------

def test_profile_m30_chop_resolves_p8():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Chop, DirectionalContext.Neutral),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.resolved_30m_profile == ThirtyMProfile.P8


def test_profile_m30_range_resolves_p6():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Range, DirectionalContext.Neutral),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.resolved_30m_profile == ThirtyMProfile.P6


def test_profile_m30_pullback_opposite_resolves_p9b():
    snap = MTFInput(
        daily=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h4=_so(StructuralState.Trend, DirectionalContext.Bullish),
        h1=_so(StructuralState.Trend, DirectionalContext.Bullish),
        m30=_so(StructuralState.Pullback, DirectionalContext.Bearish),
    )
    out = evaluate(snap, DirectionalContext.Bullish, FPMode.PRIMARY)

    assert out.resolved_30m_profile == ThirtyMProfile.P9B
