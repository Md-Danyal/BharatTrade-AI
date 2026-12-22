# BharatTrade AI system guide

## Scope and evidence

This is a local NSE equity research and simulated trading application. The inspected code contains no broker order submission path. The findings below describe the repository and the read-only database snapshot inspected on 22 December 2026 around 10:46 IST. See WAIT_DIAGNOSIS.md for the live-feed state. No live provider connection was started during this review. Database inspection used SQLite immutable read-only access. It sees the main database file and can miss uncheckpointed WAL changes if a writer is active. No WAL file was listed in the inspected data directory.

## How the pieces connect

- app/main.py exposes FastAPI routes. Its lifespan calls app/research/schema.py upgrade(), which creates tables and can initialize the watchlist. Starting the API or dashboard can write schema/settings records.
- dashboard.py calls app/research services directly in its Python process. It does not need the API server to render. Both use the SQLite connection in app/db.py and the path from app/config.py.
- app/research/collector.py is a separate process. It receives FYERS updates, passes ticks to live.py and periodically updates feed_state. The scanner reads stored data and does not start collection.
- app/research/service.py joins candle access, features, strategies, validation evidence and risk controls. routes.py exposes these functions through /api/v1/research. controls.py handles settings and calendar routes.
- The older /api/v1/market/scanner in main.py and app/services/scanner.py uses daily EOD data. Its score is a historical ranking, separate from the intraday scanner.

## Data and operations

Each entry names files relative to the repository. Verify through the dashboard or isolated tests when possible.

### FYERS login and historical data

scripts/fyers_login.py reads existing app settings, opens the provider login in a browser, accepts the returned authorization code and exchanges it for an access token saved locally in .env. Never share codes or tokens. A missing configuration or expired permission can stop the exchange. Run the login only when needed and verify that it reports success without revealing the token.

app/cli.py calls app/services/fyers_intraday.py sync_intraday for a symbol, dates and 1- or 5-minute resolution. It calls FYERS history, checks numeric OHLC values, dates, session times, duplicates and whether a candle has ended. It inserts or updates FYERS rows in intraday_bars and rejects collisions with other sources. Output includes fetched, inserted, updated and rejected counts. Provider coverage or permissions can limit results. Check counts and historical charts. scripts/sync_watchlist.py loops over a file and batch. Its request-interval option is parsed but no sleep uses it, so do not rely on it for pacing.

app/services/ingestion.py and app/data/tej_bazaar.py handle annual EOD data through sync-eod. EOD means end of day. They validate rows and write daily_bars and instruments. This import can replace existing matching daily rows and raw files. Check ingestion_runs and the latest date. Do not run it casually on the preserved database.

### Live ticks and candles

collector.py accepts a watchlist or database watchlist and a batch limit. It subscribes to symbol updates and records recent accepted tick timestamps in feed_state. A connected socket alone does not establish fresh data. Check Data health and quality_events.

app/research/live.py receives exchange time, last price and cumulative daily volume. It groups ticks into one-minute open, high, low, close and volume bars. It rejects invalid or out-of-order ticks, marks gaps and volume resets, and finalizes after a 35-second delay. A stopped collector marks remaining bars partial. Volume at minute boundaries can be ambiguous, so volume_reliable may be false even when prices look usable. Inspect live_intraday_bars flags and timestamps.

app/research/market.py reads historical FYERS rows from intraday_bars and live rows from live_intraday_bars. Legacy WebSocket rows in the historical table are excluded by source. Five-minute live bars are grouped from five observed one-minute bars aligned to 09:15. Missing minutes mark the group partial or gapped. Historical five-minute bars are fetched separately. There is no invented fill for a missing minute.

quality() checks the latest bar flags and age. scan() additionally requires a subscribed feed with an event in the last 120 seconds and an open market. A good quality flag alone does not establish freshness or complete historical coverage. Historical rows are treated as nonpartial and volume reliable by the reader. It marks a same-session gap on the bar after a missing interval. This is not a full audit of provider data.

### Universe and indicators

The watchlist is stored in watchlist, initially optionally seeded from data/watchlists/nse_watchlist.txt. Configuration can replace it with entered FYERS symbols or select liquid EOD equities. app/research/universe.py applies price limits and a 20-session average of close times volume using only dates before the intraday session. Missing prior EOD data can exclude a symbol. Verify the saved list and liquidity history.

app/research/features.py takes chronological bars and adds EMA, SMA, RSI, MACD, ATR, ADX, VWAP, volume and volatility features, support and resistance, and candle patterns. EMA and SMA smooth prices. RSI and MACD describe momentum. ATR measures typical price movement and ADX measures trend strength. VWAP is a volume-weighted price estimate and is suppressed if session volume reliability fails. app/services/scanner.py supplies RSI and ATR calculations. Missing warm-up or unreliable volume can yield unavailable features. Charts and isolated causal-feature tests help verify them.

regime() classifies opening volatility, late session, insufficient data, unstable, high or low volatility, sideways, and weak or strong bullish or bearish trends. It uses minute of session, ATR expansion, ADX and EMA direction. app/research/market.py higher_alignment() uses completed larger groups for multi-timeframe direction. app/research/context.py calculates breadth from fresh observed symbols and prior EOD closes and fetches index quotes only on explicit request. Breadth covers the observed subset.

### Strategies and decisions

app/research/strategies.py conditions() evaluates the latest bar and past features. The ten registered rules are

- ema_trend uses EMA20 versus EMA50, MACD and RSI agreement, price on the trend side of EMA20 and ADX at least 20.
- vwap_continuation requires VWAP, trend and momentum agreement with ADX at least 20.
- opening_range requires a break of the complete first 15 minutes, momentum agreement and reliable relative volume of at least 1.2.
- momentum_breakout requires a break of the prior 20-bar range, momentum agreement and that volume check.
- pullback requires a prior close within one ATR of EMA20, then a trend-side close with momentum agreement and ADX at least 20.
- resistance_breakout requires an upward range break, positive momentum and the volume check.
- breakdown requires a downward range break, negative momentum and the volume check.
- reversal requires an RSI crossing back from below 30 or above 70 and a matching engulfing candle.
- volatility_expansion requires ATR expansion above 1.5, a range break, momentum agreement and the volume check.
- multi_timeframe requires trend, momentum and higher-timeframe direction agreement with ADX at least 20.

A condition is only a candidate. setups() requires at least 60 rows, fresh good data, accepted liquidity and a permitted regime. Sideways permits only reversal, breakdown and resistance_breakout. Strong trends exclude reversal. It then checks ATR, size and net reward/risk. Its ranking score combines ADX and relative volume with a base score, capped at 100. It is not a probability.

service.scan() returns NO TRADE for missing or stale subscription, closed market or bad data, and WAIT when fresh good data has no eligible setup. A candidate remains WAIT until the latest matching symbol, strategy, resolution, direction and configuration has positive evidence. Risk rejection yields NO TRADE. BUY and SELL are research labels only. Verify with Scanner or the GET scanner route. The code does not expose every intermediate rejection reason.

### Costs and risk

app/research/costs.py estimates brokerage, STT, stamp duty, exchange, SEBI, IPFT and GST. It adjusts simulated fill prices for configured slippage and half the spread on each side. These are estimates, not actual broker charges or observed bid/ask quotes. Check current provider schedules before interpreting results.

app/research/risk.py sizes integer shares by a cash and sector cap and a risk budget including costs. Setup entry is the latest close, stop is 1.5 ATR away, targets are 2 and 3 stop distances away. The first target is used for the net reward/risk gate. Default capital is ₹100,000, per-trade risk 0.5%, daily loss fraction 2%, minimum net reward/risk 1.5. Stored settings can override defaults. Risk rejection also considers trade, loss streak, position and spread limits. Unknown sectors are counted against each sector. A configured spread is an estimate.

### Research, simulation and reporting

app/research/backtest.py replays historical candles, enters at the next open with cost adjustments, rejects excessive entry gaps and assumes the stop wins when both stop and target are touched. Stops can gap through their level. It trails after target 1 using completed bars, and exits on time or data end. walk_forward() uses chronological holdouts with past warm-up. Fixed rules are not fitted in these folds. Reports and trades are persisted by service.backtest() in backtest_runs and backtest_trades. A positive evidence gate needs 50 trades, 20 traded days, positive lower daily mean bound and no data_end exits, both overall and for the direction. These are code rules, not proof of profitability.

app/research/models.py fits a NumPy logistic model using a future-return label net of an estimated threshold. It selects features and scales using training data, purges a horizon at split boundaries and reports accuracy, baseline, Brier score and AUC. AUC measures ranking and Brier measures probability error. monitor() compares later feature distributions using population stability index. Results go to model_versions and model_evaluations. This model does not drive the scanner. No model versions existed in the snapshot.

app/research/paper.py records local positions, orders, fills and ledger costs in SQLite. Marking applies completed live candles, stop-first exits and trailing. Manual close uses an observed close. Open P&L is estimated from a fresh close when available. There is no automatic broker execution. Important limitation The paper entry routes and dashboard currently select a candidate by strategy without requiring its action to be BUY or SELL. A WAIT candidate can therefore reach paper.enter(), which applies its own risk checks but does not verify historical validation. Treat this as a verified control gap and avoid simulated entries until reviewed. No code was changed.

metrics() computes net wins and losses, expectancy, profit factor and closed-trade drawdown. Gross results add explicit fees back to net while spread and slippage remain embedded in fills. Daily Sharpe and Sortino use only days with trades and are not portfolio return measures. See PROFITABILITY_GUIDE.md.

## Verification boundaries

The 22 existing tests passed in temporary databases, with one upstream test-client deprecation warning. All 44 Python files compiled in memory. Tests cover synthetic calculations, API routes and dashboard pages. They do not validate current FYERS availability, actual fills, exchange holidays or profitability. Starting the real API or dashboard invokes upgrade() and can write to the real database. The implementation report describes earlier checks, including an accidental raw-log append during test discovery. Current pytest.ini limits discovery to tests/.
