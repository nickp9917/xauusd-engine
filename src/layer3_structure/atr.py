import pandas as pd


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Calculate the Average True Range (ATR) over a rolling window.

    True Range is defined as the maximum of:
        1. high - low
        2. abs(high - previous_close)
        3. abs(low  - previous_close)

    The first row produces a NaN true range (no previous close).

    SMOOTHING NOTE:
        This implementation uses a simple rolling mean (SMA) over `period` candles.
        ATR smoothing method and rounding behavior are NOT fully locked by the
        current implementation context. Wilder's smoothing (RMA/EMA-style) or
        other normalization methods may be required once ATR normalization is
        explicitly frozen. This function may require revision at that point.
        Do not treat the current smoothing as a finalized specification.

    The first (period - 1) ATR values will be NaN due to insufficient history.

    Parameters
    ----------
    df     : pd.DataFrame with columns 'high', 'low', 'close' (float).
    period : Rolling window size (default 14).

    Returns
    -------
    pd.Series of ATR values, same index as df, dtype float64.

    Raises
    ------
    ValueError : if required columns are missing or period < 1.
    """
    required_columns = {"high", "low", "close"}
    missing = required_columns - set(df.columns)
    if missing:
        raise ValueError(
            f"DataFrame is missing required columns for ATR: {missing}"
        )

    if not isinstance(period, int) or period < 1:
        raise ValueError(f"period must be a positive integer, got: {period!r}")

    high: pd.Series = df["high"]
    low: pd.Series = df["low"]
    close: pd.Series = df["close"]
    prev_close: pd.Series = close.shift(1)

    # Simple rolling mean ATR — smoothing method not yet finalized.
    # See docstring note above before relying on this output for live decisions.
    tr: pd.Series = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    atr: pd.Series = tr.rolling(window=period, min_periods=period).mean()
    atr.name = f"ATR_{period}"

    return atr
