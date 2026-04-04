import pandas as pd
from src.data_sources.oanda_client import OandaClient


class MarketDataService:
    """
    High-level market data interface.
    Wraps OandaClient and returns standardized OHLCV DataFrames.

    Other parts of the system should call this class rather than
    OandaClient directly — keeps the data-source details isolated here.
    """

    def __init__(self):
        # OandaClient validates credentials on construction
        self.client = OandaClient()

    def get_ohlcv(
        self,
        instrument: str = "XAU_USD",
        granularity: str = "M5",
        count: int = 100,
    ) -> pd.DataFrame:
        """
        Fetch standardized OHLCV data.

        Parameters
        ----------
        instrument  : OANDA instrument name (default "XAU_USD")
        granularity : Candle period (default "M5" = 5-minute bars)
        count       : Number of complete candles to return (default 100)

        Returns
        -------
        pd.DataFrame
            Columns : time (UTC), open, high, low, close, volume
            Sorted ascending by time.

        Raises
        ------
        EnvironmentError : if credentials are not set
        RuntimeError     : if the OANDA API call fails
        """
        df = self.client.get_candles(
            instrument=instrument,
            granularity=granularity,
            count=count,
        )
        return df
