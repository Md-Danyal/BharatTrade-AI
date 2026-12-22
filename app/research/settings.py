"""Persistent research settings and portfolio exposure helpers."""
import json
from app.db import connect
from app.research.costs import Costs

def get(key,default=None):
    with connect() as c:
        r=c.execute("SELECT value FROM research_settings WHERE key=?",(key,)).fetchone()
    return json.loads(r[0]) if r else default

def put(key,value):
    with connect() as c:
        c.execute("INSERT INTO research_settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,json.dumps(value)))

def costs():
    return Costs(**get("costs",{}))

def locked():
    return bool(get("kill_switch",False))

def set_lock(value):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    with connect() as c:
        c.execute("INSERT INTO research_settings VALUES ('kill_switch',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(bool(value)),))
        c.execute("INSERT INTO risk_events(at,reason) VALUES (?,?)",(int(datetime.now(ZoneInfo("Asia/Kolkata")).timestamp()),"Kill switch enabled" if value else "Kill switch released"))

def sector_used(symbol,positions):
    sectors=get("sectors",{})
    sector=sectors.get(symbol)
    # Unknown sectors count against every sector limit.
    return sum(float(p["entry"])*int(p["quantity"]) for p in positions
               if not sector or not sectors.get(p["symbol"]) or sectors.get(p["symbol"])==sector)

def risk_state(now):
    from app.research.paper import _state
    with connect() as c:
        net,count,losses,opened=_state(c,now)
    return dict(daily_net=net-open_risk(opened),trades=count,losses=losses,positions=len(opened))

def filters():
    from app.research.universe import Filters
    return Filters(**get("universe_filters",{}))

def open_risk(positions):
    """Conservative remaining stop risk for locally simulated positions."""
    c=costs(); total=0.
    for p in positions:
        d=int(p["direction"]); qty=int(p["quantity"]); entry=float(p["entry"])
        exit=c.fill(float(p["stop"]),-d)
        total+=max(0.,d*(entry-exit)*qty+c.fees(entry,exit,qty,d))
    return total
