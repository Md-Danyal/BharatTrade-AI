from datetime import datetime, timezone
from pathlib import Path
import shutil
import pandas as pd

from app.config import DATA_DIR, ensure_directories
from app.db import connect, init_db
from app.data.tej_bazaar import download_nse_year

SOURCE = "tejhq_indian_markets"
ALLOWED_SERIES = {"EQ", "BE", "BZ"}
REQUIRED_COLUMNS = {"date", "symbol", "series", "open", "high", "low", "close", "volume"}

def validate_frame(frame: pd.DataFrame):
    missing = REQUIRED_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")
    df = frame.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["symbol"] = df["symbol"].astype("string").str.strip().str.upper()
    df["series"] = df["series"].astype("string").str.strip().str.upper()
    valid = (
        df["date"].notna() & df["symbol"].notna() & df["symbol"].ne("")
        & df["series"].isin(ALLOWED_SERIES)
        & df["open"].gt(0) & df["high"].gt(0) & df["low"].gt(0)
        & df["close"].gt(0) & df["volume"].ge(0)
        & df["high"].ge(df[["open", "close", "low"]].max(axis=1))
        & df["low"].le(df[["open", "close", "high"]].min(axis=1))
    )
    rejected = int((~valid).sum())
    df = df.loc[valid].drop_duplicates(["symbol", "series", "date"], keep="last").copy()
    return df, rejected

def sync_eod_year(year: int) -> dict:
    ensure_directories()
    init_db()
    started = datetime.now(timezone.utc).isoformat()
    raw_dir = DATA_DIR / "raw" / "nse"
    source_path = download_nse_year(year, raw_dir)
    stable_path = raw_dir / f"nse_{year}.parquet"
    if source_path.resolve() != stable_path.resolve():
        shutil.copy2(source_path, stable_path)

    frame = pd.read_parquet(stable_path)
    rows_seen = len(frame)
    valid, rejected = validate_frame(frame)
    if valid.empty:
        raise ValueError("No valid NSE equity rows found in downloaded dataset.")

    for col in ["isin", "name", "last", "prev_close", "turnover", "trades"]:
        if col not in valid.columns:
            valid[col] = None

    latest_date = str(valid["date"].max())
    completed = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        conn.execute(
            """INSERT INTO ingestion_runs
            (source, year, started_at, rows_seen, rows_rejected, latest_trade_date, status)
            VALUES (?, ?, ?, ?, ?, ?, 'running')""",
            (SOURCE, year, started, rows_seen, rejected, latest_date),
        )
        run_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        bar_rows, instruments = [], {}
        for row in valid.itertuples(index=False):
            symbol, series, date = str(row.symbol), str(row.series), str(row.date)
            def opt_float(value):
                return None if pd.isna(value) else float(value)
            isin = None if pd.isna(row.isin) else str(row.isin)
            name = None if pd.isna(row.name) else str(row.name)
            instruments[(symbol, series)] = (symbol, series, isin, name, latest_date)
            trades = None if pd.isna(row.trades) else int(row.trades)
            bar_rows.append((
                symbol, series, date, float(row.open), float(row.high),
                float(row.low), float(row.close), opt_float(row.last),
                opt_float(row.prev_close), int(row.volume), opt_float(row.turnover),
                trades, SOURCE
            ))

        conn.executemany(
            """INSERT INTO daily_bars
            (symbol, series, trade_date, open, high, low, close, last_price,
             prev_close, volume, turnover, trades, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, series, trade_date) DO UPDATE SET
            open=excluded.open, high=excluded.high, low=excluded.low,
            close=excluded.close, last_price=excluded.last_price,
            prev_close=excluded.prev_close, volume=excluded.volume,
            turnover=excluded.turnover, trades=excluded.trades, source=excluded.source""",
            bar_rows,
        )
        conn.executemany(
            """INSERT INTO instruments
            (symbol, series, isin, company_name, exchange, latest_data_date)
            VALUES (?, ?, ?, ?, 'NSE', ?)
            ON CONFLICT(symbol, series, exchange) DO UPDATE SET
            isin=COALESCE(excluded.isin, instruments.isin),
            company_name=COALESCE(excluded.company_name, instruments.company_name),
            latest_data_date=excluded.latest_data_date""",
            list(instruments.values()),
        )
        conn.execute(
            """UPDATE ingestion_runs SET completed_at=?, rows_imported=?,
            status='success', message='Historical EOD import completed' WHERE id=?""",
            (completed, len(bar_rows), run_id),
        )

    return {
        "source": SOURCE, "year": year, "rows_seen": rows_seen,
        "rows_imported": len(bar_rows), "rows_rejected": rejected,
        "latest_trade_date": latest_date, "file": str(stable_path),
        "data_type": "daily_eod", "live_data_available": False,
    }
