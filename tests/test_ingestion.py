"""FYERS response validation with synthetic test data."""
from datetime import datetime
from zoneinfo import ZoneInfo
import app.db as db
from app.research.schema import upgrade
from app.services import fyers_intraday

def test_history_dedup_and_session(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DATABASE_PATH",tmp_path/"test.db")
    monkeypatch.setattr(db,"ensure_directories",lambda:None)
    monkeypatch.setattr("app.research.schema.DATA_DIR",tmp_path)
    upgrade()
    t=int(datetime(2024,1,2,9,15,tzinfo=ZoneInfo("Asia/Kolkata")).timestamp())
    bar=[t,100,102,99,101,1000]
    class Client:
        def history(self,data):
            return {"s":"ok","candles":[bar,bar,[t+60,100,90,99,101,1000],[t-86400,100,102,99,101,1000]]}
    monkeypatch.setattr(fyers_intraday,"_get_fyers_client",lambda:Client())
    result=fyers_intraday.sync_intraday("NSE:TEST-EQ",1,"2024-01-02","2024-01-02")
    assert result["inserted"]==1 and result["rejected"]==3
    with db.connect() as c:
        assert c.execute("SELECT count(*) FROM intraday_bars").fetchone()[0]==1
        assert c.execute("SELECT count(*) FROM live_intraday_bars").fetchone()[0]==0
