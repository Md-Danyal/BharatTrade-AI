"""Intraday next-open replay with conservative OHLC execution."""
from dataclasses import asdict
from collections import defaultdict
import math
import numpy as np
import pandas as pd
from app.research.costs import Costs
from app.research.risk import Risk, size, rejection, trade_economics
from app.research.features import features
from app.research.strategies import setups

def exit_bar(bar, direction, stop, target):
    """Return exit reference and reason, or None. Stop wins ambiguous candles."""
    o,h,l = float(bar.open),float(bar.high),float(bar.low)
    if direction == 1:
        if o <= stop: return o,"stop_gap"
        if o >= target: return target,"target"
        if l <= stop: return stop,"stop"
        if h >= target: return target,"target"
    else:
        if o >= stop: return o,"stop_gap"
        if o <= target: return target,"target"
        if h >= stop: return stop,"stop"
        if l <= target: return target,"target"
    return None

def metrics(trades):
    net = [t["net"] for t in trades]
    gross=[t["net"]+t["fees"] for t in trades]
    wins, losses = [x for x in net if x>0], [x for x in net if x<0]
    equity = np.r_[0,np.cumsum(net)]
    drawdown = np.maximum.accumulate(equity)-equity
    daily = defaultdict(float)
    monthly = defaultdict(float)
    from datetime import datetime
    from zoneinfo import ZoneInfo
    for t in trades:
        dt = datetime.fromtimestamp(t["exit_time"],ZoneInfo("Asia/Kolkata"))
        daily[str(dt.date())]+=t["net"]
        monthly[dt.strftime("%Y-%m")]+=t["net"]
    d = np.array(list(daily.values()))
    downside = np.sqrt(np.mean(np.minimum(d,0)**2)) if len(d) else 0
    streak = longest = 0
    for x in net:
        streak = streak+1 if x<0 else 0
        longest=max(longest,streak)
    return dict(trades=len(net),wins=len(wins),losses=len(losses),
      win_rate=len(wins)/len(net) if net else 0,
      gross_profit=sum(x for x in gross if x>0),gross_loss=sum(x for x in gross if x<0),net_profit=sum(net),
      profit_factor=sum(wins)/abs(sum(losses)) if losses else None,
      average_profit=float(np.mean(wins)) if wins else 0,
      average_loss=float(np.mean(losses)) if losses else 0,
      expectancy=float(np.mean(net)) if net else 0,
      max_drawdown=float(max(drawdown)),consecutive_losses=longest,
      sharpe=float(np.mean(d)/np.std(d,ddof=1)*np.sqrt(252)) if len(d)>1 and np.std(d,ddof=1)>0 else None,
      sortino=float(np.mean(d)/downside*np.sqrt(252)) if downside>0 else None,
      average_holding_minutes=float(np.mean([(t["exit_time"]-t["entry_time"])/60 for t in trades])) if trades else 0,
      costs=sum(t["fees"] for t in trades), monthly=dict(monthly))

def replay(frame, symbol, strategy, risk=None, costs=None, filters=None):
    """Replay one symbol. Input has epoch candle_time and session/minute columns."""
    risk, costs = risk or Risk(),costs or Costs()
    if strategy not in __import__("app.research.strategies",fromlist=["REGISTRY"]).REGISTRY:
        raise ValueError("Unknown strategy")
    if frame.empty: return []
    f = features(frame.sort_values("candle_time").reset_index(drop=True))
    from app.research.market import higher_alignment
    f = higher_alignment(f,int(f.resolution.iloc[0]) if "resolution" in f else 1)
    step=int(f.resolution.iloc[0])*60 if "resolution" in f else 60
    trades=[]; pos=None; pending=None; day=None; daily=0.; count=0; losses=0
    for i in range(60,len(f)):
        row=f.iloc[i]; ts=int(row.candle_time)
        if row.session != day:
            day=row.session; daily=0.; count=0; losses=0; pending=None
            if pos is not None: raise ValueError("Position crossed session")
        if pending is not None and ts!=pending.timestamp: pending=None
        if pending is not None and pos is None:
            s=pending; pending=None
            if abs(float(row.open)-s.entry)>abs(s.entry-s.stop)/2: continue
            entry=costs.fill(float(row.open),s.direction)
            distance=abs(s.entry-s.stop)
            stop=entry-s.direction*distance; target=entry+s.direction*distance*3
            qty=size(risk,entry,stop,s.direction,costs=costs)
            rr=trade_economics(entry,stop,entry+s.direction*distance*2,s.direction,qty,costs)["rr"]
            if qty and not rejection(risk,daily_net=daily,trades=count,losses=losses,rr=rr):
                pos=dict(direction=s.direction,entry=entry,stop=stop,target=target,quantity=qty,
                         entry_time=ts,strategy=strategy,symbol=symbol,atr=float(s.entry-s.stop)*s.direction/1.5,
                         target1=entry+s.direction*distance*2,trailing=False)
                count+=1
        if pos is not None:
            result=exit_bar(row,pos["direction"],pos["stop"],pos["target"])
            if result is None and (row.minute >= 365 or ts-pos["entry_time"]>=3600):
                result=(float(row.close),"time")
            if result is None and (i==len(f)-1 or f.iloc[i+1].session!=day or int(f.iloc[i+1].candle_time)!=ts+step):
                result=(float(row.close),"data_end")
            if result:
                ref,reason=result; d=pos["direction"]; q=pos["quantity"]
                ex=costs.fill(ref,-d); fees=costs.fees(pos["entry"],ex,q,d)
                net=d*(ex-pos["entry"])*q-fees
                trades.append(dict(**pos,exit=ex,exit_time=ts+step,reason=reason,fees=fees,net=net))
                daily+=net; losses=losses+1 if net<0 else 0; pos=None
            else:
                # Tighten only after the candle closes, effective next candle.
                d=pos["direction"]
                touched=float(row.high)>=pos["target1"] if d==1 else float(row.low)<=pos["target1"]
                pos["trailing"]=pos["trailing"] or touched
                if pos["trailing"]:
                    trail=float(row.close)-d*pos["atr"]
                    pos["stop"]=max(pos["stop"],trail) if d==1 else min(pos["stop"],trail)
        if pos is None and i<len(f)-1 and f.iloc[i+1].session==day:
            candidates=setups(f.iloc[max(0,i-400):i+1],symbol,ts+step,True,"good",costs,[strategy],int(row.minute),risk.min_rr,filters,risk)
            if candidates: pending=candidates[0]
    return trades

def walk_forward(frame,symbol,strategy,folds=3,risk=None,costs=None,filters=None):
    """Expanding chronological holdouts for fixed rules, with past warm-up only."""
    if folds<1 or len(frame)<120: raise ValueError("At least 120 bars required")
    f=frame.sort_values("candle_time").reset_index(drop=True)
    boundaries=np.linspace(max(60,len(f)//2),len(f),folds+1,dtype=int)
    reports=[]
    for start,end in zip(boundaries,boundaries[1:]):
        if end<=start: continue
        # Replay only the holdout; prepend past rows for causal indicator warm-up.
        warm=max(0,start-60)
        ts=int(f.iloc[start].candle_time)
        trades=[t for t in replay(f.iloc[warm:end],symbol,strategy,risk,costs,filters) if t["entry_time"]>=ts]
        reports.append({"start":ts,"end":int(f.iloc[end-1].candle_time),"metrics":metrics(trades),"trades":trades})
    combined=[t for r in reports for t in r["trades"]]
    m=metrics(combined)
    # Conservative descriptive gate; this is not proof of future profitability.
    daily=defaultdict(float)
    from datetime import datetime
    from zoneinfo import ZoneInfo
    for t in combined:
        daily[datetime.fromtimestamp(t["exit_time"],ZoneInfo("Asia/Kolkata")).date()]+=t["net"]
    def evidence(trades):
        days=defaultdict(float)
        for t in trades:
            days[datetime.fromtimestamp(t["exit_time"],ZoneInfo("Asia/Kolkata")).date()]+=t["net"]
        vals=np.array(list(days.values()))
        lower=float(vals.mean()-1.96*vals.std(ddof=1)/np.sqrt(len(vals))) if len(vals)>1 else None
        valid=len(trades)>=50 and len(vals)>=20 and lower is not None and lower>0 and not any(t["reason"]=="data_end" for t in trades)
        return {"validation":"positive_evidence" if valid else "insufficient_evidence","daily_mean_lower_95":lower}
    from datetime import datetime
    from zoneinfo import ZoneInfo
    overall=evidence(combined)
    directional={str(d):evidence([t for t in combined if t["direction"]==d]) for d in (-1,1)}
    return {"folds":reports,"out_of_sample":m,**overall,"directional":directional}
