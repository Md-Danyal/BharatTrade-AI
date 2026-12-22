import json
from collections import defaultdict
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parents[1]

files = sorted(
    (BASE_DIR / "data" / "raw" / "fyers").glob("websocket_ticks_*.jsonl"),
    key=lambda path: path.stat().st_mtime,
)

if not files:
    raise SystemExit("No WebSocket JSONL files found.")

file_path = files[-1]

stats = defaultdict(
    lambda: {
        "ticks": 0,
        "prices": set(),
        "first_received": None,
        "last_received": None,
        "first_volume": None,
        "last_volume": None,
        "missing_ltp": 0,
        "missing_exchange_time": 0,
    }
)

total = 0

with file_path.open("r", encoding="utf-8") as file:
    for line in file:
        try:
            tick = json.loads(line)
        except json.JSONDecodeError:
            continue

        symbol = tick.get("symbol")
        if not symbol:
            continue

        item = stats[symbol]
        total += 1
        item["ticks"] += 1

        received = tick.get("received_at_ist")
        if item["first_received"] is None:
            item["first_received"] = received
            item["first_volume"] = tick.get("volume_traded_today")

        item["last_received"] = received
        item["last_volume"] = tick.get("volume_traded_today")

        ltp = tick.get("ltp")
        if ltp is None:
            item["missing_ltp"] += 1
        else:
            item["prices"].add(ltp)

        if tick.get("exchange_feed_time") is None:
            item["missing_exchange_time"] += 1

print("File:", file_path)
print("Total ticks:", total)
print("Unique symbols:", len(stats))

for symbol, item in sorted(stats.items()):
    print("\nSymbol:", symbol)
    print("Ticks:", item["ticks"])
    print("Distinct LTP values:", len(item["prices"]))
    print("First received:", item["first_received"])
    print("Last received:", item["last_received"])
    print("First cumulative volume:", item["first_volume"])
    print("Last cumulative volume:", item["last_volume"])
    print("Missing LTP:", item["missing_ltp"])
    print("Missing exchange timestamp:", item["missing_exchange_time"])
