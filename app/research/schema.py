"""Additive research schema. Existing market tables remain untouched."""
from app.db import init_db, connect
from app.config import DATA_DIR

DDL = """
CREATE TABLE IF NOT EXISTS research_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS watchlist (symbol TEXT PRIMARY KEY, priority INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS feed_state (symbol TEXT PRIMARY KEY, subscribed INTEGER NOT NULL, last_event INTEGER, ticks INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS quality_events (id INTEGER PRIMARY KEY, symbol TEXT, event TEXT NOT NULL, at INTEGER NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS strategy_versions (name TEXT NOT NULL, version TEXT NOT NULL, PRIMARY KEY(name,version));
CREATE TABLE IF NOT EXISTS signals (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, strategy TEXT NOT NULL, at INTEGER NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS backtest_runs (id INTEGER PRIMARY KEY, at INTEGER NOT NULL, strategy TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS backtest_trades (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES backtest_runs(id), payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS paper_portfolios (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, capital REAL NOT NULL CHECK(capital > 0));
CREATE TABLE IF NOT EXISTS paper_positions (id INTEGER PRIMARY KEY, portfolio_id INTEGER NOT NULL REFERENCES paper_portfolios(id), symbol TEXT NOT NULL, direction TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0), entry REAL NOT NULL, stop REAL NOT NULL, target REAL NOT NULL, opened INTEGER NOT NULL, closed INTEGER, exit REAL, net REAL, strategy TEXT NOT NULL, last_mark INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS paper_orders (id INTEGER PRIMARY KEY, position_id INTEGER NOT NULL REFERENCES paper_positions(id), kind TEXT NOT NULL, direction INTEGER NOT NULL, quantity INTEGER NOT NULL, created INTEGER NOT NULL, status TEXT NOT NULL, UNIQUE(position_id,kind));
CREATE TABLE IF NOT EXISTS paper_fills (order_id INTEGER PRIMARY KEY REFERENCES paper_orders(id), price REAL NOT NULL, quantity INTEGER NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS paper_ledger (position_id INTEGER PRIMARY KEY REFERENCES paper_positions(id), initial_stop REAL NOT NULL, target2 REAL NOT NULL, costs TEXT NOT NULL, fees REAL NOT NULL DEFAULT 0, exit_reason TEXT, target_seen INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS risk_events (id INTEGER PRIMARY KEY, at INTEGER NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_versions (id INTEGER PRIMARY KEY, at INTEGER NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_evaluations (id INTEGER PRIMARY KEY, model_id INTEGER REFERENCES model_versions(id), at INTEGER NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS market_sessions (date TEXT PRIMARY KEY, is_open INTEGER NOT NULL, note TEXT);
CREATE INDEX IF NOT EXISTS idx_signals_time ON signals(at);
CREATE INDEX IF NOT EXISTS idx_paper_open ON paper_positions(portfolio_id,closed);
CREATE INDEX IF NOT EXISTS idx_quality_time ON quality_events(at);
"""

def upgrade():
    """Create research tables idempotently."""
    init_db()
    with connect() as conn:
        conn.executescript(DDL)
        if "target_seen" not in {r["name"] for r in conn.execute("PRAGMA table_info(paper_ledger)")}:
            conn.execute("ALTER TABLE paper_ledger ADD COLUMN target_seen INTEGER NOT NULL DEFAULT 0")
        conn.execute("INSERT OR IGNORE INTO paper_portfolios(name,capital) VALUES ('default',100000)")
        conn.execute("INSERT OR IGNORE INTO research_settings VALUES ('risk','{}')")

        path=DATA_DIR/"watchlists"/"nse_watchlist.txt"
        if path.exists() and not conn.execute("SELECT 1 FROM research_settings WHERE key='watchlist_initialized'").fetchone():
            if not conn.execute("SELECT 1 FROM watchlist LIMIT 1").fetchone():
                symbols=list(dict.fromkeys(line.strip().upper() for line in path.read_text(encoding="utf-8").splitlines()
                  if line.strip().upper().startswith("NSE:") and line.strip().upper().endswith("-EQ")))
                conn.executemany("INSERT OR IGNORE INTO watchlist(symbol,priority) VALUES (?,?)",[(s,i) for i,s in enumerate(symbols)])
            conn.execute("INSERT INTO research_settings VALUES ('watchlist_initialized','true')")
