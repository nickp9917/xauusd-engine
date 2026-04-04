from __future__ import annotations

from src.common.enums import DirectionalContext, FPMode
from src.common.schemas import MTFInput, MTFOutput
from src.layer4_mtf.predicates import (
    daily_4h_matrix_result,
    failed_pullback_condition_active,
    four_h_1h_matrix_result,
    four_hour_directionally_compatible,
    one_hour_directionally_compatible,
    supportive_pullback_30m,
)
from src.layer4_mtf.profile import resolve_30m_profile


def evaluate(
    snapshot: MTFInput,
    evaluated_direction: DirectionalContext,
    fp_mode: FPMode,
) -> MTFOutput:
    return MTFOutput(
        bar_index=snapshot.m30.bar_index,
        resolved_30m_profile=resolve_30m_profile(
            snapshot.m30, evaluated_direction, fp_mode
        ),
        four_hour_directionally_compatible=four_hour_directionally_compatible(
            snapshot.h4, evaluated_direction
        ),
        one_hour_directionally_compatible=one_hour_directionally_compatible(
            snapshot.h1, evaluated_direction, fp_mode
        ),
        supportive_pullback_30m=supportive_pullback_30m(
            snapshot.m30, evaluated_direction
        ),
        failed_pullback_condition_active=failed_pullback_condition_active(
            snapshot.m30, fp_mode
        ),
        daily_4h_matrix_result=daily_4h_matrix_result(
            snapshot.daily, snapshot.h4
        ),
        four_h_1h_matrix_result=four_h_1h_matrix_result(
            snapshot.h4, snapshot.h1
        ),
    )
