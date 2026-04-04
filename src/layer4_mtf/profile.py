from __future__ import annotations

from src.common.enums import DirectionalContext, FPMode, StructuralState, ThirtyMProfile
from src.common.schemas import StructureOutput


def is_fp_condition_active(m30: StructureOutput, fp_mode: FPMode) -> bool:
    if fp_mode == FPMode.PRIMARY:
        return m30.structural_state == StructuralState.Failed_Pullback
    return m30.failed_pullback_modifier_flag


def is_supportive_pullback_30m(
    m30: StructureOutput,
    evaluated_direction: DirectionalContext,
) -> bool:
    return (
        m30.structural_state == StructuralState.Pullback
        and m30.directional_context == evaluated_direction
    )


def resolve_30m_profile(
    m30: StructureOutput,
    evaluated_direction: DirectionalContext,
    fp_mode: FPMode,
) -> ThirtyMProfile:
    fp_active     = is_fp_condition_active(m30, fp_mode)
    supportive_pb = is_supportive_pullback_30m(m30, evaluated_direction)

    opposite = (
        DirectionalContext.Bearish
        if evaluated_direction == DirectionalContext.Bullish
        else DirectionalContext.Bullish
        if evaluated_direction == DirectionalContext.Bearish
        else DirectionalContext.Neutral
    )

    state = m30.structural_state
    ctx   = m30.directional_context

    # Ordered first-match: P8 -> P5 -> P6 -> P4 -> P9A -> P9B -> P1 -> P3 -> P2 -> P7
    if state == StructuralState.Chop:
        return ThirtyMProfile.P8

    if state == StructuralState.Transition:
        return ThirtyMProfile.P5

    if state == StructuralState.Range:
        return ThirtyMProfile.P6

    if state == StructuralState.Failed_Pullback and fp_mode == FPMode.PRIMARY:
        return ThirtyMProfile.P4

    if state == StructuralState.Trend and ctx == opposite:
        return ThirtyMProfile.P9A

    if state == StructuralState.Pullback and ctx == opposite:
        return ThirtyMProfile.P9B

    if state == StructuralState.Trend and ctx == evaluated_direction:
        return ThirtyMProfile.P1

    if state == StructuralState.Pullback and supportive_pb and fp_active:
        return ThirtyMProfile.P3

    if state == StructuralState.Pullback and supportive_pb and not fp_active:
        return ThirtyMProfile.P2

    if state == StructuralState.Pullback and not supportive_pb:
        return ThirtyMProfile.P7

    raise ValueError(
        f"Unresolvable 30M profile: state={state!r}, ctx={ctx!r}, "
        f"evaluated_direction={evaluated_direction!r}, fp_mode={fp_mode!r}"
    )
