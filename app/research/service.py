"""Shared scanner and analysis services for the API and dashboard."""
from dataclasses import asdict
from datetime import datetime
from zoneinfo import ZoneInfo
import json
from app.db import connect
from app.research.market import candles,quality,higher_alignment,clock
from app.research.features import features
from app.research.strategies import setups,REGISTRY
from app.research.paper import risk_config,positions
from app.research.backtest import walk_forward
from app.research.risk import rejection,size,trade_economics
from app.research import settings

IST=ZoneInfo("Asia/Kolkata")

def analyse(symbol,resolution=1,source="live"):
    f=candles(symbol,resolution,source,2000)
    if f.empty: return f,"missing",False
    q,fresh=quality(f,resolution=resolution,source=source)
    if source=="live" and len(f)<100:
        past=candles(symbol,resolution,"historical",2000)
        if not past.empty:
            import pandas as pd
            past=past[past.candle_time<int(f.candle_time.iloc[0])]
            f=pd.concat([past,f],ignore_index=True)
    f=f[(f.is_partial==0)&(f.gap_detected==0)].reset_index(drop=True)
    if f.empty: return f,"degraded",False
    from app.research.universe import annotate
    f=annotate(f,symbol)
    f=features(f)
    f=higher_alignment(f,resolution)
    return f,q,fresh

def fingerprint(risk,costs):
    return {"risk":asdict(risk),"costs":asdict(costs),"filters":asdict(settings.filters()),"version":"1.0"}

def scan(symbols,resolution=1,source="live",enabled=None):
    risk=risk_config(); costs=settings.costs(); out=[]
    if enabled is None: enabled=settings.get("strategies",list(REGISTRY))
    now=int(datetime.now(IST).timestamp())
    state=settings.risk_state(now)
    market_open=clock()["state"]=="open"
    lock=settings.locked()
    with connect() as c:
        observed={r[0] for r in c.execute("SELECT symbol FROM feed_state WHERE subscribed=1 AND last_event BETWEEN ? AND ?",(now-120,now))}
    opened=[p for p in positions() if p["closed"] is None]
    used=sum(p["entry"]*p["quantity"] for p in opened)
    with connect() as c:
        reports=[(r["strategy"],json.loads(r["payload"])) for r in c.execute("SELECT strategy,payload FROM backtest_runs ORDER BY id DESC")]
    latest={}
    for name,payload in reports:
        key=(payload.get("symbol"),payload.get("resolution"),name)
        if key not in latest: latest[key]=payload
    for symbol in symbols:
        if source=="live" and symbol not in observed:
            out.append(dict(symbol=symbol,action="NO TRADE",quality="missing or stale",fresh=False,timestamp=None,reason="No fresh subscribed feed"))
            continue
        f,q,fresh=analyse(symbol,resolution,source)
        ts=int(f.candle_time.iloc[-1]) if not f.empty else None
        candidates=setups(f,symbol,ts+resolution*60 if ts else 0,fresh and market_open,q,
                          costs=costs,enabled=enabled,minute=int(f.minute.iloc[-1]) if not f.empty else 0,min_rr=risk.min_rr,filters=settings.filters(),risk=risk)
        if not candidates:
            out.append(dict(symbol=symbol,action="NO TRADE" if not fresh or q!="good" or not market_open else "WAIT",
                            quality=q,fresh=fresh,timestamp=ts,reason="No eligible setup"))
        for setup in candidates:
            item=asdict(setup)
            report=latest.get((symbol,resolution,setup.strategy),{})
            valid=report.get("validation")=="positive_evidence" and report.get("directional",{}).get(str(setup.direction),{}).get("validation")=="positive_evidence" and report.get("configuration")==fingerprint(risk,costs)
            qty=size(risk,setup.entry,setup.stop,setup.direction,available=risk.capital*risk.max_utilization-used,sector_used=settings.sector_used(symbol,opened),costs=costs)
            econ=trade_economics(setup.entry,setup.stop,setup.target1,setup.direction,qty,costs)
            item.update(suggested_quantity=qty,risk_amount=econ["risk"],estimated_cost=econ["cost"],net_rr=econ["rr"])
            reason="Kill switch enabled" if lock else "Insufficient capital or risk allowance" if not qty else rejection(risk,**state,rr=econ["rr"],spread_bps=costs.spread_bps)
            item["validation"]="positive_evidence" if valid else "unvalidated"
            item["historical_statistics"]=report.get("out_of_sample") if report else None
            item["directional_evidence"]=report.get("directional",{}).get(str(setup.direction)) if report else None
            item["action"]="NO TRADE" if reason else ("BUY" if setup.direction==1 else "SELL") if valid else "WAIT"
            if not reason and state["daily_net"]-econ["risk"] < -risk.capital*risk.daily_loss_fraction:
                reason="Projected daily loss limit"; item["action"]="NO TRADE"
            if reason: item["reason"]=reason
            out.append(item)
    return sorted(out,key=lambda x:x.get("score",0),reverse=True)

def universe():
    with connect() as c:
        return [r[0] for r in c.execute("SELECT symbol FROM watchlist ORDER BY priority,symbol")]

def coverage():
    with connect() as c:
        scalar=lambda sql:c.execute(sql).fetchone()[0]
        now=int(datetime.now(IST).timestamp())
        return dict(available=scalar("SELECT COUNT(*) FROM instruments WHERE series='EQ'"),
          historical=scalar("SELECT COUNT(DISTINCT symbol) FROM intraday_bars WHERE source='fyers'"),
          subscribed=scalar("SELECT COUNT(*) FROM feed_state WHERE subscribed=1"),
          fresh=c.execute("SELECT COUNT(*) FROM feed_state WHERE subscribed=1 AND last_event BETWEEN ? AND ?",(now-120,now)).fetchone()[0],
          live_candles=scalar("SELECT COUNT(*) FROM live_intraday_bars"),
          unreliable_volume=scalar("SELECT COUNT(*) FROM live_intraday_bars WHERE volume_reliable=0"),
          gaps=scalar("SELECT COUNT(*) FROM live_intraday_bars WHERE gap_detected=1"))

def backtest(symbol,strategy,resolution=1):
    f=candles(symbol,resolution,"historical",100000)
    if f.empty: raise ValueError("No historical intraday data")
    f=f[(f.is_partial==0)&(f.gap_detected==0)].reset_index(drop=True)
    from app.research.universe import annotate
    f=annotate(f,symbol)
    risk=risk_config(); costs=settings.costs()
    report=walk_forward(f,symbol,strategy,risk=risk,costs=costs,filters=settings.filters())
    payload={k:v for k,v in report.items() if k!="folds"}
    payload.update(symbol=symbol,resolution=resolution,configuration=fingerprint(risk,costs))
    with connect() as c:
        cur=c.execute("INSERT INTO backtest_runs(at,strategy,payload) VALUES (?,?,?)",
          (int(datetime.now(IST).timestamp()),strategy,json.dumps(payload)))
        for fold in report["folds"]:
            c.executemany("INSERT INTO backtest_trades(run_id,payload) VALUES (?,?)",[(cur.lastrowid,json.dumps(t)) for t in fold["trades"]])
        report["run_id"]=cur.lastrowid
    return report
