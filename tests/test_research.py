"""Synthetic fixtures only. Never use the production database."""
from datetime import datetime
from zoneinfo import ZoneInfo
import sqlite3
import pandas as pd
import numpy as np
import pytest
import app.db as db
from app.research.schema import upgrade
from app.research.features import features
from app.research.costs import Costs
from app.research.risk import Risk,size,rejection
from app.research.backtest import exit_bar,metrics,walk_forward
from app.research.live import LiveEngine
from app.research.market import candles,quality
from app.research.strategies import setups,Setup
from app.research import paper

IST=ZoneInfo("Asia/Kolkata")

@pytest.fixture
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DATABASE_PATH",tmp_path/"test.db")
    monkeypatch.setattr(db,"ensure_directories",lambda:None)
    monkeypatch.setattr("app.research.schema.DATA_DIR",tmp_path)
    upgrade()
    return tmp_path

def frame(n=180):
    start=int(datetime(2026,12,21,9,15,tzinfo=IST).timestamp())
    c=100+np.arange(n)*.1+np.sin(np.arange(n)/4)*.15
    return pd.DataFrame(dict(candle_time=start+np.arange(n)*60,open=c-.03,high=c+.12,low=c-.15,close=c,
      volume=np.full(n,1000),session=["2026-12-21"]*n,minute=np.arange(n),
      is_partial=0,gap_detected=0,volume_reliable=1,average_daily_value=100000000))

def test_schema_idempotent(database):
    upgrade()
    with db.connect() as c:
        assert c.execute("SELECT count(*) FROM paper_portfolios").fetchone()[0]==1
        assert c.execute("SELECT count(*) FROM intraday_bars").fetchone()[0]==0

def test_features_are_causal():
    f=frame()
    a,b=features(f),features(f.iloc[:100])
    for k in ["ema20","rsi","atr","adx","vwap","support","supertrend"]:
        assert np.allclose(a[k].iloc[:100],b[k],equal_nan=True)
    assert a.rsi.dropna().between(0,100).all()

def test_cost_and_size():
    c=Costs()
    assert c.fees(100,101,100,1)>0
    assert c.fill(100,1)>100>c.fill(100,-1)
    r=Risk()
    assert size(r,100,95,1)>0
    assert size(r,100,105,1)==0
    assert size(r,100,105,-1)>0
    assert rejection(r,daily_net=-2000,rr=2)=="Daily loss lockout"
    assert rejection(r,rr=2,fresh=False)

def test_exit_ambiguity_and_gaps():
    bar=pd.Series(dict(open=100,high=110,low=90))
    assert exit_bar(bar,1,95,105)==(95,"stop")
    assert exit_bar(bar,-1,105,95)==(105,"stop")
    assert exit_bar(pd.Series(dict(open=90,high=100,low=89)),1,95,105)==(90,"stop_gap")
    assert exit_bar(pd.Series(dict(open=110,high=112,low=100)),1,95,105)==(105,"target")

def test_stale_and_insufficient():
    f=features(frame())
    assert setups(f,"NSE:TEST-EQ",100,False,"good")==[]
    assert setups(f,"NSE:TEST-EQ",100,True,"degraded")==[]
    assert quality(f,now=int(f.candle_time.iloc[-1])+1000)[1] is False

def test_tick_separation_and_order(database):
    e=LiveEngine(gap_seconds=15)
    t=int(datetime(2026,12,21,9,15,tzinfo=IST).timestamp())
    def tick(ts,price,vol):
        return dict(symbol="NSE:TEST-EQ",exchange_feed_time=ts,
          received_at_ist=datetime.fromtimestamp(ts,IST).isoformat(),ltp=price,volume_traded_today=vol)
    e.process(tick(t,100,100)); e.process(tick(t+1,101,102))
    e.process(tick(t+1,101,102)); e.process(tick(t,99,99))
    e.process(tick(t+60,102,120)); e.finalize(t+100)
    assert e.stats["duplicate"]==1 and e.stats["out_of_order"]==1
    with db.connect() as c:
        assert c.execute("SELECT count(*) FROM intraday_bars").fetchone()[0]==0
        row=c.execute("SELECT * FROM live_intraday_bars").fetchone()
        assert row["high"]==101 and row["volume"]==2
        assert row["volume_reliable"]==0

def test_reset_and_interruption(database):
    e=LiveEngine()
    t=int(datetime(2026,12,21,9,15,tzinfo=IST).timestamp())
    for dt,v in [(0,100),(1,110),(2,5)]:
        e.process(dict(symbol="NSE:TEST-EQ",exchange_feed_time=t+dt,
          received_at_ist=datetime.fromtimestamp(t+dt,IST).isoformat(),ltp=100,volume_traded_today=v))
    e.interrupt("test_disconnect")
    e.finalize(t+100)
    with db.connect() as c:
        r=c.execute("SELECT * FROM live_intraday_bars").fetchone()
        assert r["gap_detected"]==1 and r["volume_reliable"]==0
        events={r[0] for r in c.execute("SELECT event FROM quality_events")}
        assert {"test_disconnect","volume_reset"}<=events

def test_paper_lifecycle(database):
    s=Setup("NSE:TEST-EQ","ema_trend",1,1000,100,95,110,115,2,60,"weak_bullish","test","good",20,2,80)
    pid=paper.enter(s,1001)
    assert paper.positions()[0]["id"]==pid
    assert paper.close_position(pid,105,1060)>0
    assert paper.performance()["trades"]==1
    with pytest.raises(ValueError): paper.close_position(pid,105,1061)

def test_walk_forward_and_metrics():
    report=walk_forward(frame(240),"NSE:TEST-EQ","ema_trend",folds=2)
    assert len(report["folds"])==2
    assert report["validation"] in ("positive_evidence","insufficient_evidence")
    assert metrics([])["trades"]==0

def test_api(database):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        assert client.get("/health").json()["order_execution"] is False
        assert client.get("/api/v1/research/status").status_code==200
        assert client.get("/api/v1/research/strategies").status_code==200
        assert client.put("/api/v1/research/watchlist",json={"symbols":["invalid"]}).status_code==400
        assert client.get("/api/v1/research/quality").status_code==200
