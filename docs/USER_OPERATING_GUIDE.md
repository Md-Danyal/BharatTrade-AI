# User operating guide

Run commands in PowerShell from the project directory.

~~~powershell
Set-Location 'D:\Agents\bharat-trade-ai'
~~~

This guide describes actions for you to choose. API and dashboard startup can write schema/settings records. Historical sync and collection write market data. Paper actions write journal records. Preserve a verified backup before using these write paths. Do not run two collectors for the same database.

## Before the market

| Task | What to do and when | Success and failure |
|---|---|---|
| Account and permissions | Before a collection session, confirm your FYERS account and market-data access in the provider portal. | Data access is available. If not, resolve permissions with FYERS without purchasing anything unless you choose to. |
| Credentials | Keep the existing .env private. Never paste tokens or authorization codes into chat or logs. | Login can read the local configuration. If missing, use the provider's approved account setup. |
| Authentication | When the access token expires, run the login command below and complete browser login and any required verification. Paste only the returned authorization code into the local prompt. | The script reports success and saves the token locally. If it fails, check provider status and the configured redirect in your own environment. |
| Calendar | Check the NSE holiday and special-session notices before each session. In Configuration → Exchange calendar, save an override when needed. | The dashboard clock matches the actual session. The app supports open/closed dates only and assumes 09:15–15:30, so unusual hours need manual care. |
| Database and app | Confirm the project and .venv exist. Run the isolated tests below when checking software. Review Data health after starting the dashboard. | Tests pass and expected counts appear. If not, preserve the database and inspect the error before changing anything. |
| Watchlist | Configuration → Watchlist, one NSE:SYMBOL-EQ per line. Confirm the desired five symbols and save only if changes are intended. | Saved list matches your selection. Correct invalid symbols if rejected. |
| Historical warm-up | Charts → historical → symbol and 1 minute. Check dates and count for each symbol. If missing, decide whether to authorize history sync using the commands below. | At least 60 usable same-resolution rows are needed by setups, with more history for meaningful evaluation. If unavailable, check entitlement and available dates. |

~~~powershell
.\.venv\Scripts\python.exe scripts\fyers_login.py
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
~~~

The test suite uses temporary databases. Login changes the local token. The following example fetches and stores history, and may update existing matching FYERS rows. Choose an available past date range and repeat for each symbol that needs history. A short date range may be insufficient.

~~~powershell
.\.venv\Scripts\python.exe -m app.cli sync-intraday --symbol NSE:RELIANCE-EQ --resolution 1 --from-date 2026-12-01 --to-date 2026-12-18
~~~

## During the market

Open separate PowerShell windows in the project directory. Start these only after accepting the database writes described above.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

~~~powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
~~~

The API health page is http://127.0.0.1:8000/health and interactive API documentation is http://127.0.0.1:8000/docs. The dashboard prints its local address. If a port is busy, check the existing instance before starting another.

Start collection only when you choose to collect live data. The limit of 50 is an example and must be within your FYERS entitlement. The five-symbol database watchlist fits this batch.

~~~powershell
.\.venv\Scripts\python.exe -m app.research.collector --limit 50
~~~

For a larger list, --batch-index 1 selects the next batch. --watchlist data/watchlists/nse_watchlist.txt reads the file instead of the database list. Stop the first collector before switching. Keep your computer and internet connected. If the feed fails, check the local terminal and provider account status. Do not treat a connected message alone as proof of fresh data.

1. Data health → inspect feed timestamps, candle counts, gaps and unreliable volume. Wait for a completed candle and check that timestamps advance. If stale, check the collector and connection.
2. Scanner → Refresh scanner. Review quality, action, strategy and evidence. WAIT can mean no eligible setup or unvalidated evidence. NO TRADE can mean stale data or a risk limit. Refresh again before interpreting a result.
3. Configuration → review capital, risk limits, estimated costs and sectors. Save only deliberate changes. Scanner details show entry, stop, targets, quantity and net reward/risk for candidates. If a value looks wrong, stop and investigate.
4. Strategy analytics → choose symbol, strategy and resolution, then Run historical evaluation. This stores results. Review out-of-sample trades and costs. Zero trades means no evidence of profitability.
5. Paper trading is local simulation. The current entry UI can accept an unvalidated WAIT candidate. Avoid Simulate entry until the control gap is reviewed and resolved. If you later authorize paper entry after that review, use Scanner → select the eligible setup → Simulate entry and confirm the journal records it. Never interpret it as a broker order.

## After the market

1. Press Ctrl+C in the collector terminal. Confirm it exits and Data health no longer shows a fresh subscription. Remaining bars can be marked partial.
2. Review Data health for missing minutes, gaps and volume flags. Preserve the raw data. If gaps exist, document them and investigate before evaluation.
3. Paper trading → review positions and simulated orders and fills. Apply completed live candles for each symbol using the displayed button only if you intend to update the journal. It may close positions. If no valid candles exist, leave the journal unchanged and investigate.
4. Review performance and strategy reports. A manual simulated exit requires a fresh completed close, so it may fail after the session. Do not invent an exit price.
5. Stop the API and dashboard with Ctrl+C when finished. With all writers stopped, make a separate dated copy of the database, existing raw files and documentation to a location you control. Keep credentials private and avoid overwriting earlier backups. Verify the copy exists and has a plausible size.

## What ChatGPT Work can handle

| Task | What Work can do | When and successful result | If it fails |
|---|---|---|---|
| Inspect and explain | Read source and map inputs, outputs and gates | Before changes, produce a file-based explanation | Identify unavailable files |
| Test and diagnose | Run isolated tests, inspect read-only records and prepare diagnostics | Before relying on results, report reproducible findings | Separate test failures from missing live evidence |
| Review endpoints and data | Inspect routes, schema, counts and quality | During review, identify mismatches | Use isolated fixtures if real service is unavailable |
| Improve docs and dashboard | Draft documentation or propose a concrete fix | After review, show intended changes | Seek approval before source changes |
| Validate research | Prepare safe validation scripts and explain reports | Before using signals, distinguish real and synthetic data | Report missing history and evidence |

## What you must do

The tables and daily steps above cover account access, authentication, watchlist, calendar, startup, data review, journal and backup. You must also approve proposed configuration or source changes before they are applied. You decide whether to trade manually in Groww and accept the financial risk. This application cannot establish real-world profitability. No manual trade is required for research. If unsure, keep the system in research mode.
