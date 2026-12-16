import sqlite3
from contextlib import contextmanager
from app.config import DATABASE_PATH, ensure_directories

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS instruments (
    symbol TEXT NOT NULL, series TEXT NOT NULL, isin TEXT, company_name TEXT,
    exchange TEXT NOT NULL DEFAULT 'NSE', latest_data_date TEXT,
    PRIMARY KEY (symbol, series, exchange)
);
CREATE TABLE IF NOT EXISTS daily_bars (
    symbol TEXT NOT NULL, series TEXT NOT NULL, trade_date TEXT NOT NULL,
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
    last_price REAL, prev_close REAL, volume INTEGER NOT NULL, turnover REAL,
    trades INTEGER, source TEXT NOT NULL DEFAULT 'tejhq_indian_markets',
    PRIMARY KEY (symbol, series, trade_date)
);
CREATE INDEX IF NOT EXISTS idx_daily_bars_symbol_date ON daily_bars(symbol, trade_date);
CREATE TABLE IF NOT EXISTS ingestion_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, year INTEGER NOT NULL,
    started_at TEXT NOT NULL, completed_at TEXT, rows_seen INTEGER NOT NULL DEFAULT 0,
    rows_imported INTEGER NOT NULL DEFAULT 0, rows_rejected INTEGER NOT NULL DEFAULT 0,
    latest_trade_date TEXT, status TEXT NOT NULL, message TEXT
);
"""

@contextmanager
def connect():
    ensure_directories()
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
