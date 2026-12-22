from datetime import datetime
from zoneinfo import ZoneInfo

from app.db import connect
from app.services.fyers_intraday import (
    _get_fyers_client,
    _validate_candle,
)

IST = ZoneInfo("Asia/Kolkata")
TRADE_DATE = datetime.now(IST).date().isoformat()

SYMBOLS = [
    "NSE:SBIN-EQ",
    "NSE:RELIANCE-EQ",
    "NSE:HDFCBANK-EQ",
    "NSE:ICICIBANK-EQ",
    "NSE:INFY-EQ",
]

TOLERANCE = 0.01


def fetch_fyers_candles(fyers, symbol):
    response = fyers.history(
        data={
            "symbol": symbol,
            "resolution": "1",
            "date_format": "1",
            "range_from": TRADE_DATE,
            "range_to": TRADE_DATE,
            "cont_flag": "0",
        }
    )

    if not isinstance(response, dict) or response.get("s") != "ok":
        raise RuntimeError(f"FYERS history failed for {symbol}: {response}")

    result = {}

    for raw in response.get("candles", []):
        candle = _validate_candle(raw)

        if candle is None:
            continue

        timestamp, open_, high, low, close, volume = candle

        result[timestamp] = {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }

    return result


def get_websocket_candles(symbol):
    with connect() as conn:
        rows=conn.execute("""
            SELECT candle_time,open,high,low,close,volume,volume_reliable
            FROM live_intraday_bars WHERE symbol=? AND resolution=1 AND is_partial=0
            UNION ALL
            SELECT candle_time,open,high,low,close,volume,0 AS volume_reliable
            FROM intraday_bars AS old WHERE symbol=? AND resolution=1 AND source='fyers_websocket'
            AND NOT EXISTS (SELECT 1 FROM live_intraday_bars AS live
                WHERE live.symbol=old.symbol AND live.resolution=1 AND live.candle_time=old.candle_time)
            ORDER BY candle_time
        """,(symbol,symbol)).fetchall()
    return {r["candle_time"]:dict(r) for r in rows}

def compare(symbol, fyers_data, websocket_data):
    if not websocket_data:
        print(f"\n{symbol}: No saved WebSocket candles.")
        return

    first_ts = min(websocket_data)
    last_ts = max(websocket_data)

    # Compare only the period covered by saved WebSocket candles.
    fyers_data = {
        ts: candle for ts, candle in fyers_data.items() if first_ts <= ts <= last_ts
    }

    common = sorted(set(fyers_data) & set(websocket_data))

    missing_fyers = sorted(set(websocket_data) - set(fyers_data))
    missing_websocket = sorted(set(fyers_data) - set(websocket_data))

    exact_ohlc = 0
    mismatched_ohlc = 0
    volume_differences = 0

    print(f"\n{'=' * 70}")
    print(symbol)
    print(f"{'=' * 70}")
    print(
        "Comparison window:",
        datetime.fromtimestamp(first_ts, IST),
        "to",
        datetime.fromtimestamp(last_ts, IST),
    )

    for ts in common:
        ws = websocket_data[ts]
        fy = fyers_data[ts]
        dt = datetime.fromtimestamp(ts, IST)

        fields = ("open", "high", "low", "close")
        differences = {field: round(ws[field] - fy[field], 2) for field in fields}

        matched = all(abs(value) <= TOLERANCE for value in differences.values())

        if matched:
            exact_ohlc += 1
        else:
            mismatched_ohlc += 1

        volume_diff = ws["volume"] - fy["volume"]

        if ws["volume_reliable"] and volume_diff != 0:
            volume_differences += 1

        print(f"\n{dt:%H:%M}")
        print("  WS OHLC:", *(f"{ws[k]:.2f}" for k in fields))
        print("  FY OHLC:", *(f"{fy[k]:.2f}" for k in fields))
        print("  OHLC differences:", differences)
        print(
            f"  Volume: WS={ws['volume']} "
            f"FYERS={fy['volume']} "
            f"Difference={volume_diff}"
        )

    print("\nSummary")
    print("Common candles:", len(common))
    print("OHLC matches:", exact_ohlc)
    print("OHLC mismatches:", mismatched_ohlc)
    print("Volume differences:", volume_differences)
    print("Missing from FYERS:", len(missing_fyers))
    print("Missing from WebSocket:", len(missing_websocket))

    for ts in missing_websocket:
        print("FYERS-only:", datetime.fromtimestamp(ts, IST))

    for ts in missing_fyers:
        print("WebSocket-only:", datetime.fromtimestamp(ts, IST))


def main():
    global TRADE_DATE
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--date',default=TRADE_DATE)
    TRADE_DATE=parser.parse_args().date
    fyers = _get_fyers_client()

    for symbol in SYMBOLS:
        print(f"\nFetching FYERS candles for {symbol}...")

        fyers_data = fetch_fyers_candles(fyers, symbol)
        websocket_data = get_websocket_candles(symbol)

        compare(symbol, fyers_data, websocket_data)


if __name__ == "__main__":
    main()
