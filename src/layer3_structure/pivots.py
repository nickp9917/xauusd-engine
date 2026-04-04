import pandas as pd
from src.common.enums import FractalPivotType
from src.common.schemas import FractalPivot


# ---------------------------------------------------------------------------
# Granularity → default fractal span mapping
# ---------------------------------------------------------------------------

_GRANULARITY_SPAN_MAP: dict[str, int] = {
    "M5":  2,
    "M15": 2,
    "M30": 3,
    "H1":  3,
    "H4":  3,
    "D":   3,
    "D1":  3,
}


def get_default_fractal_span(granularity: str) -> int:
    """
    Return the default fractal span (N) for a given OANDA granularity string.

    Span defines how many candles on each side of a candidate pivot must be
    exceeded for the pivot to qualify as a confirmed fractal.

    Mapping:
        M5, M15        -> 2
        M30, H1, H4    -> 3
        D, D1          -> 3

    Parameters
    ----------
    granularity : OANDA granularity string, e.g. "M5", "H1", "D".

    Returns
    -------
    int : fractal span N.

    Raises
    ------
    ValueError : if granularity is not in the supported set.
    """
    if granularity not in _GRANULARITY_SPAN_MAP:
        supported = sorted(_GRANULARITY_SPAN_MAP.keys())
        raise ValueError(
            f"Unsupported granularity: {granularity!r}. "
            f"Supported values: {supported}"
        )
    return _GRANULARITY_SPAN_MAP[granularity]


# ---------------------------------------------------------------------------
# Fractal pivot detection
# ---------------------------------------------------------------------------

def detect_confirmed_fractal_pivots(
    df: pd.DataFrame,
    span: int,
) -> list[FractalPivot]:
    """
    Detect confirmed fractal swing highs and swing lows in an OHLCV DataFrame.

    A candle at index i is a confirmed Swing High if:
        df["high"][i] > df["high"][i - n]  for all n in 1..span  (left side)
        df["high"][i] > df["high"][i + n]  for all n in 1..span  (right side)

    A candle at index i is a confirmed Swing Low if:
        df["low"][i] < df["low"][i - n]  for all n in 1..span   (left side)
        df["low"][i] < df["low"][i + n]  for all n in 1..span   (right side)

    Comparisons are STRICT. Equal values do NOT qualify.

    Candles within `span` bars of either edge of the DataFrame are skipped
    because they cannot have a full complement of left/right neighbours.

    A real "time" column is required. There is no synthetic fallback.
    If "time" is absent, a ValueError is raised immediately.

    Parameters
    ----------
    df   : pd.DataFrame with columns 'high', 'low', 'time' (float/Timestamp),
           integer-indexed from 0. Index must be contiguous (i.e. reset_index
           has been applied).
    span : Number of candles on each side required to confirm a fractal.

    Returns
    -------
    list[FractalPivot] ordered ascending by pivot_index.
    All returned pivots have is_significant = False.

    Raises
    ------
    ValueError : if required columns are missing, span < 1, or df has
                 fewer rows than 2 * span + 1.
    """
    required_columns = {"high", "low", "time"}
    missing = required_columns - set(df.columns)
    if missing:
        raise ValueError(
            f"DataFrame is missing required columns for pivot detection: {missing}"
        )

    if not isinstance(span, int) or span < 1:
        raise ValueError(f"span must be a positive integer, got: {span!r}")

    min_rows = 2 * span + 1
    if len(df) < min_rows:
        raise ValueError(
            f"DataFrame has {len(df)} rows but needs at least {min_rows} "
            f"rows for span={span}."
        )

    highs: pd.Series = df["high"].reset_index(drop=True)
    lows: pd.Series = df["low"].reset_index(drop=True)

    pivots: list[FractalPivot] = []

    for i in range(span, len(df) - span):
        candidate_high: float = highs.iloc[i]
        candidate_low: float = lows.iloc[i]

        # --- Swing High check ---
        is_swing_high = all(
            candidate_high > highs.iloc[i - n] and candidate_high > highs.iloc[i + n]
            for n in range(1, span + 1)
        )

        # --- Swing Low check ---
        is_swing_low = all(
            candidate_low < lows.iloc[i - n] and candidate_low < lows.iloc[i + n]
            for n in range(1, span + 1)
        )

        pivot_time: pd.Timestamp = df["time"].iloc[i]

        if is_swing_high:
            pivots.append(
                FractalPivot(
                    pivot_time=pivot_time,
                    pivot_index=i,
                    pivot_type=FractalPivotType.HIGH,
                    price=float(candidate_high),
                    left_span=span,
                    right_span=span,
                    is_significant=False,
                )
            )

        if is_swing_low:
            pivots.append(
                FractalPivot(
                    pivot_time=pivot_time,
                    pivot_index=i,
                    pivot_type=FractalPivotType.LOW,
                    price=float(candidate_low),
                    left_span=span,
                    right_span=span,
                    is_significant=False,
                )
            )

    # Guarantee ascending order by pivot_index (a single candle can
    # produce both a HIGH and a LOW pivot in edge-case synthetic data,
    # so sort by index then type to keep output deterministic)
    pivots.sort(key=lambda p: (p.pivot_index, p.pivot_type.value))

    return pivots
