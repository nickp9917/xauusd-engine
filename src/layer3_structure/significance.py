import pandas as pd
from src.common.enums import FractalPivotType
from src.common.schemas import FractalPivot
from src.layer3_structure.atr import calculate_atr


def filter_significant_pivots(
    df: pd.DataFrame,
    pivots: list[FractalPivot],
    sig_mult: float,
    atr_period: int = 14,
    fixed_threshold: float = 0.0,
) -> list[FractalPivot]:
    """
    Evaluate each confirmed fractal pivot for significance and return new
    FractalPivot objects with is_significant set correctly.

    Significance rule (spec section 1)
    ------------------------------------
    A confirmed pivot P is SIGNIFICANT if and only if:

        distance(P, prior_opposite_significant_pivot) >= max(SIG_MULT * ATR_at_P,
                                                             fixed_threshold)

    Where:
        - SIG_MULT is the frozen constant passed as sig_mult.
        - "prior opposite significant pivot" means the most recent already-
          confirmed-significant pivot whose type is OPPOSITE to P's type.
        - distance = abs(P.price - prior_opposite_significant_pivot.price)
        - ATR_at_P is the ATR value at the DataFrame row corresponding to
          P.pivot_index. If ATR is NaN at that index (insufficient history),
          the ATR component is treated as 0.0 — only fixed_threshold applies.
          Per spec: if ATR is unavailable, fixed thresholds per timeframe must
          be predeclared and frozen before testing.

    BOOTSTRAP GUARD:
        The rule requires a prior opposite significant pivot to exist before any
        pivot can be evaluated. No bootstrap rule is defined in the spec for
        seeding the first significant pivot. This function raises
        NotImplementedError if a pivot is encountered with no prior opposite
        significant pivot. This is a deliberate hard guard, not a silent fallback.

    Evaluation order
    ----------------
    Pivots are evaluated strictly in ascending pivot_index order.

    No mutation
    -----------
    Input FractalPivot objects are never mutated. New FractalPivot instances
    are returned via model_copy(update=...).

    Parameters
    ----------
    df              : The same OHLCV DataFrame used to detect pivots.
                      Must have 'high', 'low', 'close' columns.
    pivots          : list[FractalPivot] ordered ascending by pivot_index.
    sig_mult        : SIG_MULT frozen constant — ATR multiple for significance.
    atr_period      : ATR calculation period (default 14 = ATR_LENGTH constant).
    fixed_threshold : Minimum absolute price distance fallback (default 0.0).
                      Used when ATR is NaN; should be predeclared per timeframe
                      if the early-bar path is expected to be reached.

    Returns
    -------
    list[FractalPivot] — same length and order as input, with is_significant set.
    New objects; inputs are unchanged.

    Raises
    ------
    ValueError          : if df is missing required columns or atr_period < 1.
    NotImplementedError : if a pivot has no prior opposite significant pivot
                          (bootstrap rule not defined in spec).
    """
    if not pivots:
        return []

    atr_series: pd.Series = calculate_atr(df, period=atr_period)

    last_significant: dict[FractalPivotType, FractalPivot] = {}
    result: list[FractalPivot] = []

    for pivot in pivots:
        opposite_type = (
            FractalPivotType.LOW
            if pivot.pivot_type == FractalPivotType.HIGH
            else FractalPivotType.HIGH
        )

        prior_opposite = last_significant.get(opposite_type)

        if prior_opposite is None:
            raise NotImplementedError(
                "Significant pivot bootstrap rule is not explicitly defined. "
                f"Encountered pivot at index {pivot.pivot_index} "
                f"(type={pivot.pivot_type.value}, price={pivot.price}) "
                f"with no prior opposite significant pivot of type "
                f"{opposite_type.value}. "
                "A bootstrap rule must be explicitly specified before "
                "filter_significant_pivots() can be called on any pivot list."
            )

        atr_value: float = atr_series.iloc[pivot.pivot_index]
        if pd.isna(atr_value):
            atr_value = 0.0

        threshold: float = max(sig_mult * atr_value, fixed_threshold)
        distance: float = abs(pivot.price - prior_opposite.price)
        is_sig: bool = distance >= threshold

        updated_pivot = pivot.model_copy(update={"is_significant": is_sig})
        result.append(updated_pivot)

        if is_sig:
            last_significant[pivot.pivot_type] = updated_pivot

    return result
