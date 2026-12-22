import argparse
import json
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from app.services.fyers_intraday import sync_intraday


def load_symbols(path):
    symbols = []

    with open(path, "r", encoding="utf-8") as file:
        for line in file:
            symbol = line.strip()

            if not symbol or symbol.startswith("#"):
                continue

            if symbol not in symbols:
                symbols.append(symbol)

    if not symbols:
        raise ValueError("Watchlist contains no symbols.")

    return symbols


def main():
    parser = argparse.ArgumentParser(
        description="BharatTrade AI multi-stock intraday collector"
    )

    parser.add_argument(
        "--watchlist",
        default="data/watchlists/nse_watchlist.txt",
    )
    parser.add_argument("--resolution", type=int, choices=[1, 5], default=5)
    parser.add_argument("--from-date", required=True)
    parser.add_argument("--to-date", required=True)

    parser.add_argument("--batch-size",type=int,default=50)
    parser.add_argument("--batch-index",type=int,default=0)
    parser.add_argument("--request-interval",type=float,default=1.0)
    args = parser.parse_args()
    if args.batch_size<1 or args.batch_index<0 or args.request_interval<0: parser.error("Invalid batch or request interval")

    watchlist_path = BASE_DIR / args.watchlist
    symbols = load_symbols(watchlist_path)
    symbols = symbols[args.batch_index*args.batch_size:(args.batch_index+1)*args.batch_size]

    results = []

    print(f"Starting collection for {len(symbols)} symbols.")

    for index, symbol in enumerate(symbols, start=1):
        print(f"\n[{index}/{len(symbols)}] Fetching {symbol}")

        try:
            result = sync_intraday(
                symbol=symbol,
                resolution=args.resolution,
                from_date=args.from_date,
                to_date=args.to_date,
            )
            results.append(result)
            print(json.dumps(result, indent=2))

        except Exception as exc:
            error = {
                "symbol": symbol,
                "status": "failed",
                "error": type(exc).__name__,
            }
            results.append(error)
            print(json.dumps(error, indent=2))

    successful = sum(1 for result in results if "inserted" in result)

    summary = {
        "total_symbols": len(symbols),
        "successful_symbols": successful,
        "failed_symbols": len(symbols) - successful,
        "resolution_minutes": args.resolution,
        "results": results,
    }

    print("\n--- COLLECTION SUMMARY ---")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
