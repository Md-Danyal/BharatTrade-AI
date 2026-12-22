"""Market calendar and read-only candle access."""
from datetime import datetime, time
from zoneinfo import ZoneInfo
import pandas as pd
from app.db import connect

IST=ZoneInfo("Asia/Kolkata")
OPEN=time(9,15)
CLOSE=time(15,30)

def clock(now=None):
    now=(now or datetime.now(IST)).astimezone(IST)
    with connect() as c:
        row=c.execute("SELECT is_open,note FROM market_sessions WHERE date=?",(str(now.date()),)).fetchone()
    trading=bool(row["is_open"]) if row else now.weekday()<5
    state="closed" if not trading else "pre_open" if now.time()<OPEN else "open" if now.time()<CLOSE else "closed"
    return {"timestamp":now.isoformat(),"state":state,"calendar":"override" if row else "weekday_estimate",
            "note":row["note"] if row else "Exchange holidays require calendar overrides."}

def candles(symbol, resolution=1, source="historical", limit=1000):
    if resolution not in (1,5) or source not in ("historical","live"):
        raise ValueError("Invalid source or resolution")
    table="intraday_bars" if source=="historical" else "live_intraday_bars"
    base=resolution if source=="historical" else 1
    columns="*, 0 AS is_partial, 1 AS volume_reliable, 0 AS gap_detected" if source=="historical" else "*"
    source_filter=" AND source='fyers'" if source=="historical" else ""
    with connect() as c:
        f=pd.read_sql_query(f"SELECT {columns} FROM {table} WHERE symbol=? AND exchange='NSE' AND resolution=?{source_filter} ORDER BY candle_time DESC LIMIT ?",
                            c,params=(symbol,base, min(limit*(resolution if source=="live" else 1)+10,100000)))
    if f.empty: return f
    f=f.sort_values("candle_time").reset_index(drop=True)
    dt=pd.to_datetime(f.candle_time,unit="s",utc=True).dt.tz_convert(IST)
    f["session"]=dt.dt.strftime("%Y-%m-%d")
    f["minute"]=dt.dt.hour*60+dt.dt.minute-555
    f=f[(f.minute>=0)&(f.minute<375)].copy()
    if source=="live" and resolution==5 and not f.empty:
        f["bucket"]=f.candle_time-(f.minute%5)*60
        rows=[]
        for (session,bucket),g in f.groupby(["session","bucket"],sort=True):
            # Require every real minute and mark incomplete groups as partial.
            complete=len(g)==5 and list(g.candle_time)==list(range(int(bucket),int(bucket)+300,60))
            rows.append(dict(symbol=symbol,candle_time=int(bucket),session=session,minute=int(g.minute.iloc[0]//5*5),
              open=g.open.iloc[0],high=g.high.max(),low=g.low.min(),close=g.close.iloc[-1],
              volume=g.volume.sum(),is_partial=int(not complete or g.is_partial.any()),
              volume_reliable=int(complete and g.volume_reliable.all()),gap_detected=int(not complete or g.gap_detected.any()),
              source="fyers_websocket_aggregated"))
        f=pd.DataFrame(rows)
    if not f.empty:
        same=f.session.eq(f.session.shift())
        missing=same & f.candle_time.diff().gt(resolution*60)
        f.loc[missing,"gap_detected"]=1
        f.loc[missing,"volume_reliable"]=0
    return f.tail(limit).reset_index(drop=True)

def quality(f, now=None, resolution=1, source="live"):
    if f.empty: return "missing",False
    r=f.iloc[-1]
    now=int(datetime.now(IST).timestamp()) if now is None else int(now)
    age=now-(int(r.candle_time)+resolution*60)
    fresh=0<=age<=max(120,resolution*90) and source=="live"
    good=not bool(r.is_partial) and not bool(r.gap_detected)
    return ("good" if good else "degraded"),fresh

def higher_alignment(f,base_minutes=1):
    # Only completed five-minute groups may contribute to a lower timeframe row.
    f=f.copy()
    if f.empty: return f
    f["higher_direction"]=0
    span=base_minutes*(5 if base_minutes==1 else 3)
    closes=[]; end=[]
    for session,g in f.groupby("session",sort=True):
        for bucket,b in g.groupby(g.minute//span,sort=True):
            expected=list(range(int(bucket)*span,int(bucket)*span+span,base_minutes))
            if list(b.minute)==expected and not b.is_partial.any():
                closes.append(float(b.close.iloc[-1])); end.append((int(b.candle_time.iloc[-1])+base_minutes*60,session))
    if closes:
        s=pd.Series(closes)
        dirs=(s.ewm(span=9,adjust=False,min_periods=9).mean()-s.ewm(span=20,adjust=False,min_periods=20).mean()).apply(lambda x: 1 if x>0 else -1 if x<0 else 0)
        lookup={t:int(d) for (t,_),d in zip(end,dirs)}
        last=0; session=None
        for i,r in f.iterrows():
            if r.session!=session: last=0; session=r.session
            if int(r.candle_time)+base_minutes*60 in lookup: last=lookup[int(r.candle_time)+base_minutes*60]
            f.at[i,"higher_direction"]=last
    return f
