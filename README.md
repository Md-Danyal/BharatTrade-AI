# BharatTrade AI

Local NSE equity research, market-data collection and simulated trading. The application has no broker order execution. All times are Asia/Kolkata.

## Setup

Use Windows 10/11 and Python 3.12 from the repository directory.

```powershell
cd D:\Agents\bharat-trade-ai
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.cli init-db
```

Existing environments and databases can be reused. Keep your existing .env private. Configure FYERS_APP_ID and FYERS_ACCESS_TOKEN for market data using the existing login workflow. An active data entitlement is required. No paid services are required by the application.

## Run

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
.\.venv\Scripts\python.exe -m pytest -q
```

API documentation is at http://127.0.0.1:8000/docs. The dashboard opens locally. Start the market-data collector in a separate terminal during market hours.

```powershell
.\.venv\Scripts\python.exe -m app.research.collector --limit 50
.\.venv\Scripts\python.exe -m app.cli sync-intraday --symbol NSE:SBIN-EQ --resolution 1 --from-date 2026-12-01 --to-date 2026-12-02
.\.venv\Scripts\python.exe -m app.cli sync-eod --year 2026
```

The collector uses the dashboard watchlist by default. Use --watchlist to read a file or --batch-index 1 for the next batch. Choose a subscription limit permitted by your FYERS account. The collector rejects lists over the configured limit. Rotate batches by restarting with a different watchlist. No market-wide live coverage is implied.

## Research workflow

Use Configuration to select a watchlist from liquid EOD instruments or enter FYERS symbols. Historical data must be fetched separately. The scanner requires fresh, complete live candles and sufficient warm-up. Setups remain WAIT until a strategy has positive walk-forward evidence. This evidence is descriptive, subject to selection bias, and does not guarantee future results.

Strategy analytics runs chronological holdouts using historical intraday candles. Paper entries use current observed setups and local simulated fills. Update paper positions with completed live candles or close them at a fresh observed close. Paper positions are never sent to a broker. Risk controls use conservative cash-only sizing, projected daily stop risk and sector limits. Unknown sectors count against every sector limit.

## Data and costs

SQLite schema upgrades are additive. Daily, historical intraday and live candles remain separate. Five-minute live candles are derived only from observed minutes. Missing intervals are never filled. Cumulative volume across minute boundaries and interruptions is ambiguous and marked unreliable. Volume-dependent setups require reliable observations.

Cost defaults are estimates for NSE intraday equity, including brokerage, STT, exchange, SEBI, IPFT, stamp duty, GST, spread and slippage. Rates can be changed in the dashboard or research API. Check current broker and exchange schedules before interpreting results. References are https://groww.in/pricing and https://www.nseindia.com/ . Fills use conservative stop-first handling for ambiguous candles.

Market status uses a weekday estimate unless an override is recorded in market_sessions. Exchange holidays and special sessions require calendar overrides. Live subscription status means ticks were observed, and freshness is reported separately. Spread and sector information may be unavailable. The API does not infer actual order-book spread.

## Limits

The existing public EOD source may lag and is unsuitable for intraday execution. Historical FYERS coverage depends on account entitlements and available dates. The model evaluation uses purged time splits and stores research results. It is not deployed to the scanner. Walk-forward results need sufficient independent trades and paper evidence before any claim of profitability. The application cannot establish real-world profitability from synthetic tests.

## API

The existing EOD endpoints remain available. Research routes are under /api/v1/research and include status, watchlist, candles, indicators, regime, scanner, signals, strategies, backtests, model evaluation, paper journal, performance, risk and quality. /health reports order_execution false. Keep the service bound to localhost.

## Verification and limitations

See [the implementation report](docs/implementation-report.md) for test results, preserved data and remaining limitations.
