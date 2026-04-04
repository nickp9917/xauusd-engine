import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import pytest

from src.layer3_structure.pivots import detect_confirmed_fractal_pivots
from src.layer3_structure.significance import filter_significant_pivots


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_timestamps(n: int) -> list[pd.Timestamp]:
    """Return n UTC-aware timestamps spaced 5 minutes apart from a fixed base."""
    base = pd.Timestamp("2024-01-01 00:00:00", tz="UTC")
    return [base + pd.Timedelta(minutes=5 * i) for i in range(n)]


def _make_ohlcv_with_pivot_df() -> pd.DataFrame:
    """
    Minimal OHLCV DataFrame containing a detectable fractal pivot.
    Includes a real time column and a close column for ATR computation.

    Index: 0     1     2     3     4     5     6
    high:  1.0   1.5   3.0   1.5   1.0   1.2   1.0   <- HIGH pivot at index 2
    low:   1.0   0.8   0.9   0.8   0.5   0.8   1.0   <- LOW pivot at index 4
    close: 1.0   1.4   2.8   1.4   0.6   1.1   1.0
    """
    n = 7
    return pd.DataFrame(
        {
            "time":  _make_timestamps(n),
            "high":  [1.0, 1.5, 3.0, 1.5, 1.0, 1.2, 1.0],
            "low":   [1.0, 0.8, 0.9, 0.8, 0.5, 0.8, 1.0],
            "close": [1.0, 1.4, 2.8, 1.4, 0.6, 1.1, 1.0],
        }
    )


# ---------------------------------------------------------------------------
# Guard tests
# ---------------------------------------------------------------------------

class TestSignificanceBootstrapGuard:

    def test_raises_not_implemented_when_no_prior_opposite_significant_pivot(self):
        """
        filter_significant_pivots must raise NotImplementedError when the first
        pivot is encountered and no prior opposite significant pivot exists.
        The bootstrap rule is not explicitly defined — silent failure is not
        acceptable.
        """
        df = _make_ohlcv_with_pivot_df()
        pivots = detect_confirmed_fractal_pivots(df, span=2)

        assert len(pivots) >= 1, "Test setup error: expected at least one pivot"

        with pytest.raises(NotImplementedError, match="bootstrap rule is not explicitly defined"):
            filter_significant_pivots(df=df, pivots=pivots, sig_mult=0.5)


class TestPivotDetectionTimeColumnGuard:

    def test_raises_value_error_when_time_column_missing(self):
        """
        detect_confirmed_fractal_pivots must raise ValueError when the 'time'
        column is absent. There is no synthetic timestamp fallback.
        """
        df = pd.DataFrame(
            {
                "high":  [1.0, 1.5, 3.0, 1.5, 1.0],
                "low":   [1.0, 0.8, 0.5, 0.8, 1.0],
                "close": [1.0, 1.4, 2.8, 1.4, 0.6],
            }
        )
        with pytest.raises(ValueError, match="missing required columns"):
            detect_confirmed_fractal_pivots(df, span=2)
