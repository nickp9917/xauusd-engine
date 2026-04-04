import sys
import os

# Ensure the project root is on the path so `src.*` imports resolve
# whether you run this as `python src/main.py` or `python -m src.main`
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_sources.market_data_service import MarketDataService


def main():
    service = MarketDataService()

    print("Fetching XAU_USD M5 candles from OANDA...")
    df = service.get_ohlcv(instrument="XAU_USD", granularity="M5", count=100)

    print(f"\nFetched {len(df)} complete candles.\n")
    print("Last 5 rows:")
    print(df.tail(5).to_string(index=False))


if __name__ == "__main__":
    main()
