from __future__ import annotations

import sqlite3
from typing import Any

import numpy as np
import pandas as pd

MINIMUM_BARS = 60
AVERAGE_PERIOD = 20


def calculate_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Calculate RSI using Wilder-style exponential smoothing."""
    delta = close.diff()

    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    relative_strength = average_gain / average_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + relative_strength))

    # Handle stocks with no losses or no movement during the period.
    rsi = rsi.mask((average_loss == 0) & (average_gain > 0), 100)
    rsi = rsi.mask((average_loss == 0) & (average_gain == 0), 50)

    return rsi


def calculate_atr(
    frame: pd.DataFrame,
    period: int = 14,
) -> pd.Series:
    """Calculate Average True Range."""
    previous_close = frame["close"].shift(1)

    true_range = pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    return true_range.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()


def _safe_float(value: Any) -> float | None:
    """Convert pandas/numpy values into JSON-safe floats."""
    if value is None or pd.isna(value):
        return None

    result = float(value)
    return result if np.isfinite(result) else None


def _analyse_stock(
    symbol: str,
    series: str,
    frame: pd.DataFrame,
    min_avg_traded_value: float,
) -> dict[str, Any] | None:
    frame = frame.copy()

    frame["trade_date"] = pd.to_datetime(
        frame["trade_date"],
        errors="coerce",
    )

    numeric_columns = ["open", "high", "low", "close", "volume"]

    for column in numeric_columns:
        frame[column] = pd.to_numeric(
            frame[column],
            errors="coerce",
        )

    frame = (
        frame.dropna(subset=["trade_date", "high", "low", "close", "volume"])
        .sort_values("trade_date")
        .drop_duplicates(subset=["trade_date"], keep="last")
        .reset_index(drop=True)
    )

    if len(frame) < MINIMUM_BARS:
        return None

    close = frame["close"]

    frame["ema20"] = close.ewm(span=20, adjust=False).mean()
    frame["ema50"] = close.ewm(span=50, adjust=False).mean()
    frame["rsi14"] = calculate_rsi(close, 14)
    frame["atr14"] = calculate_atr(frame, 14)

    # Compare today's volume with the previous 20 sessions.
    frame["average_volume20"] = frame["volume"].rolling(AVERAGE_PERIOD).mean().shift(1)

    # This is an approximate traded-value proxy, not official exchange turnover.
    frame["estimated_value"] = frame["close"] * frame["volume"]

    frame["average_value20"] = frame["estimated_value"].rolling(AVERAGE_PERIOD).mean()

    frame["momentum5_pct"] = ((close / close.shift(5)) - 1) * 100

    latest = frame.iloc[-1]

    required = [
        "ema20",
        "ema50",
        "rsi14",
        "atr14",
        "average_volume20",
        "average_value20",
        "momentum5_pct",
    ]

    if any(pd.isna(latest[column]) for column in required):
        return None

    average_value = float(latest["average_value20"])

    if average_value < min_avg_traded_value:
        return None

    latest_close = float(latest["close"])
    ema20 = float(latest["ema20"])
    ema50 = float(latest["ema50"])
    rsi = float(latest["rsi14"])
    atr = float(latest["atr14"])
    average_volume = float(latest["average_volume20"])
    latest_volume = float(latest["volume"])
    momentum = float(latest["momentum5_pct"])

    volume_ratio = latest_volume / average_volume if average_volume > 0 else None

    score = 0
    reasons: list[str] = []

    if latest_close > ema20:
        score += 25
        reasons.append("Close is above EMA20")

    if ema20 > ema50:
        score += 25
        reasons.append("EMA20 is above EMA50")

    if 50 <= rsi <= 70:
        score += 15
        reasons.append("RSI is in the 50–70 momentum range")

    if volume_ratio is not None and volume_ratio > 1:
        score += 15
        reasons.append("Volume is above its previous 20-session average")

    if momentum > 0:
        score += 20
        reasons.append("Five-session price momentum is positive")

    if score >= 60:
        bias = "bullish"
    elif score <= 25:
        bias = "bearish"
    else:
        bias = "mixed"

    return {
        "symbol": symbol,
        "series": series,
        "trade_date": latest["trade_date"].date().isoformat(),
        "close": round(latest_close, 2),
        "ema20": round(ema20, 2),
        "ema50": round(ema50, 2),
        "rsi14": round(rsi, 2),
        "atr14": round(atr, 2),
        "momentum5_pct": round(momentum, 2),
        "latest_volume": int(latest_volume),
        "average_volume20": round(average_volume, 2),
        "volume_ratio": (round(volume_ratio, 2) if volume_ratio is not None else None),
        "average_traded_value20_approx": round(average_value, 2),
        "research_score": score,
        "research_bias": bias,
        "reasons": reasons,
    }


def scan_market(
    connection: sqlite3.Connection,
    min_avg_traded_value: float = 0,
) -> list[dict[str, Any]]:
    """
    Scan historical NSE daily bars.

    min_avg_traded_value is expressed in rupees and uses the approximate
    close * volume calculation, not official exchange turnover.
    """
    query = """
        SELECT
            symbol,
            series,
            trade_date,
            open,
            high,
            low,
            close,
            volume
        FROM daily_bars
        WHERE close IS NOT NULL
          AND high IS NOT NULL
          AND low IS NOT NULL
          AND volume IS NOT NULL
        ORDER BY symbol, series, trade_date
    """

    frame = pd.read_sql_query(query, connection)

    if frame.empty:
        return []

    results: list[dict[str, Any]] = []

    for (symbol, series), stock_frame in frame.groupby(
        ["symbol", "series"],
        sort=False,
        dropna=False,
    ):
        result = _analyse_stock(
            symbol=str(symbol),
            series=str(series),
            frame=stock_frame,
            min_avg_traded_value=min_avg_traded_value,
        )

        if result is not None:
            results.append(result)

    results.sort(
        key=lambda item: (
            item["research_score"],
            item["momentum5_pct"],
        ),
        reverse=True,
    )

    return results
