"""Isolated synthetic integration checks."""
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import pytest
import app.db as db
from app.research.schema import upgrade
from app.research import settings,paper
from app.research.market import candles
from app.research.models import evaluate,monitor
from app.research.strategies import Setup

IST=ZoneInfo("Asia/Kolkata")

@pytest.fixture
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DATABASE_PATH",tmp_path/"test.db")
    monkeypatch.setattr(db,"ensure_directories",lambda:None)
    monkeypatch.setattr("app.research.schema.DATA_DIR",tmp_path)
    upgrade()

def test_source_separation_and_gaps(database):
    t=int(datetime(2026,12,21,9,15,tzinfo=IST).timestamp())
    with db.connect() as c:
        for ts,source in [(t,"fyers"),(t+60,"fyers_websocket"),(t+120,"fyers")]:
            c.execute("""INSERT INTO intraday_bars(symbol,exchange,resolution,candle_time,open,high,low,close,volume,source)
              VALUES ('NSE:TEST-EQ','NSE',1,?,100,102,99,101,100,?)""",(ts,source))
    f=candles("NSE:TEST-EQ",1,"historical")
    assert len(f)==2 and f.gap_detected.iloc[-1]==1
    assert candles("NSE:TEST-EQ",5,"live").empty

def test_kill_switch_and_controls(database):
    settings.set_lock(True)
    s=Setup("NSE:TEST-EQ","ema_trend",1,1000,100,95,110,115,2,60,"weak_bullish","test","good",20,2,80)
    with pytest.raises(ValueError,match="Kill switch"): paper.enter(s,1001)
    settings.set_lock(False)
    assert settings.costs().stt>0
    settings.put("sectors",{"NSE:TEST-EQ":"BANK"})
    assert settings.sector_used("NSE:TEST-EQ",[dict(symbol="NSE:OTHER-EQ",entry=100,quantity=5)])==500

def test_model_evaluation_and_drift(database):
    rng=np.random.default_rng(42); n=800
    c=100*np.exp(np.cumsum(rng.normal(0,.003,n)))
    base=int(datetime(2026,12,1,9,15,tzinfo=IST).timestamp())
    times=[base+(i//200)*86400+(i%200)*60 for i in range(n)]
    f=pd.DataFrame(dict(candle_time=times,open=c*.999,high=c*1.004,low=c*.996,close=c,
      volume=rng.integers(1000,5000,n),volume_reliable=1,
      session=[str(i//200) for i in range(n)],minute=np.arange(n)%200))
    result=evaluate(f)
    assert len(result["folds"])==3
    assert monitor(result["model_id"],f)["observations"]>=50

def test_dashboard_pages(database):
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_file(str(__import__("pathlib").Path(__file__).resolve().parents[1]/"dashboard.py"),default_timeout=30).run()
    assert not app.exception
    for page in ["Scanner","Charts","Paper trading","Strategy analytics","Data health","Configuration"]:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, page
