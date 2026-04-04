import pandas as pd
from src.common.enums import DirectionalContext, FractalPivotType
from src.common.schemas import BOSEvent, FractalPivot


def detect_bos_events(
    df: pd.DataFrame,
    significant_pivots: list[FractalPivot],
    bos_mult: float,
    atr_series: pd.Series,
) -> list[BOSEvent]:
    """
    Detect all Break of Structure (BOS) events up to and including the last
    bar in df, evaluating close prices against confirmed significant pivots.

    BOS definitions (spec section 1):
        Bullish BOS : close > prior SPH by >= BOS_MULT * ATR
        Bearish BOS : close < prior SPL by >= BOS_MULT * ATR

    Evaluation rules:
    - All BOS are evaluated at bar close only (spec section 1).
    - Only significant pivots (is_significant = True) are used as BOS targets.
    - A BOS is detected on the first bar whose close satisfies the threshold
      against a given significant pivot. The same pivot may generate at most
      one BOS event (first qualifying bar wins; subsequent bars do not re-fire).
    - BOS events are returned ordered ascending by bar_index.
    - ATR is taken from atr_series at the bar being evaluated. If ATR is NaN
      at that bar and the fallback threshold path would be required, raises
      NotImplementedError (per spec: fixed fallback thresholds must be
      predeclared; none have been provided for this test block).

    Parameters
    ----------
    df                : OHLCV DataFrame with 'close' column, 0-based integer index.
    significant_pivots: list[FractalPivot] with is_significant = True (only those
                        pivots are considered). Non-significant pivots are ignored.
    bos_mult          : BOS_MULT constant — ATR multiple required for a valid BOS.
    atr_series        : pd.Series of ATR values aligned to df index.

    Returns
    -------
    list[BOSEvent] ordered ascending by bar_index.

    Raises
    ------
    ValueError          : if df is missing 'close' column or bos_mult <= 0.
    NotImplementedError : if ATR is NaN at a bar where a BOS threshold check is
                          required and no fixed fallback has been declared.
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame is missing required 'close' column for BOS detection.")
    if bos_mult <= 0:
        raise ValueError(f"bos_mult must be > 0, got: {bos_mult!r}")

    sig_highs = [p for p in significant_pivots if p.pivot_type == FractalPivotType.HIGH and p.is_significant]
    sig_lows  = [p for p in significant_pivots if p.pivot_type == FractalPivotType.LOW  and p.is_significant]

    # Track which significant pivot indices have already generated a BOS
    # (each pivot fires at most once)
    fired_bos_pivots: set[int] = set()

    events: list[BOSEvent] = []

    close: pd.Series = df["close"].reset_index(drop=True)
    n_bars = len(close)

    for bar_i in range(n_bars):
        bar_close: float = float(close.iloc[bar_i])

        atr_val = atr_series.iloc[bar_i]
        if pd.isna(atr_val):
            # ATR unavailable — fixed fallback thresholds not declared.
            # If any significant pivot exists that could generate a BOS at
            # this bar, we cannot evaluate. In practice, bootstrap prevents
            # reaching here before ATR is available, but guard explicitly.
            # Only raise if we actually have a pivot that could fire.
            candidate_sph = [p for p in sig_highs if p.pivot_index < bar_i and p.pivot_index not in fired_bos_pivots]
            candidate_spl = [p for p in sig_lows  if p.pivot_index < bar_i and p.pivot_index not in fired_bos_pivots]
            if candidate_sph or candidate_spl:
                raise NotImplementedError(
                    f"ATR is NaN at bar {bar_i}. Fixed ATR fallback thresholds are not "
                    "declared for this test block. Cannot evaluate BOS threshold. "
                    "This path should not be reachable if bootstrap is operating correctly."
                )
            continue

        atr_at_bar: float = float(atr_val)
        threshold: float = bos_mult * atr_at_bar

        # --- Bullish BOS: close > prior SPH by >= threshold ---
        for pivot in sig_highs:
            if pivot.pivot_index >= bar_i:
                continue  # pivot must be confirmed before this bar
            if pivot.pivot_index in fired_bos_pivots:
                continue  # already fired
            if bar_close - pivot.price >= threshold:
                events.append(BOSEvent(
                    bar_index=bar_i,
                    direction=DirectionalContext.Bullish,
                    close_price=bar_close,
                    broken_pivot_price=pivot.price,
                    broken_pivot_index=pivot.pivot_index,
                ))
                fired_bos_pivots.add(pivot.pivot_index)

        # --- Bearish BOS: close < prior SPL by >= threshold ---
        for pivot in sig_lows:
            if pivot.pivot_index >= bar_i:
                continue
            if pivot.pivot_index in fired_bos_pivots:
                continue
            if pivot.price - bar_close >= threshold:
                events.append(BOSEvent(
                    bar_index=bar_i,
                    direction=DirectionalContext.Bearish,
                    close_price=bar_close,
                    broken_pivot_price=pivot.price,
                    broken_pivot_index=pivot.pivot_index,
                ))
                fired_bos_pivots.add(pivot.pivot_index)

    events.sort(key=lambda e: e.bar_index)
    return events
