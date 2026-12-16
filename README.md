# BharatTrade AI

Free, local-first Indian equity market research and signal platform. This starter milestone imports **end-of-day NSE equity data** from the public `tejhq/indian-markets` Hugging Face dataset into SQLite and Parquet, validates it, and exposes read-only FastAPI endpoints.

**This is not a live intraday feed and does not place orders.** The API reports `live_data_available: false` until a separately verified, permitted live feed is implemented.

## Milestone 1 scope
- Download an annual NSE Parquet file from `tejhq/indian-markets`.
- Import NSE equity series `EQ`, `BE`, `BZ`.
- Validate OHLCV rows.
- Maintain a local SQLite database.
- Expose health, market status, instruments and daily bars endpoints.
- Include a small pytest suite.

Source data is end-of-day Bhavcopy-derived data. Review source data terms before redistribution or commercial use:
- https://github.com/tejhq/tej-bazaar
- https://huggingface.co/datasets/tejhq/indian-markets

## Requirements
- Windows 10/11
- Python 3.12 (recommended)
- Git
- Internet connection for the initial public dataset download

## 1. Create the GitHub repository
On GitHub, create a **Public** repository named `BharatTrade-AI` (Private is also fine). Do not initialize it with README, `.gitignore`, or license.

Extract this ZIP to `D:\Projects\BharatTrade-AI`. Then:

```powershell
cd D:\Projects\BharatTrade-AI
git init
git branch -M main
git add .
git commit -m "chore: initialize BharatTrade AI data foundation"
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/BharatTrade-AI.git
git push -u origin main
```
Replace `YOUR_GITHUB_USERNAME` with your GitHub username.

## 2. Create the Python environment
```powershell
cd D:\Projects\BharatTrade-AI
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation for this terminal session:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 3. Initialize and import
```powershell
python -m app.cli init-db
python -m app.cli sync-eod --year 2026
```
You can import another year with `--year 2025`. The dataset may omit the current month in its public snapshot. The command reports the newest date actually present and never fabricates intraday candles.

## 4. Start the API
```powershell
uvicorn app.main:app --reload
```
Open:
- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/api/v1/market/status
- http://127.0.0.1:8000/api/v1/instruments
- http://127.0.0.1:8000/docs

Example: `http://127.0.0.1:8000/api/v1/bars/RELIANCE?limit=20`

## 5. Run tests
```powershell
pytest -q
```

## Endpoints
| Endpoint | Purpose |
|---|---|
| `GET /health` | Application health |
| `GET /api/v1/market/status` | Latest imported date and data mode |
| `GET /api/v1/instruments` | Imported NSE symbols |
| `GET /api/v1/bars/{symbol}` | Daily EOD bars |

## Current limitations
- Daily EOD data only; no 1m/5m/15m/30m candles yet.
- No live feed and no Groww API connected.
- No broker order placement.
- Historical universe membership does not imply liquidity or suitability for intraday trading.

## Safety boundary
This is a read-only research application. Future signals must include source timestamp, data freshness, rationale, stop-loss, risk/reward and explicit `NO TRADE` states for stale or insufficient data.
