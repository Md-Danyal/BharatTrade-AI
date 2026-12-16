from fastapi import FastAPI, HTTPException, Query
from app.config import APP_NAME
from app.db import connect, init_db

app = FastAPI(
    title=APP_NAME,
    description="Read-only Indian equity market research API. No order execution.",
    version="0.1.0",
)

@app.on_event("startup")
def startup():
    init_db()

@app.get("/health")
def health():
    return {"status": "ok", "application": APP_NAME, "order_execution": False}

@app.get("/api/v1/market/status")
def market_status():
    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(trade_date) AS latest_date, COUNT(*) AS bars FROM daily_bars"
        ).fetchone()
        instruments = conn.execute("SELECT COUNT(*) AS n FROM instruments").fetchone()["n"]
    return {
        "market": "NSE", "data_mode": "historical_eod",
        "live_data_available": False, "latest_trade_date": row["latest_date"],
        "daily_bar_count": row["bars"], "instrument_count": instruments,
        "warning": "Daily end-of-day data only. Not suitable as a live intraday feed.",
    }

@app.get("/api/v1/instruments")
def instruments(limit: int = Query(default=100, ge=1, le=5000), offset: int = Query(default=0, ge=0)):
    with connect() as conn:
        rows = conn.execute(
            """SELECT symbol, series, isin, company_name, latest_data_date
            FROM instruments ORDER BY symbol, series LIMIT ? OFFSET ?""",
            (limit, offset),
        ).fetchall()
    return {"count": len(rows), "items": [dict(row) for row in rows]}

@app.get("/api/v1/bars/{symbol}")
def daily_bars(symbol: str, limit: int = Query(default=100, ge=1, le=2000)):
    with connect() as conn:
        rows = conn.execute(
            """SELECT symbol, series, trade_date, open, high, low, close,
            last_price, prev_close, volume, turnover, trades, source
            FROM daily_bars WHERE symbol=? ORDER BY trade_date DESC LIMIT ?""",
            (symbol.upper(), limit),
        ).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail=f"No daily EOD data found for {symbol.upper()}")
    return {"symbol": symbol.upper(), "timeframe": "1d", "items": [dict(row) for row in rows]}
