import sys
import os

# Ensure project root is on the path so src.* imports resolve
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import pandas.api.types as ptypes
import pytest

from src.data_sources.market_data_service import MarketDataService


def test_xauusd_m5_candles():
    service = MarketDataService()
    df = service.get_ohlcv(instrument="XAU_USD", granularity="M5", count=100)

    # 1. Result is a pandas DataFrame
    assert isinstance(df, pd.DataFrame), "Result is not a DataFrame"

    # 2. Columns are exactly correct and in order
    assert list(df.columns) == [
        "time", "open", "high", "low", "close", "volume"
    ], f"Unexpected columns: {list(df.columns)}"

    # 3. At least one row returned
    assert len(df) >= 1, "DataFrame is empty"

    # 4. time column is timezone-aware UTC
    assert hasattr(df["time"].dtype, "tz"), "time column has no timezone"
    assert str(df["time"].dtype.tz) == "UTC", f"time timezone is not UTC: {df['time'].dtype.tz}"

    # 5. time is monotonic increasing (sorted, no duplicates going backward)
    assert df["time"].is_monotonic_increasing, "time column is not monotonic increasing"

    # 6. open, high, low, close are numeric
    for col in ["open", "high", "low", "close"]:
        assert ptypes.is_float_dtype(df[col]) or ptypes.is_numeric_dtype(df[col]), \
            f"Column '{col}' is not numeric"

    # 7. volume is integer-like
    assert ptypes.is_integer_dtype(df["volume"]) or (
        ptypes.is_numeric_dtype(df["volume"]) and (df["volume"] % 1 == 0).all()
    ), "volume column is not integer-like"

    # 8. No nulls in any required column
    required_columns = ["time", "open", "high", "low", "close", "volume"]
    for col in required_columns:
        null_count = df[col].isnull().sum()
        assert null_count == 0, f"Column '{col}' contains {null_count} null value(s)"
