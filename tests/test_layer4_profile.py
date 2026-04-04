import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import DirectionalContext, FPMode, StructuralState, ThirtyMProfile
from src.common.schemas import StructureOutput
from src.layer4_mtf.profile import resolve_30m_profile


# ---------------------------------------------------------------------------
# One test per profile key
# ---------------------------------------------------------------------------

def test_p1_trend_with_evaluated_direction():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P1


def test_p2_supportive_pullback_fp_inactive_primary():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P2


def test_p3_supportive_pullback_fp_active_modifier():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=True,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.MODIFIER) == ThirtyMProfile.P3


def test_p4_failed_pullback_primary():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P4


def test_p5_transition():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Transition,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P5


def test_p6_range():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Range,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P6


def test_p7_pullback_not_supportive():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P7


def test_p8_chop():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Chop,
        directional_context=DirectionalContext.Neutral,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P8


def test_p9a_trend_opposite_direction():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Trend,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P9A


def test_p9b_pullback_opposite_direction():
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P9B


# ---------------------------------------------------------------------------
# Resolution-order tests
# ---------------------------------------------------------------------------

def test_order_p8_overrides_all():
    # state=Chop with ctx=Bullish matching evaluated_direction — P8 fires before
    # any Trend/Pullback check is reached.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Chop,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=True,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.MODIFIER) == ThirtyMProfile.P8


def test_order_p5_overrides_p6():
    # P5 (Transition) precedes P6 (Range) in the ordered chain.
    # Transition must resolve to P5 and not fall through to P6.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Transition,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P5


def test_order_p4_overrides_p9a():
    # state=Failed_Pullback in PRIMARY with ctx=Bearish (opposite of evaluated_direction).
    # P4 is checked before P9A — must return P4, not P9A.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Failed_Pullback,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P4


def test_order_p9b_overrides_p7():
    # state=Pullback with ctx=opposite (Bearish vs Bullish evaluated_direction).
    # supportive_pb is False here, so P7 condition is also satisfied.
    # P9B is checked before P7 — must return P9B.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bearish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.PRIMARY) == ThirtyMProfile.P9B


def test_order_p3_vs_p2_fp_flag_true_modifier():
    # MODIFIER mode, fp_flag=True: supportive pullback with active FP → P3.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=True,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.MODIFIER) == ThirtyMProfile.P3


def test_order_p3_vs_p2_fp_flag_false_modifier():
    # MODIFIER mode, fp_flag=False: supportive pullback without active FP → P2.
    m30 = StructureOutput(
        bar_index=0,
        structural_state=StructuralState.Pullback,
        directional_context=DirectionalContext.Bullish,
        failed_pullback_modifier_flag=False,
    )
    assert resolve_30m_profile(m30, DirectionalContext.Bullish, FPMode.MODIFIER) == ThirtyMProfile.P2
