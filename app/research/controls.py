"""Research settings endpoints."""
from dataclasses import asdict
from datetime import date
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
from app.research import settings
from app.research.costs import Costs
from app.research.strategies import REGISTRY
from app.research.routes import valid_symbol
from app.db import connect

router=APIRouter(prefix="/api/v1/research",tags=["settings"])

class Lock(BaseModel):
    enabled: bool
class Active(BaseModel):
    strategies: list[str]
class Sectors(BaseModel):
    sectors: dict[str,str]
class Session(BaseModel):
    date: date
    is_open: bool
    note: str="Manual calendar override"

@router.get("/costs")
def get_costs(): return asdict(settings.costs())

@router.put("/costs")
def put_costs(body:Costs):
    settings.put("costs",asdict(body))
    return asdict(body)

@router.get("/controls")
def controls():
    return dict(kill_switch=settings.locked(),strategies=settings.get("strategies",list(REGISTRY)),
                sectors=settings.get("sectors",{}))

@router.put("/kill-switch")
def kill_switch(body:Lock):
    settings.set_lock(body.enabled)
    return body

@router.put("/active-strategies")
def active(body:Active):
    if any(s not in REGISTRY for s in body.strategies):
        raise HTTPException(400,"Unknown strategy")
    settings.put("strategies",body.strategies)
    return body

@router.put("/sectors")
def sectors(body:Sectors):
    try: data={valid_symbol(k):v.strip().upper() for k,v in body.sectors.items() if v.strip()}
    except ValueError as e: raise HTTPException(400,str(e)) from e
    settings.put("sectors",data)
    return data

@router.put("/sessions")
def session(body:Session):
    with connect() as c:
        c.execute("INSERT INTO market_sessions VALUES (?,?,?) ON CONFLICT(date) DO UPDATE SET is_open=excluded.is_open,note=excluded.note",
                  (body.date.isoformat(),int(body.is_open),body.note))
    return body

@router.post("/models/{model_id}/monitor")
def monitor_model(model_id:int,body:dict):
    from app.research.models import monitor
    from app.research.market import candles
    try:
        symbol=valid_symbol(str(body.get("symbol","")))
        resolution=int(body.get("resolution",1))
        f=candles(symbol,resolution,"historical",100000)
        if f.empty: raise ValueError("No historical data")
        return monitor(model_id,f)
    except (ValueError,TypeError) as e: raise HTTPException(400,str(e)) from e

from app.research.universe import Filters

@router.get("/universe-filters")
def get_filters(): return asdict(settings.filters())

@router.put("/universe-filters")
def put_filters(body:Filters):
    settings.put("universe_filters",asdict(body))
    return asdict(body)

@router.get("/breadth")
def market_breadth():
    from app.research.context import breadth
    return breadth()

@router.post("/index-quotes")
def index_quotes():
    from app.research.context import indices
    try: return indices()
    except Exception as e: raise HTTPException(503,"Index quotes unavailable") from e

@router.get("/paper/orders")
def paper_orders():
    from app.research.paper import orders
    return orders()

@router.get("/risk/events")
def risk_events():
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM risk_events ORDER BY id DESC LIMIT 100")]
