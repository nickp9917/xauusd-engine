import os
import requests
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv

# Compute project root from this file's location:
# this file lives at <root>/src/data_sources/oanda_client.py
# so root = two parents up
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=_PROJECT_ROOT / ".env")

# OANDA v20 REST base URL.
# Practice (paper) accounts: https://api-fxpractice.oanda.com
# Live accounts:             https://api-fxtrade.oanda.com
OANDA_BASE_URL = "https://api-fxpractice.oanda.com"


class OandaClient:
    """
    Low-level REST client for the OANDA v20 API.
    Handles authentication and raw HTTP requests — no SDK.
    """

    def __init__(self):
        self.api_key = os.getenv("OANDA_API_KEY")
        self.account_id = os.getenv("OANDA_ACCOUNT_ID")

        if not self.api_key:
            raise EnvironmentError(
                "OANDA_API_KEY is missing. Add it to your .env file."
            )
        if not self.account_id:
            raise EnvironmentError(
                "OANDA_ACCOUNT_ID is missing. Add it to your .env file."
            )
        # OANDA_ACCOUNT_ID is intentionally reserved for future account-scoped
        # endpoints (e.g. orders, positions, trades) and validation. It is not
        # required by the instruments/candles endpoint used in get_candles().

        # Reuse a single session so the auth header is set once
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
        )

    def get_candles(
        self,
        instrument: str,
        granularity: str,
        count: int,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV candles from the OANDA instruments endpoint.

        Parameters
        ----------
        instrument  : OANDA instrument name, e.g. "XAU_USD"
        granularity : Candle period — e.g. "M5", "M15", "H1", "D"
        count       : Number of candles to request (OANDA max: 5000)

        Returns
        -------
        pd.DataFrame
            Columns : time, open, high, low, close, volume
            - time            : UTC datetime (timezone-aware, pandas Timestamp)
            - open/high/low/close : float  (mid-price: average of bid + ask)
            - volume          : int    (tick count as reported by OANDA)
            Sorted ascending by time, index reset to 0-based.

        Raises
        ------
        EnvironmentError  : if credentials are missing
        RuntimeError      : if the API call fails or returns unexpected data
        """
        # --- Input validation ---
        if not isinstance(instrument, str) or not instrument:
            raise ValueError("instrument must be a non-empty string.")
        if not isinstance(granularity, str) or not granularity:
            raise ValueError("granularity must be a non-empty string.")
        if not isinstance(count, int):
            raise ValueError("count must be an integer.")
        if count < 1:
            raise ValueError("count must be >= 1.")
        if count > 5000:
            raise ValueError("count must be <= 5000 (OANDA API limit).")

        url = f"{OANDA_BASE_URL}/v3/instruments/{instrument}/candles"

        params = {
            "granularity": granularity,
            "count": count,
            "price": "M",   # M = mid prices (bid/ask average)
        }

        response = self.session.get(url, params=params, timeout=10)

        # Raise immediately on any HTTP error — no silent fallback
        if not response.ok:
            raise RuntimeError(
                f"OANDA API request failed.\n"
                f"  Status : {response.status_code}\n"
                f"  URL    : {response.url}\n"
                f"  Body   : {response.text}"
            )

        data = response.json()

        # Validate the response has the expected key
        candles = data.get("candles")
        if candles is None:
            raise RuntimeError(
                f"OANDA response missing 'candles' key. Full response:\n{data}"
            )

        # OANDA includes the current in-progress candle (complete=False).
        # Only keep fully closed candles to avoid partial bar data.
        complete = [c for c in candles if c.get("complete") is True]

        if not complete:
            raise RuntimeError(
                f"No complete candles returned for {instrument} "
                f"{granularity} count={count}. Raw candle count: {len(candles)}"
            )

        rows = []
        for c in complete:
            mid = c.get("mid")
            if mid is None:
                raise RuntimeError(
                    f"Candle entry missing 'mid' price block: {c}"
                )
            rows.append(
                {
                    "time":   c["time"],
                    "open":   float(mid["o"]),
                    "high":   float(mid["h"]),
                    "low":    float(mid["l"]),
                    "close":  float(mid["c"]),
                    "volume": int(c["volume"]),
                }
            )

        df = pd.DataFrame(
            rows,
            columns=["time", "open", "high", "low", "close", "volume"],
        )

        # Convert OANDA's ISO-8601 strings to proper UTC-aware Timestamps
        # e.g. "2024-03-01T10:05:00.000000000Z"
        df["time"] = pd.to_datetime(df["time"], utc=True)

        # Guarantee chronological order
        df.sort_values("time", inplace=True)
        df.reset_index(drop=True, inplace=True)

        return df
