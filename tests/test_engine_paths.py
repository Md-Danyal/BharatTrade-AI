"""Synthetic end-to-end paths for signals, paper exits and point-in-time data."""
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
import pytest
import app.db as db
from app.research.schema import upgrade
from app.research.features import features
from app.research.strategies import setups,Setup
from app.research.universe import annotate,Filters
from app.research import paper

@pytest.fixture
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DATABASE_PATH",tmp_path/"test.db")
    monkeypatch.setattr(db,"ensure_directories",lambda:None)
    monkeypatch.setattr("app.research.schema.DATA_DIR",tmp_path)
    upgrade()

@pytest.mark.parametrize("direction",[1,-1])
def test_directional_setup(direction):
    n=100
    c=100+direction*np.arange(n)*.1
    f=pd.DataFrame(dict(open=c,high=c+1,low=c-1,close=c,volume=1000,
      session="2026-12-21",minute=np.arange(n),volume_reliable=1,average_daily_value=100000000))
    f=features(f)
    i=f.index[-1]
    for k,v in dict(ema20=c[-1]-direction,ema50=c[-1]-2*direction,adx=30.,atr=10.,
      macd=direction,macd_signal=0.,rsi=60. if direction==1 else 40.,vol_expansion=1.,
      relative_volume=2.,vwap=c[-1]-direction).items(): f.loc[i,k]=v
    out=setups(f,"NSE:TEST-EQ",1000,True,"good",minute=99,min_rr=1.)
    assert any(s.strategy=="ema_trend" and s.direction==direction for s in out)

def test_point_in_time_liquidity(database):
    start=datetime(2026,11,1)
    with db.connect() as c:
        for i in range(22):
            day=(start+timedelta(days=i)).date().isoformat()
            c.execute("""INSERT INTO daily_bars(symbol,series,trade_date,open,high,low,close,volume)
              VALUES ('TEST','EQ',?,100,100,100,?,1000)""",(day,100 if i<21 else 10000))
    f=annotate(pd.DataFrame({"session":["2026-11-21","2026-11-22"],"close":[100,100]}),"NSE:TEST-EQ")
    assert f.average_daily_value.iloc[0]==100000
    assert f.average_daily_value.iloc[1]==100000
    assert Filters(min_average_daily_value=90000).accepts(f.iloc[0])

def test_paper_target_and_trailing(database):
    s=Setup("NSE:TEST-EQ","ema_trend",1,1000,100,90,120,130,2,60,"weak_bullish","test","good",20,2,80)
    pid=paper.enter(s,1001)
    bars=pd.DataFrame([dict(candle_time=1020,open=110,high=121,low=105,close=119,minute=10),
                       dict(candle_time=1080,open=120,high=131,low=115,close=130,minute=11)])
    paper.mark("NSE:TEST-EQ",bars)
    row=paper.positions()[0]
    assert row["id"]==pid and row["closed"] is not None and row["net"]>0
