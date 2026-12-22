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

CREATE TABLE IF NOT EXISTS intraday_bars (
    symbol TEXT NOT NULL,
    exchange TEXT NOT NULL DEFAULT 'NSE',
    resolution INTEGER NOT NULL CHECK (resolution IN (1, 5)),
    candle_time INTEGER NOT NULL,
    open REAL NOT NULL CHECK (open > 0),
    high REAL NOT NULL CHECK (high > 0),
    low REAL NOT NULL CHECK (low > 0),
    close REAL NOT NULL CHECK (close > 0),
    volume INTEGER NOT NULL CHECK (volume >= 0),
    source TEXT NOT NULL DEFAULT 'fyers',
    ingested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CHECK (high >= low),
    CHECK (high >= open AND high >= close),
    CHECK (low <= open AND low <= close),

    PRIMARY KEY (symbol, exchange, resolution, candle_time)
);

CREATE INDEX IF NOT EXISTS idx_intraday_bars_symbol_time
ON intraday_bars(symbol, candle_time);

CREATE INDEX IF NOT EXISTS idx_intraday_bars_time
ON intraday_bars(candle_time);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, year INTEGER NOT NULL,
    started_at TEXT NOT NULL, completed_at TEXT, rows_seen INTEGER NOT NULL DEFAULT 0,
    rows_imported INTEGER NOT NULL DEFAULT 0, rows_rejected INTEGER NOT NULL DEFAULT 0,
    latest_trade_date TEXT, status TEXT NOT NULL, message TEXT
);

CREATE TABLE IF NOT EXISTS live_intraday_bars (
    symbol TEXT NOT NULL,
    exchange TEXT NOT NULL DEFAULT 'NSE',
    resolution INTEGER NOT NULL DEFAULT 1
        CHECK (resolution = 1),
    candle_time INTEGER NOT NULL,

    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume INTEGER NOT NULL DEFAULT 0,

    tick_count INTEGER NOT NULL DEFAULT 0,
    first_event_time INTEGER,
    last_event_time INTEGER,

    is_partial INTEGER NOT NULL DEFAULT 0
        CHECK (is_partial IN (0, 1)),
    volume_reliable INTEGER NOT NULL DEFAULT 0
        CHECK (volume_reliable IN (0, 1)),
    gap_detected INTEGER NOT NULL DEFAULT 0
        CHECK (gap_detected IN (0, 1)),

    source TEXT NOT NULL DEFAULT 'fyers_websocket',
    ingested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (symbol, exchange, resolution, candle_time),

    CHECK (high >= low),
    CHECK (high >= open AND high >= close),
    CHECK (low <= open AND low <= close)
);

CREATE INDEX IF NOT EXISTS idx_live_intraday_symbol_time
ON live_intraday_bars(symbol, candle_time);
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
