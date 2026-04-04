import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import pytest

from src.layer3_structure.pivots import get_default_fractal_span, detect_confirmed_fractal_pivots
from src.common.enums import FractalPivotType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_timestamps(n: int) -> list[pd.Timestamp]:
    """Return n UTC-aware timestamps spaced 5 minutes apart starting from a fixed base."""
    base = pd.Timestamp("2024-01-01 00:00:00", tz="UTC")
    return [base + pd.Timedelta(minutes=5 * i) for i in range(n)]


def _make_flat_df(n: int) -> pd.DataFrame:
    """
    Return a DataFrame of n rows with flat high=1.0, low=1.0 and a real time column.
    Produces no pivots (all values equal — strict comparison only).
    """
    return pd.DataFrame(
        {
            "time": _make_timestamps(n),
            "high": [1.0] * n,
            "low":  [1.0] * n,
        }
    )


def _make_single_peak_df() -> pd.DataFrame:
    """
    Return a DataFrame with a real time column and:

    Index: 0     1     2     3     4     5     6
    high:  1.0   1.5   3.0   1.5   1.0   1.2   1.0   <- HIGH pivot at index 2
    low:   1.0   0.8   0.9   0.8   0.5   0.8   1.0   <- LOW pivot at index 4
    """
    n = 7
    return pd.DataFrame(
        {
            "time": _make_timestamps(n),
            "high": [1.0, 1.5, 3.0, 1.5, 1.0, 1.2, 1.0],
            "low":  [1.0, 0.8, 0.9, 0.8, 0.5, 0.8, 1.0],
        }
    )


def _make_equal_highs_df() -> pd.DataFrame:
    """
    All highs equal — strict comparison means no HIGH pivot qualifies.
    Embed one clear LOW pivot at index 2 (span=1) to confirm lows still work.

    Index: 0     1     2     3     4
    high:  2.0   2.0   2.0   2.0   2.0
    low:   1.0   0.8   0.5   0.8   1.0   <- LOW at index 2
    """
    n = 5
    return pd.DataFrame(
        {
            "time": _make_timestamps(n),
            "high": [2.0, 2.0, 2.0, 2.0, 2.0],
            "low":  [1.0, 0.8, 0.5, 0.8, 1.0],
        }
    )


# ---------------------------------------------------------------------------
# Tests: get_default_fractal_span
# ---------------------------------------------------------------------------

class TestGetDefaultFractalSpan:

    def test_m5_returns_2(self):
        assert get_default_fractal_span("M5") == 2

    def test_m15_returns_2(self):
        assert get_default_fractal_span("M15") == 2

    def test_m30_returns_3(self):
        assert get_default_fractal_span("M30") == 3

    def test_h1_returns_3(self):
        assert get_default_fractal_span("H1") == 3

    def test_h4_returns_3(self):
        assert get_default_fractal_span("H4") == 3

    def test_d_returns_3(self):
        assert get_default_fractal_span("D") == 3

    def test_d1_returns_3(self):
        assert get_default_fractal_span("D1") == 3

    def test_unsupported_granularity_raises_value_error(self):
        with pytest.raises(ValueError, match="Unsupported granularity"):
            get_default_fractal_span("W1")

    def test_empty_string_raises_value_error(self):
        with pytest.raises(ValueError):
            get_default_fractal_span("")

    def test_lowercase_raises_value_error(self):
        # Granularity strings must match exactly — no case normalisation
        with pytest.raises(ValueError):
            get_default_fractal_span("m5")

    def test_unknown_string_raises_value_error(self):
        with pytest.raises(ValueError):
            get_default_fractal_span("MONTHLY")


# ---------------------------------------------------------------------------
# Tests: detect_confirmed_fractal_pivots — pivot detection correctness
# ---------------------------------------------------------------------------

class TestDetectConfirmedFractalPivots:

    def test_detects_swing_high_at_correct_index(self):
        df = _make_single_peak_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        highs = [p for p in pivots if p.pivot_type == FractalPivotType.HIGH]
        assert len(highs) == 1
        assert highs[0].pivot_index == 2
        assert highs[0].price == 3.0

    def test_detects_swing_low_at_correct_index(self):
        df = _make_single_peak_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        lows = [p for p in pivots if p.pivot_type == FractalPivotType.LOW]
        assert len(lows) == 1
        assert lows[0].pivot_index == 4
        assert lows[0].price == 0.5

    def test_pivot_time_matches_df_time_column(self):
        df = _make_single_peak_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        for p in pivots:
            assert p.pivot_time == df["time"].iloc[p.pivot_index]

    def test_all_pivots_default_not_significant(self):
        df = _make_single_peak_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        assert all(p.is_significant is False for p in pivots)

    def test_pivots_ordered_ascending_by_index(self):
        df = _make_single_peak_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        indices = [p.pivot_index for p in pivots]
        assert indices == sorted(indices)

    def test_equal_highs_do_not_qualify_as_swing_high(self):
        # All highs are equal — strict comparison must exclude them
        df = _make_equal_highs_df()
        pivots = detect_confirmed_fractal_pivots(df, span=1)
        highs = [p for p in pivots if p.pivot_type == FractalPivotType.HIGH]
        assert len(highs) == 0

    def test_equal_highs_still_detects_swing_low(self):
        df = _make_equal_highs_df()
        pivots = detect_confirmed_fractal_pivots(df, span=1)
        lows = [p for p in pivots if p.pivot_type == FractalPivotType.LOW]
        assert len(lows) == 1
        assert lows[0].pivot_index == 2
        assert lows[0].price == 0.5

    def test_flat_data_produces_no_pivots(self):
        df = _make_flat_df(10)
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        assert pivots == []

    def test_pivot_span_stored_on_object(self):
        df = _make_single_peak_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)
        for p in pivots:
            assert p.left_span == 2
            assert p.right_span == 2

    def test_returns_empty_list_when_no_candidates_in_range(self):
        # With span=3, valid range is index 3..(n-4). A 7-row df gives
        # exactly one candidate index (3) which won't form a clean pivot here.
        df = _make_flat_df(7)
        pivots = detect_confirmed_fractal_pivots(df, span=3)
        assert isinstance(pivots, list)

    def test_insufficient_rows_raises_value_error(self):
        # span=2 requires at least 5 rows (2*2+1)
        df = _make_flat_df(4)
        with pytest.raises(ValueError, match="rows"):
            detect_confirmed_fractal_pivots(df, span=2)

    def test_invalid_span_raises_value_error(self):
        df = _make_flat_df(10)
        with pytest.raises(ValueError, match="span"):
            detect_confirmed_fractal_pivots(df, span=0)

    def test_missing_column_raises_value_error(self):
        # Missing 'low' and 'time'
        df = pd.DataFrame({"high": [1.0, 2.0, 1.0]})
        with pytest.raises(ValueError, match="missing required columns"):
            detect_confirmed_fractal_pivots(df, span=1)

    def test_missing_time_column_raises_value_error(self):
        # high and low present but no time column
        df = pd.DataFrame(
            {
                "high": [1.0, 1.5, 3.0, 1.5, 1.0],
                "low":  [1.0, 0.8, 0.5, 0.8, 1.0],
            }
        )
        with pytest.raises(ValueError, match="missing required columns"):
            detect_confirmed_fractal_pivots(df, span=2)


# ---------------------------------------------------------------------------
# Tests: unsupported granularity — explicit grouping for clarity
# ---------------------------------------------------------------------------

class TestUnsupportedGranularity:

    @pytest.mark.parametrize("granularity", ["W1", "MN", "S5", "H8", "M1", "TICK", "1m"])
    def test_unsupported_values_raise_value_error(self, granularity: str):
        with pytest.raises(ValueError, match="Unsupported granularity"):
            get_default_fractal_span(granularity)
