from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from app.research.schema import upgrade
from app.config import APP_NAME
from app.db import connect, init_db
from app.services.scanner import scan_market

@asynccontextmanager
async def lifespan(app):
    upgrade()
    yield

app = FastAPI(
    lifespan=lifespan,
    title=APP_NAME,
    description="Read-only Indian equity market research API. No order execution.",
    version="0.1.0",
)



@app.get("/health")
def health():
    return {"status": "ok", "application": APP_NAME, "order_execution": False}


@app.get("/api/v1/market/status")
def market_status():
    from app.research.service import coverage
    from app.research.market import clock
    with connect() as conn:
        row=conn.execute("SELECT MAX(trade_date) AS latest_date, COUNT(*) AS bars FROM daily_bars").fetchone()
    cov=coverage()
    return dict(market="NSE", market_clock=clock(), coverage=cov,
                live_data_available=cov["fresh"]>0, latest_trade_date=row["latest_date"],
                daily_bar_count=row["bars"])
@app.get("/api/v1/instruments")
def instruments(
    limit: int = Query(default=100, ge=1, le=5000), offset: int = Query(default=0, ge=0)
):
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
        raise HTTPException(
            status_code=404, detail=f"No daily EOD data found for {symbol.upper()}"
        )
    return {
        "symbol": symbol.upper(),
        "timeframe": "1d",
        "items": [dict(row) for row in rows],
    }


@app.get("/api/v1/market/scanner")
def market_scanner(
    limit: int = Query(default=50, ge=1, le=500),
    min_avg_traded_value: float = Query(default=0, ge=0),
    bias: str | None = Query(default=None),
):
    """
    Historical EOD stock scanner.

    min_avg_traded_value is an approximate rupee value:
    average(close * volume) over 20 sessions.
    """
    if bias is not None and bias.lower() not in {
        "bullish",
        "bearish",
        "mixed",
    }:
        raise HTTPException(
            status_code=400,
            detail="bias must be bullish, bearish, or mixed",
        )

    with connect() as conn:
        results = scan_market(
            connection=conn,
            min_avg_traded_value=min_avg_traded_value,
        )

        latest_date_row = conn.execute(
            "SELECT MAX(trade_date) AS latest_date FROM daily_bars"
        ).fetchone()

    if bias:
        results = [item for item in results if item["research_bias"] == bias.lower()]

    total_matches = len(results)
    results = results[:limit]

    return {
        "market": "NSE",
        "data_mode": "historical_eod",
        "live_data_available": False,
        "latest_trade_date": latest_date_row["latest_date"],
        "scanner": "EMA_RSI_ATR_RESEARCH_V1",
        "score_explanation": (
            "Research ranking score, not a probability of profit "
            "or validated trading signal."
        ),
        "filters": {
            "limit": limit,
            "min_avg_traded_value": min_avg_traded_value,
            "bias": bias.lower() if bias else None,
        },
        "total_matches": total_matches,
        "returned_count": len(results),
        "warning": (
            "Historical daily EOD analysis only. "
            "Not suitable for live intraday trading."
        ),
        "items": results,
    }

from app.research.routes import router as research_router
app.include_router(research_router)
from app.research.controls import router as controls_router
app.include_router(controls_router)