import argparse
import json
from app.db import init_db
from app.services.ingestion import sync_eod_year

def main():
    parser = argparse.ArgumentParser(description="BharatTrade AI command line")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="Create local SQLite schema")
    sync = sub.add_parser("sync-eod", help="Download and import NSE annual EOD data")
    sync.add_argument("--year", type=int, required=True)
    args = parser.parse_args()
    if args.command == "init-db":
        init_db()
        print("Database initialized.")
    elif args.command == "sync-eod":
        print(json.dumps(sync_eod_year(args.year), indent=2))

if __name__ == "__main__":
    main()
