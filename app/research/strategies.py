"""Deterministic, causal setup definitions. Signals are research candidates."""
from dataclasses import dataclass, asdict
import math
import pandas as pd
from app.research.features import regime
from app.research.costs import Costs

@dataclass
class Setup:
    symbol: str
    strategy: str
    direction: int
    timestamp: int
    entry: float
    stop: float
    target1: float
    target2: float
    rr: float
    max_minutes: int
    regime: str
    explanation: str
    quality: str
    estimated_cost: float
    net_rr: float
    score: float
    invalidation: str = "Cancel if stop is crossed, data becomes stale, or session ends."
    trailing: str = "After target 1, trail by one ATR using completed candles."
    validation: str = "unvalidated"

def conditions(f: pd.DataFrame) -> dict[str,int]:
    """Return directional candidates using only rows through the current close."""
    r, p = f.iloc[-1], f.iloc[-2]
    c, a = r.close, r.atr
    trend = 1 if r.ema20 > r.ema50 else -1 if r.ema20 < r.ema50 else 0
    momentum = 1 if r.macd > r.macd_signal and r.rsi > 50 else -1 if r.macd < r.macd_signal and r.rsi < 50 else 0
    vol_ok = bool(r.get("volume_reliable",False)) and r.relative_volume >= 1.2
    vw = 1 if c > r.vwap else -1 if c < r.vwap else 0
    breakout = 1 if c > r.resistance else -1 if c < r.support else 0
    opening = 0
    if "session" in f and "minute" in f:
        same = f[f.session == r.session]
        opening_rows = same[same.minute < 15]
        step=int(f.resolution.iloc[-1]) if "resolution" in f else 1
        complete=set(opening_rows.minute)==set(range(0,15,step))
        if r.minute >= 15 and complete:
            opening = 1 if c > opening_rows.high.max() else -1 if c < opening_rows.low.min() else 0
    aligned = int(r.get("higher_direction",0))
    return {
      "ema_trend": trend if trend == momentum and (c-r.ema20)*trend > 0 and r.adx >= 20 else 0,
      "vwap_continuation": vw if vw == trend == momentum and r.adx >= 20 and pd.notna(r.vwap) else 0,
      "opening_range": opening if vol_ok and opening == momentum else 0,
      "momentum_breakout": breakout if vol_ok and breakout == momentum else 0,
      "pullback": trend if trend == momentum and abs(p.close-p.ema20)<=a and (c-r.ema20)*trend>0 and r.adx>=20 else 0,
      "resistance_breakout": 1 if breakout == 1 and vol_ok and momentum == 1 else 0,
      "breakdown": -1 if breakout == -1 and vol_ok and momentum == -1 else 0,
      "reversal": 1 if p.rsi < 30 <= r.rsi and r.bull_engulf else -1 if p.rsi > 70 >= r.rsi and r.bear_engulf else 0,
      "volatility_expansion": momentum if r.vol_expansion > 1.5 and breakout == momentum and vol_ok else 0,
      "multi_timeframe": trend if trend == momentum == aligned and r.adx >= 20 else 0,
    }

REGISTRY = {name: "1.0" for name in (
    "ema_trend","vwap_continuation","opening_range","momentum_breakout",
    "pullback","resistance_breakout","breakdown","reversal","volatility_expansion","multi_timeframe")}

def setups(f, symbol, timestamp, fresh, quality, costs=None, enabled=None, minute=0, min_rr=1.5, filters=None, risk=None):
    costs = costs or Costs()
    from app.research.risk import Risk,size,trade_economics
    risk=risk or Risk(min_rr=min_rr)
    from app.research.universe import Filters
    filters=filters or Filters()
    if len(f)<60 or not fresh or quality != "good" or not filters.accepts(f.iloc[-1]):
        return []
    r = f.iloc[-1]
    state = regime(r,minute)
    if state in {"insufficient","unstable","opening_volatility","late_session"} or not math.isfinite(r.atr) or r.atr <= 0:
        return []
    results = []
    for name,d in conditions(f).items():
        if not d or (enabled is not None and name not in enabled):
            continue
        if state == "sideways" and name not in {"reversal","breakdown","resistance_breakout"}:
            continue
        if name == "reversal" and state.startswith("strong_"):
            continue
        entry = float(r.close)
        distance = float(r.atr)*1.5
        stop = entry-d*distance
        if stop <= 0: continue
        t1, t2 = entry+d*distance*2, entry+d*distance*3
        if min(t1,t2)<=0: continue
        qty=size(risk,entry,stop,d,costs=costs)
        if not qty: continue
        economics=trade_economics(entry,stop,t1,d,qty,costs)
        net_rr=economics["rr"]
        if net_rr < min_rr: continue
        score = min(100., 40+min(float(r.adx),35)+min(max(float(r.relative_volume) if pd.notna(r.relative_volume) else 0,0),3)*5)
        results.append(Setup(symbol,name,d,timestamp,entry,stop,t1,t2,2.,60,state,
                             f"{name.replace('_',' ')} with {state} regime",quality,
                             economics["cost"],round(net_rr,2),round(score,1)))
    return sorted(results,key=lambda x:x.score,reverse=True)
