# BharatTrade AI implementation report

## Delivered

The local research application includes an additive SQLite schema, FYERS historical and market-data WebSocket collection, separate live candles, causal indicators, market regimes, ten strategy definitions, risk-sized ranking, point-in-time liquidity filters, transaction-cost estimates, chronological backtests, local paper orders and fills, model evaluation and drift monitoring, FastAPI routes and a Streamlit dashboard.

The scanner requires fresh complete candles. A BUY or SELL research label requires positive out-of-sample evidence for the same symbol, strategy, resolution, direction and current configuration. Other candidates remain WAIT or NO TRADE. No broker order execution is implemented.

## Files created

- `app/research/__init__.py`
- `app/research/schema.py`, `market.py`, `live.py`, `collector.py`, `context.py`
- `app/research/features.py`, `strategies.py`, `universe.py`, `costs.py`, `risk.py`
- `app/research/backtest.py`, `models.py`, `paper.py`, `settings.py`
- `app/research/service.py`, `routes.py`, `controls.py`
- `dashboard.py`, `pytest.ini`
- `tests/test_research.py`, `tests/test_research_extended.py`, `tests/test_engine_paths.py`, `tests/test_ingestion.py`
- `docs/implementation-report.md`

## Files modified

- `app/main.py`, `app/services/fyers_intraday.py`, `app/services/tick_candles.py`
- `scripts/test_fyers_data.py`, `scripts/test_fyers_websocket.py`, `scripts/sync_watchlist.py`, `scripts/compare_ws_fyers_candles.py`
- `requirements.txt`, `README.md`

Other existing working-tree changes were left in place. The existing environment file and synced project references were not edited.

## Dependencies and database

Added FYERS SDK, Streamlit, Plotly, NumPy, Pydantic and timezone data as direct requirements. Model evaluation uses NumPy logistic regression with training-only feature selection and purged chronological splits. A scikit-learn component was blocked by Windows during testing, so scikit-learn is no longer required.

The migration adds research settings, watchlists, feed and quality records, strategy and signal records, backtests and trades, paper portfolios, positions, orders, fills and ledger records, risk events, sessions and model records. The original five tables were checked by row digest before and after the upgrade and remained unchanged. The backup is `data/db/bharattrade.pre-research-20261221T112213289494Z.db`.

Fifty legacy WebSocket rows already existed in the historical table. They remain intact and are excluded from historical research. The historical importer avoids overwriting those rows. New live candles go only to the live table.

## Verification

- 22 automated tests passed. One upstream test-client deprecation warning remains.
- All 44 Python files compiled during the earlier compile check.
- Streamlit page tests passed for every dashboard section. Both the local API and dashboard health endpoints responded successfully in isolated server checks.
- FYERS returned 150 valid five-minute historical candles for a read-only request.
- A bounded WebSocket probe connected successfully. The new collector also connected and disconnected using an isolated database. The market was closed during this check, so no complete live candles were verified.
- SBIN historical EMA-trend evaluations at one and five minutes produced zero out-of-sample trades under the configured cost and risk limits. Results are insufficient evidence for profitability.

An initial test discovery run inadvertently executed the existing WebSocket test script and appended to the existing raw tick/event files. Those files were preserved. Test discovery is now restricted to `tests/`, and the scripts are guarded against execution on import.

## Operating commands

Run from the repository directory in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app.research.collector --limit 50
```

Use `--batch-index 1` for the next watchlist batch, or `--watchlist path\to\symbols.txt` to select a file. Set the limit to the entitlement allowed by the account. Run one collector at a time. A bounded check can use `--seconds 8`.

Historical collection can be paced with `scripts/sync_watchlist.py --from-date YYYY-MM-DD --to-date YYYY-MM-DD --resolution 5 --batch-size 50 --batch-index 0 --request-interval 1` using the project Python executable.

## Configuration and limits

An active FYERS market-data entitlement and valid existing `FYERS_APP_ID` and `FYERS_ACCESS_TOKEN` are required for provider calls. No credentials are included. Configure capital, risk, cost estimates, sector assignments, active strategies, universe filters and calendar overrides in the dashboard or research API.

The calendar defaults to weekdays. Maintain exchange holiday and special-session overrides. Index quotes and breadth are timestamped or limited to the observed fresh universe. Actual spread and sector data may be unavailable. Spread and slippage are configurable estimates, and unknown sectors count conservatively against sector limits.

Volume increments spanning a minute boundary or interruption are marked unreliable. Volume-dependent setups are disabled when reliability is insufficient. Live five-minute candles are aggregated only from observed minutes. Paper position updates require an explicit action using completed candles.

The cost schedule is an estimate and should be checked against current broker and exchange charges. Reference schedules include [Groww pricing](https://groww.in/pricing) and [NSE](https://www.nseindia.com/). Historical coverage is limited, and no strategy has been established as profitable. Live market-hours collection, longer out-of-sample history and paper-trading evidence remain necessary before relying on any signal.
