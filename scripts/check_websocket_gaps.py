import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_FILE = BASE_DIR / "data/raw/fyers/websocket_ticks_20261221.jsonl"

GAP_THRESHOLD_SECONDS = 10

ticks = defaultdict(list)

with DATA_FILE.open("r", encoding="utf-8") as file:
    for line in file:
        try:
            record = json.loads(line)
            symbol = record["symbol"]
            timestamp = datetime.fromisoformat(record["received_at_ist"])
            ticks[symbol].append(timestamp)
        except (json.JSONDecodeError, KeyError, ValueError):
            continue

print("\nWEBSOCKET GAP ANALYSIS")
print("=" * 65)

for symbol, timestamps in sorted(ticks.items()):
    timestamps.sort()

    gaps = []

    for previous, current in zip(timestamps, timestamps[1:]):
        difference = (current - previous).total_seconds()

        if difference > GAP_THRESHOLD_SECONDS:
            gaps.append((previous, current, difference))

    print(f"\n{symbol}")
    print(f"Ticks: {len(timestamps)}")
    print(f"First: {timestamps[0]}")
    print(f"Last:  {timestamps[-1]}")
    print(f"Gaps above {GAP_THRESHOLD_SECONDS} seconds: {len(gaps)}")

    for previous, current, seconds in gaps:
        print(
            f"  {previous.strftime('%H:%M:%S')} -> "
            f"{current.strftime('%H:%M:%S')} "
            f"({seconds:.1f} seconds)"
        )
