import math
import os
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fyers_apiv3 import fyersModel

from app.db import connect

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env", override=True)

IST = ZoneInfo("Asia/Kolkata")


def _get_fyers_client():
    app_id = os.getenv("FYERS_APP_ID")
    access_token = os.getenv("FYERS_ACCESS_TOKEN")

    if not app_id or not access_token:
        raise RuntimeError("Missing FYERS_APP_ID or FYERS_ACCESS_TOKEN in .env")

    return fyersModel.FyersModel(
        client_id=app_id,
        token=access_token,
        is_async=False,
        log_path="",
    )


def _validate_candle(candle):
    if not isinstance(candle, (list, tuple)) or len(candle) < 6:
        return None

    try:
        timestamp = int(candle[0])
        open_price = float(candle[1])
        high_price = float(candle[2])
        low_price = float(candle[3])
        close_price = float(candle[4])
        volume = int(candle[5])
    except (TypeError, ValueError, OverflowError):
        return None

    values = [open_price, high_price, low_price, close_price]

    if not all(math.isfinite(value) and value > 0 for value in values):
        return None

    if volume < 0:
        return None

    if high_price < max(open_price, close_price, low_price):
        return None

    if low_price > min(open_price, close_price, high_price):
        return None

    if timestamp <= 0:
        return None

    return (
        timestamp,
        open_price,
        high_price,
        low_price,
        close_price,
        volume,
    )


def sync_intraday(
    symbol: str,
    resolution: int,
    from_date: str,
    to_date: str,
):
    if resolution not in (1, 5):
        raise ValueError("Resolution must be 1 or 5 minutes.")

    start = date.fromisoformat(from_date)
    end = date.fromisoformat(to_date)

    if start > end:
        raise ValueError("from_date cannot be later than to_date.")

    if not symbol.startswith("NSE:") or not symbol.endswith("-EQ"):
        raise ValueError("Use an NSE equity symbol, e.g. NSE:SBIN-EQ.")

    fyers = _get_fyers_client()

    response = fyers.history(
        data={
            "symbol": symbol,
            "resolution": str(resolution),
            "date_format": "1",
            "range_from": start.isoformat(),
            "range_to": end.isoformat(),
            "cont_flag": "0",
        }
    )

    if not isinstance(response, dict) or response.get("s") != "ok":
        error_code = response.get("code") if isinstance(response, dict) else None
        error_message = response.get("message") if isinstance(response, dict) else None
        raise RuntimeError(
            f"FYERS history request failed. "
            f"Code: {error_code}; Message: {error_message}"
        )

    candles = response.get("candles", [])
    if not isinstance(candles, list):
        raise RuntimeError("Unexpected candle response from FYERS.")

    fetched = len(candles)
    inserted = 0
    updated = 0
    rejected = 0
    stored_timestamps = set()
    ingested_at = datetime.now(IST).isoformat(timespec="seconds")

    with connect() as conn:
        for raw_candle in candles:
            parsed = _validate_candle(raw_candle)

            if parsed is None:
                rejected += 1
                continue

            timestamp, open_price, high_price, low_price, close_price, volume = parsed
            try:
                event = datetime.fromtimestamp(timestamp, IST)
            except (ValueError, OverflowError, OSError):
                rejected += 1
                continue
            if not start <= event.date() <= end or not time(9, 15) <= event.time() < time(15, 30):
                rejected += 1
                continue
            if timestamp + resolution * 60 > datetime.now(IST).timestamp():
                rejected += 1
                continue

            # Prevent duplicate timestamps within the same API response.
            if timestamp in stored_timestamps:
                rejected += 1
                continue
            stored_timestamps.add(timestamp)

            existing = conn.execute(
                """
                SELECT source FROM intraday_bars
                WHERE symbol = ?
                  AND exchange = 'NSE'
                  AND resolution = ?
                  AND candle_time = ?
                """,
                (symbol, resolution, timestamp),
            ).fetchone()

            if existing and existing["source"] != "fyers":
                rejected += 1
                continue
            conn.execute(
                """
                INSERT INTO intraday_bars (
                    symbol, exchange, resolution, candle_time,
                    open, high, low, close, volume, source, ingested_at
                )
                VALUES (?, 'NSE', ?, ?, ?, ?, ?, ?, ?, 'fyers', ?)
                ON CONFLICT(symbol, exchange, resolution, candle_time)
                DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume,
                    source = excluded.source,
                    ingested_at = excluded.ingested_at
                """,
                (
                    symbol,
                    resolution,
                    timestamp,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume,
                    ingested_at,
                ),
            )

            if existing:
                updated += 1
            else:
                inserted += 1

    return {
        "symbol": symbol,
        "exchange": "NSE",
        "resolution_minutes": resolution,
        "from_date": from_date,
        "to_date": to_date,
        "fetched": fetched,
        "inserted": inserted,
        "updated": updated,
        "rejected": rejected,
        "latest_candle_ist": (
            datetime.fromtimestamp(max(stored_timestamps), tz=IST).isoformat()
            if stored_timestamps
            else None
        ),
        "data_source": "FYERS",
    }
