from __future__ import annotations

from src.common.enums import DirectionalContext, FPMode, MatrixResult, StructuralState
from src.common.schemas import StructureOutput

_BLOCKING_STATES = frozenset({
    StructuralState.Transition,
    StructuralState.Range,
    StructuralState.Chop,
})


def failed_pullback_condition_active(
    output: StructureOutput,
    fp_mode: FPMode,
) -> bool:
    if fp_mode == FPMode.PRIMARY:
        return output.structural_state == StructuralState.Failed_Pullback
    return output.failed_pullback_modifier_flag


def supportive_pullback_30m(
    m30: StructureOutput,
    evaluated_direction: DirectionalContext,
) -> bool:
    return (
        m30.structural_state == StructuralState.Pullback
        and m30.directional_context == evaluated_direction
    )


def four_hour_directionally_compatible(
    h4: StructureOutput,
    evaluated_direction: DirectionalContext,
) -> bool:
    return (
        h4.structural_state in (StructuralState.Trend, StructuralState.Pullback)
        and h4.directional_context == evaluated_direction
    )


def one_hour_directionally_compatible(
    h1: StructureOutput,
    evaluated_direction: DirectionalContext,
    fp_mode: FPMode,
) -> bool:
    if h1.structural_state in _BLOCKING_STATES:
        return False

    h1_fp_active = failed_pullback_condition_active(h1, fp_mode)

    return (
        (h1.structural_state == StructuralState.Trend    and h1.directional_context == evaluated_direction)
        or (h1.structural_state == StructuralState.Pullback and h1.directional_context == evaluated_direction)
        or (h1_fp_active                                      and h1.directional_context == evaluated_direction)
    )


def daily_4h_matrix_result(
    daily: StructureOutput,
    h4: StructureOutput,
) -> MatrixResult:
    if daily.structural_state == StructuralState.Chop:
        return MatrixResult.CONFLICT
    d = daily.directional_context
    f = h4.directional_context
    if (
        (d == DirectionalContext.Bullish and f == DirectionalContext.Bearish)
        or (d == DirectionalContext.Bearish and f == DirectionalContext.Bullish)
    ):
        return MatrixResult.CONFLICT
    return MatrixResult.PASS


def four_h_1h_matrix_result(
    h4: StructureOutput,
    h1: StructureOutput,
) -> MatrixResult:
    if (
        h4.structural_state == StructuralState.Pullback
        and (
            h1.structural_state == StructuralState.Failed_Pullback
            or h1.failed_pullback_modifier_flag
        )
    ):
        return MatrixResult.CONFLICT
    f = h4.directional_context
    o = h1.directional_context
    if (
        (f == DirectionalContext.Bullish and o == DirectionalContext.Bearish)
        or (f == DirectionalContext.Bearish and o == DirectionalContext.Bullish)
    ):
        return MatrixResult.CONFLICT
    return MatrixResult.PASS
