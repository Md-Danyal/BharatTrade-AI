"""FYERS market-data-only WebSocket collector with bounded subscriptions."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
from threading import Event, RLock, Thread
import os
from app.research.live import LiveEngine
from app.research.schema import upgrade
from app.db import connect

def collect(symbols,limit=50,duration=None):
    from fyers_apiv3.FyersWebsocket import data_ws
    from dotenv import load_dotenv
    load_dotenv()
    if limit<1: raise ValueError("Set a positive verified subscription limit")
    symbols=list(dict.fromkeys(symbols))
    if not symbols or any(not s.startswith("NSE:") or not s.endswith("-EQ") for s in symbols):
        raise ValueError("Use NSE equity symbols")
    if len(symbols)>limit: raise ValueError("Requested symbols exceed configured subscription limit")
    app_id=os.getenv("FYERS_APP_ID"); token=os.getenv("FYERS_ACCESS_TOKEN")
    if not app_id or not token: raise RuntimeError("FYERS market data credentials are not configured")
    upgrade()
    engine=LiveEngine()
    ist=ZoneInfo("Asia/Kolkata")
    lock=RLock(); stop=Event(); observations={}; counts={}
    def state(subscribed):
        with connect() as c:
            for s in symbols:
                c.execute("INSERT INTO feed_state(symbol,subscribed) VALUES (?,?) ON CONFLICT(symbol) DO UPDATE SET subscribed=excluded.subscribed",(s,subscribed))
    def flush():
        with lock:
            engine.finalize(int(datetime.now(ist).timestamp())-35)
            if observations:
                with connect() as c:
                    for s,ts in observations.items():
                        c.execute("""INSERT INTO feed_state(symbol,subscribed,last_event,ticks) VALUES (?,1,?,?)
                          ON CONFLICT(symbol) DO UPDATE SET subscribed=1,last_event=excluded.last_event,ticks=feed_state.ticks+excluded.ticks""",
                          (s,ts,counts[s]))
                observations.clear(); counts.clear()
    def heartbeat():
        while not stop.wait(5):
            try: flush()
            except Exception:
                import logging
                logging.getLogger(__name__).exception('Feed heartbeat failed')
    def on_connect():
        with lock:
            engine.event(None,"connected")
            state(0)
            socket.subscribe(symbols=symbols,data_type="SymbolUpdate")
    def on_message(msg):
        if not isinstance(msg,dict) or msg.get("type")!="sf": return
        tick=dict(symbol=msg.get("symbol"),exchange_feed_time=msg.get("exch_feed_time"),
          received_at_ist=datetime.now(ist).isoformat(),ltp=msg.get("ltp"),volume_traded_today=msg.get("vol_traded_today"))
        if tick["symbol"] not in symbols: return
        with lock:
            before=engine.stats["accepted"]
            engine.process(tick)
            if engine.stats["accepted"]>before:
                s=tick["symbol"]; observations[s]=int(tick["exchange_feed_time"]); counts[s]=counts.get(s,0)+1
    def disconnected(_=None):
        with lock:
            observations.clear(); counts.clear()
            engine.interrupt("disconnected"); state(0)
    socket=data_ws.FyersDataSocket(access_token=f"{app_id}:{token}",log_path="",litemode=False,
      write_to_file=False,reconnect=True,reconnect_retry=10,on_connect=on_connect,on_message=on_message,
      on_error=disconnected,on_close=disconnected)
    worker=Thread(target=heartbeat,daemon=True)
    worker.start()
    try:
        socket.connect()
        from time import monotonic
        deadline=monotonic()+duration if duration is not None else None
        while not stop.wait(1):
            if deadline is not None and monotonic()>=deadline: break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set(); worker.join()
        socket.close_connection()
        with lock:
            for b in engine.pending.values():
                b["is_partial"]=1; b["volume_reliable"]=0
                engine.save(b)
            state(0)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--watchlist",default=None)
    p.add_argument("--limit",type=int,default=50)
    p.add_argument("--batch-index",type=int,default=0)
    p.add_argument("--seconds",type=int,default=None)
    a=p.parse_args()
    if a.limit<1 or a.batch_index<0 or (a.seconds is not None and a.seconds<1): p.error("Invalid batch selection or duration")
    upgrade()
    if a.watchlist:
        from scripts.sync_watchlist import load_symbols
        symbols=load_symbols(a.watchlist)
    else:
        from app.research.service import universe
        symbols=universe()
    collect(symbols[a.batch_index*a.limit:(a.batch_index+1)*a.limit],a.limit,a.seconds)

if __name__=="__main__": main()
