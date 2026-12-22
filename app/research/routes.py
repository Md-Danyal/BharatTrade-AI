"""Research API. All trade actions here are local simulations."""
from datetime import datetime
from zoneinfo import ZoneInfo
import json
from typing import Literal
from dataclasses import asdict
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from app.db import connect
from app.research import paper,service
from app.research.market import clock,candles
from app.research.risk import Risk
from app.research.strategies import REGISTRY,Setup
from app.research.models import evaluate

router=APIRouter(prefix="/api/v1/research",tags=["research"])
IST=ZoneInfo("Asia/Kolkata")

def valid_symbol(s):
    s=s.strip().upper()
    if not s.startswith("NSE:") or not s.endswith("-EQ") or not s[4:-3] or len(s)>64:
        raise ValueError("Use NSE:SYMBOL-EQ")
    return s

class Watch(BaseModel):
    symbols: list[str]=Field(max_length=10000)
class RiskInput(BaseModel):
    capital: float=Field(default=100000,gt=0)
    risk_fraction: float=Field(default=.005,gt=0,le=1)
    daily_loss_fraction: float=Field(default=.02,gt=0,le=1)
    max_trades: int=Field(default=5,ge=1)
    max_consecutive_losses: int=Field(default=3,ge=1)
    max_positions: int=Field(default=2,ge=1)
    max_utilization: float=Field(default=.8,gt=0,le=1)
    max_sector_fraction: float=Field(default=.4,gt=0,le=1)
    min_rr: float=Field(default=1.5,gt=0)
    max_spread_bps: float=Field(default=20,gt=0)
class PaperEntry(BaseModel):
    symbol: str
    strategy: str
class CloseInput(BaseModel):
    position_id: int=Field(gt=0)
class TestInput(BaseModel):
    symbol: str
    strategy: str
    resolution: Literal[1,5]=1

def fail(exc):
    raise HTTPException(status_code=400,detail=str(exc)) from exc

@router.get("/status")
def status():
    return dict(market=clock(),coverage=service.coverage(),order_execution=False)

@router.get("/watchlist")
def watchlist(): return service.universe()

@router.put("/watchlist")
def put_watch(body:Watch):
    try: symbols=list(dict.fromkeys(valid_symbol(s) for s in body.symbols))
    except ValueError as e: fail(e)
    with connect() as c:
        c.execute("DELETE FROM watchlist")
        c.executemany("INSERT INTO watchlist(symbol,priority) VALUES (?,?)",[(s,i) for i,s in enumerate(symbols)])
    return symbols

@router.post("/watchlist/select")
def select_watch(limit:int=Query(50,ge=1,le=10000),min_price:float=Query(20,gt=0),min_value:float=Query(10000000,ge=0)):
    with connect() as c:
        rows=c.execute("""WITH recent AS (SELECT *,row_number() OVER(PARTITION BY symbol ORDER BY trade_date DESC) n
          FROM daily_bars WHERE series='EQ')
          SELECT symbol FROM recent WHERE n<=20 GROUP BY symbol HAVING count(*)=20 AND avg(close)>=?
          AND avg(close*volume)>=? ORDER BY avg(close*volume) DESC LIMIT ?""",(min_price,min_value,limit)).fetchall()
    return put_watch(Watch(symbols=["NSE:"+r[0]+"-EQ" for r in rows]))

@router.get("/candles/{symbol}")
def get_candles(symbol:str,resolution:Literal[1,5]=1,source:Literal["historical","live"]="historical",limit:int=Query(200,ge=1,le=5000)):
    try: f=candles(valid_symbol(symbol),resolution,source,limit)
    except ValueError as e: fail(e)
    return json.loads(f.to_json(orient="records"))

@router.get("/indicators/{symbol}")
def indicators(symbol:str,resolution:Literal[1,5]=1,source:Literal["historical","live"]="historical"):
    try: f,q,fresh=service.analyse(valid_symbol(symbol),resolution,source)
    except ValueError as e: fail(e)
    return dict(quality=q,fresh=fresh,items=json.loads(f.tail(300).to_json(orient="records")))

@router.get("/regime/{symbol}")
def market_regime(symbol:str,source:Literal["historical","live"]="live"):
    from app.research.features import regime
    try: f,q,fresh=service.analyse(valid_symbol(symbol),1,source)
    except ValueError as e: fail(e)
    return dict(regime=regime(f.iloc[-1],int(f.minute.iloc[-1])) if not f.empty else "insufficient",
                quality=q,fresh=fresh)

@router.get("/scanner")
def scanner(limit:int=Query(100,ge=1,le=1000),offset:int=Query(0,ge=0)):
    return service.scan(service.universe())[offset:offset+limit]

@router.post("/signals/record")
def record():
    items=service.scan(service.universe())
    with connect() as c:
        for x in items:
            if "strategy" in x:
                c.execute("""INSERT INTO signals(symbol,strategy,at,payload)
                  SELECT ?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM signals WHERE symbol=? AND strategy=? AND at=?)""",
                  (x["symbol"],x["strategy"],x["timestamp"],json.dumps(x),x["symbol"],x["strategy"],x["timestamp"]))
    return items

@router.get("/signals")
def signals(limit:int=Query(100,ge=1,le=1000)):
    with connect() as c: return [json.loads(r[0]) for r in c.execute("SELECT payload FROM signals ORDER BY id DESC LIMIT ?",(limit,))]

@router.get("/strategies")
def strategies(): return REGISTRY

@router.post("/backtests")
def run_backtest(body:TestInput):
    try: return service.backtest(valid_symbol(body.symbol),body.strategy,body.resolution)
    except ValueError as e: fail(e)

@router.get("/backtests")
def backtests(limit:int=Query(50,ge=1,le=500)):
    with connect() as c:
        return [dict(id=r["id"],at=r["at"],strategy=r["strategy"],**json.loads(r["payload"])) for r in c.execute("SELECT * FROM backtest_runs ORDER BY id DESC LIMIT ?",(limit,))]

@router.post("/models/evaluate")
def model(body:TestInput):
    try:
        f,_,_=service.analyse(valid_symbol(body.symbol),body.resolution,"historical")
        if f.empty: raise ValueError("No historical data")
        return evaluate(f)
    except ValueError as e: fail(e)

@router.get("/paper")
def paper_positions(): return paper.marked_positions()
@router.get("/performance")
def performance(): return paper.performance()

@router.post("/paper/entry")
def paper_entry(body:PaperEntry):
    try:
        symbol=valid_symbol(body.symbol)
        candidates=service.scan([symbol])
        s=next((x for x in candidates if x.get("strategy")==body.strategy),None)
        if not s: raise ValueError("No current eligible setup")
        obj=Setup(**{k:v for k,v in s.items() if k in Setup.__dataclass_fields__})
        return dict(id=paper.enter(obj,int(datetime.now(IST).timestamp())))
    except ValueError as e: fail(e)

@router.post("/paper/mark/{symbol}")
def paper_mark(symbol:str):
    try:
        symbol=valid_symbol(symbol)
        f=candles(symbol,1,"live",5000)
        if not f.empty: paper.mark(symbol,f[(f.is_partial==0)&(f.gap_detected==0)])
        return paper.positions()
    except ValueError as e: fail(e)

@router.post("/paper/close")
def paper_close(body:CloseInput):
    try:
        pos=next((p for p in paper.positions() if p["id"]==body.position_id and p["closed"] is None),None)
        if not pos: raise ValueError("Open position not found")
        f=candles(pos["symbol"],1,"live",1)
        if f.empty or bool(f.is_partial.iloc[-1]) or bool(f.gap_detected.iloc[-1]) or not 0<=int(datetime.now(IST).timestamp())-int(f.candle_time.iloc[-1])-60<=120:
            raise ValueError("No fresh completed candle")
        return dict(net=paper.close_position(pos["id"],float(f.close.iloc[-1]),int(datetime.now(IST).timestamp())))
    except ValueError as e: fail(e)

@router.get("/risk")
def get_risk(): return asdict(paper.risk_config())
@router.put("/risk")
def put_risk(body:RiskInput):
    try: paper.configure(Risk(**body.model_dump()))
    except ValueError as e: fail(e)
    return body

@router.get("/quality")
def data_quality(limit:int=Query(100,ge=1,le=1000)):
    with connect() as c:
        return dict(coverage=service.coverage(),feed=[dict(r) for r in c.execute("SELECT * FROM feed_state ORDER BY symbol")],
          events=[dict(r) for r in c.execute("SELECT * FROM quality_events ORDER BY id DESC LIMIT ?",(limit,))])

@router.get("/historical/{symbol}")
def historical(symbol:str,limit:int=Query(200,ge=1,le=5000)):
    return get_candles(symbol,1,"historical",limit)

@router.get("/live/{symbol}")
def live(symbol:str,limit:int=Query(200,ge=1,le=5000)):
    return get_candles(symbol,1,"live",limit)
