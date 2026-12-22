"""Local simulated positions. No broker connectivity."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from app.db import connect
from app.research.costs import Costs
from app.research.risk import Risk, rejection, size, trade_economics
from app.research.backtest import exit_bar, metrics
from app.research import settings
from dataclasses import asdict

IST=ZoneInfo("Asia/Kolkata")

def risk_config():
    with connect() as c:
        row=c.execute("SELECT value FROM research_settings WHERE key='risk'").fetchone()
    return Risk(**json.loads(row[0])) if row else Risk()

def configure(risk):
    from dataclasses import asdict
    with connect() as c:
        c.execute("INSERT INTO research_settings VALUES ('risk',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(asdict(risk)),))
        c.execute("UPDATE paper_portfolios SET capital=? WHERE name='default'",(risk.capital,))

def positions():
    with connect() as c:
        return [dict(x) for x in c.execute("SELECT * FROM paper_positions ORDER BY id DESC")]

def _state(c,now):
    day=datetime.fromtimestamp(now,IST).date()
    start=int(datetime.combine(day,datetime.min.time(),IST).timestamp())
    rows=c.execute("SELECT * FROM paper_positions WHERE opened>=? ORDER BY id",(start,)).fetchall()
    all_open=c.execute("SELECT * FROM paper_positions WHERE closed IS NULL").fetchall()
    closed=[r for r in rows if r["closed"] is not None]
    streak=0
    for r in closed: streak=streak+1 if r["net"]<0 else 0
    return sum(r["net"] for r in closed),len(rows),streak,all_open

def enter(setup,now,spread_bps=None):
    try: return _enter(setup,now,spread_bps)
    except ValueError as e:
        with connect() as c: c.execute("INSERT INTO risk_events(at,reason) VALUES (?,?)",(now,f"{setup.symbol}: {e}"))
        raise

def _enter(setup,now,spread_bps=None):
    """Create a simulated position from a freshly generated setup."""
    if now-setup.timestamp not in range(0,181):
        raise ValueError("Setup is stale")
    if settings.locked(): raise ValueError('Kill switch enabled')
    risk=risk_config(); costs=settings.costs()
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        net,count,losses,opened=_state(c,now)
        reason=rejection(risk,daily_net=net-settings.open_risk(opened),trades=count,losses=losses,positions=len(opened),
                         spread_bps=costs.spread_bps if spread_bps is None else spread_bps,rr=setup.net_rr)
        if reason: raise ValueError(reason)
        if any(r["symbol"]==setup.symbol for r in opened): raise ValueError("Position already open")
        used=sum(r["entry"]*r["quantity"] for r in opened)
        qty=size(risk,setup.entry,setup.stop,setup.direction,available=risk.capital*risk.max_utilization-used,sector_used=settings.sector_used(setup.symbol,opened),costs=costs)
        if not qty: raise ValueError("Insufficient capital or risk allowance")
        econ=trade_economics(setup.entry,setup.stop,setup.target1,setup.direction,qty,costs)
        if net-settings.open_risk(opened)-econ["risk"] < -risk.capital*risk.daily_loss_fraction:
            raise ValueError("Projected daily loss limit")
        if econ["rr"]<risk.min_rr:
            raise ValueError("Insufficient net reward/risk for position size")
        entry=costs.fill(setup.entry,setup.direction)
        cur=c.execute("""INSERT INTO paper_positions(portfolio_id,symbol,direction,quantity,entry,stop,target,opened,strategy,last_mark)
          VALUES ((SELECT id FROM paper_portfolios WHERE name='default'),?,?,?,?,?,?,?,?,?)""",
          (setup.symbol,str(setup.direction),qty,entry,setup.stop,setup.target1,now,setup.strategy,((now+59)//60)*60))
        c.execute('INSERT INTO paper_ledger(position_id,initial_stop,target2,costs) VALUES (?,?,?,?)',(cur.lastrowid,setup.stop,setup.target2,json.dumps(asdict(costs))))
        _fill(c,cur.lastrowid,"entry",setup.direction,qty,entry,now)
        return cur.lastrowid

def _fill(c,position_id,kind,direction,quantity,price,at):
    order=c.execute("INSERT INTO paper_orders(position_id,kind,direction,quantity,created,status) VALUES (?,?,?,?,?,'filled')",
                    (position_id,kind,direction,quantity,at))
    c.execute("INSERT INTO paper_fills(order_id,price,quantity,at) VALUES (?,?,?,?)",(order.lastrowid,price,quantity,at))

def orders():
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT o.*,f.price,f.at FROM paper_orders o JOIN paper_fills f ON o.id=f.order_id ORDER BY o.id DESC")]

def mark(symbol,frame):
    """Apply only completed candles after entry. Stops take priority."""
    if frame.empty: return
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        rows=c.execute("SELECT * FROM paper_positions WHERE symbol=? AND closed IS NULL",(symbol,)).fetchall()
        for p in rows:
            ledger=c.execute("SELECT * FROM paper_ledger WHERE position_id=?",(p["id"],)).fetchone()
            costs=Costs(**json.loads(ledger["costs"])) if ledger else settings.costs()
            d=int(p["direction"]); stop=p["stop"]
            target=ledger["target2"] if ledger else p["target"]
            trailing=bool(ledger["target_seen"]) if ledger else False
            last_mark=p["last_mark"]
            for _,bar in frame[frame.candle_time>=last_mark].sort_values("candle_time").iterrows():
                ts=int(bar.candle_time)
                if ts<p["opened"] or ts+60>int(datetime.now(IST).timestamp()): continue
                result=(float(bar.open),"data_gap") if ts>last_mark else exit_bar(bar,d,stop,target)
                if result is None and (bar.minute>=365 or ts-p["opened"]>=3600):
                    result=(float(bar.close),"time")
                if result:
                    ex=costs.fill(result[0],-d); fees=costs.fees(p["entry"],ex,p["quantity"],d)
                    net=d*(ex-p["entry"])*p["quantity"]-fees
                    _fill(c,p["id"],"exit",-d,p["quantity"],ex,ts+60)
                    c.execute("UPDATE paper_ledger SET fees=?,exit_reason=? WHERE position_id=?",(fees,result[1],p["id"]))
                    c.execute("UPDATE paper_positions SET closed=?,exit=?,net=?,last_mark=? WHERE id=?",
                              (ts+60,ex,net,ts+60,p["id"]))
                    break
                # Target 1 activates trailing on the next candle.
                distance=abs(p["entry"]-(ledger["initial_stop"] if ledger else p["stop"]))
                touched=float(bar.high)>=p["target"] if d==1 else float(bar.low)<=p["target"]
                trailing=trailing or touched
                if trailing:
                    stop=max(stop,float(bar.close)-distance/1.5) if d==1 else min(stop,float(bar.close)+distance/1.5)
                c.execute("UPDATE paper_ledger SET target_seen=? WHERE position_id=?",(int(trailing),p["id"]))
                c.execute("UPDATE paper_positions SET stop=?,last_mark=? WHERE id=?",(stop,ts+60,p["id"]))
                last_mark=ts+60

def close_position(position_id,price,at):
    if price<=0: raise ValueError("Invalid exit price")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        p=c.execute("SELECT * FROM paper_positions WHERE id=? AND closed IS NULL",(position_id,)).fetchone()
        if not p or at<p["opened"]: raise ValueError("Open position not found or invalid time")
        ledger=c.execute("SELECT * FROM paper_ledger WHERE position_id=?",(position_id,)).fetchone()
        d=int(p["direction"]); costs=Costs(**json.loads(ledger["costs"])) if ledger else settings.costs(); ex=costs.fill(price,-d)
        net=d*(ex-p["entry"])*p["quantity"]-costs.fees(p["entry"],ex,p["quantity"],d)
        _fill(c,position_id,"exit",-d,p["quantity"],ex,at)
        c.execute("UPDATE paper_ledger SET fees=?,exit_reason=? WHERE position_id=?",(costs.fees(p["entry"],ex,p["quantity"],d),"manual",position_id))
        c.execute("UPDATE paper_positions SET closed=?,exit=?,net=? WHERE id=?",(at,ex,net,position_id))
        return net

def performance():
    ps=positions()
    with connect() as c:
        fees={r[0]:r[1] for r in c.execute("SELECT position_id,fees FROM paper_ledger")}
    trades=[dict(net=p["net"],fees=fees.get(p["id"],0),entry_time=p["opened"],exit_time=p["closed"]) for p in reversed(ps) if p["closed"] is not None]
    return metrics(trades)

def marked_positions():
    """Annotate open positions with estimated P&L from fresh completed candles."""
    from app.research.market import candles,quality
    rows=positions()
    for row in rows:
        row["unrealized"]=None
        row["mark_price"]=None
        row["mark_status"]="closed" if row["closed"] is not None else "stale or unavailable"
        if row["closed"] is not None: continue
        f=candles(row["symbol"],1,"live",1)
        q,fresh=quality(f)
        if not fresh or q!="good": continue
        d=int(row["direction"]); costs=settings.costs()
        with connect() as c:
            ledger=c.execute("SELECT costs FROM paper_ledger WHERE position_id=?",(row["id"],)).fetchone()
        if ledger: costs=Costs(**json.loads(ledger[0]))
        ref=float(f.close.iloc[-1]); ex=costs.fill(ref,-d)
        row.update(mark_price=ref,mark_status="fresh completed candle",
                   unrealized=d*(ex-row["entry"])*row["quantity"]-costs.fees(row["entry"],ex,row["quantity"],d))
    return rows
