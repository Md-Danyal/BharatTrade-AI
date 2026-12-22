import argparse
import json

from app.db import init_db
from app.services.ingestion import sync_eod_year
from app.services.fyers_intraday import sync_intraday


def main():
    parser = argparse.ArgumentParser(description="BharatTrade AI command line")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create local SQLite schema")

    sync = sub.add_parser(
        "sync-eod",
        help="Download and import NSE annual EOD data",
    )
    sync.add_argument("--year", type=int, required=True)

    intraday = sub.add_parser(
        "sync-intraday",
        help="Fetch and store FYERS intraday candles",
    )
    intraday.add_argument(
        "--symbol",
        default="NSE:SBIN-EQ",
    )
    intraday.add_argument(
        "--resolution",
        type=int,
        choices=[1, 5],
        default=5,
    )
    intraday.add_argument("--from-date", required=True)
    intraday.add_argument("--to-date", required=True)

    args = parser.parse_args()

    if args.command == "init-db":
        init_db()
        print("Database initialized.")

    elif args.command == "sync-eod":
        print(json.dumps(sync_eod_year(args.year), indent=2))

    elif args.command == "sync-intraday":
        result = sync_intraday(
            symbol=args.symbol,
            resolution=args.resolution,
            from_date=args.from_date,
            to_date=args.to_date,
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
