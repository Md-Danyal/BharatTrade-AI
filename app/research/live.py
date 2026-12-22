"""Live tick aggregation. Never writes to historical bars."""
from collections import defaultdict
from datetime import datetime, time
import math
import logging
from zoneinfo import ZoneInfo
from app.db import connect

IST=ZoneInfo("Asia/Kolkata")
log=logging.getLogger(__name__)

class LiveEngine:
    def __init__(self, gap_seconds=15):
        self.gap_seconds=gap_seconds
        self.pending={}
        self.last={}
        self.stats=defaultdict(int)
        with connect() as c:
            self.sessions={r[0]:bool(r[1]) for r in c.execute("SELECT date,is_open FROM market_sessions")}

    def interrupt(self, reason):
        for bar in self.pending.values():
            bar["gap_detected"]=1
            bar["volume_reliable"]=0
        self.last.clear()
        self.event(None,reason)

    @staticmethod
    def event(symbol,event):
        with connect() as c:
            c.execute("INSERT INTO quality_events(symbol,event,at) VALUES (?,?,?)",(symbol,event,int(datetime.now(IST).timestamp())))

    def process(self,tick):
        try:
            symbol=str(tick["symbol"])
            ts=int(tick["exchange_feed_time"])
            received=datetime.fromisoformat(tick["received_at_ist"])
            price=float(tick["ltp"])
            vol=int(tick["volume_traded_today"])
            dt=datetime.fromtimestamp(ts,IST)
            if not self.sessions.get(str(dt.date()),dt.weekday()<5): raise ValueError()
            if not symbol.startswith("NSE:") or not symbol.endswith("-EQ") or not math.isfinite(price) or price<=0 or vol<0 or received.tzinfo is None or abs(received.timestamp()-ts)>300 or not time(9,15)<=dt.time()<time(15,30):
                raise ValueError()
        except (KeyError,ValueError,TypeError,OverflowError,OSError):
            self.stats["invalid"]+=1
            return
        bucket=ts//60*60
        key=(symbol,bucket)
        prev=self.last.get(symbol)
        if prev and ts<prev[0]:
            self.stats["out_of_order"]+=1
            return
        if prev and (ts,price,vol)==prev:
            self.stats["duplicate"]+=1
            return
        if prev and datetime.fromtimestamp(prev[0],IST).date()!=dt.date():
            prev=None
        gap=bool(prev and ts-prev[0]>self.gap_seconds)
        reset=bool(prev and vol<prev[2])
        if gap or reset:
            self.event(symbol,"volume_reset" if reset else "tick_gap")
            for (s,_),b in self.pending.items():
                if s==symbol: b["gap_detected"]=1; b["volume_reliable"]=0
        delta=vol-prev[2] if prev and not gap and not reset and prev[0]//60==ts//60 else 0
        # Crossing a minute boundary makes the cumulative increment ambiguous.
        reliable=bool(prev and not gap and not reset and prev[0]//60==ts//60)
        if key not in self.pending:
            self.pending[key]=dict(symbol=symbol,candle_time=bucket,open=price,high=price,low=price,close=price,
              volume=0,tick_count=0,first_event_time=ts,last_event_time=ts,
              is_partial=int(ts-bucket>1),volume_reliable=0,gap_detected=int(gap or reset))
            # A first observation cannot establish complete minute volume.
            b=self.pending[key]
            b["volume_reliable"]=int(bool(prev) and not gap and not reset and ts-bucket<=1 and vol==prev[2])
        b=self.pending[key]
        b["high"]=max(b["high"],price); b["low"]=min(b["low"],price); b["close"]=price
        b["volume"]+=max(0,delta); b["tick_count"]+=1; b["last_event_time"]=ts
        if gap or reset: b["gap_detected"]=1; b["volume_reliable"]=0
        self.last[symbol]=(ts,price,vol)
        self.stats["accepted"]+=1
        self.finalize(int(received.timestamp())-35)

    def finalize(self,watermark):
        for key in list(self.pending):
            if key[1]+60<=watermark:
                b=self.pending.pop(key)
                if key[1]+60-b["last_event_time"]>self.gap_seconds:
                    b["is_partial"]=1; b["volume_reliable"]=0
                self.save(b)

    @staticmethod
    def save(b):
        with connect() as c:
            c.execute("""INSERT INTO live_intraday_bars
              (symbol,exchange,resolution,candle_time,open,high,low,close,volume,tick_count,first_event_time,last_event_time,is_partial,volume_reliable,gap_detected,source)
              VALUES (?,'NSE',1,?,?,?,?,?,?,?,?,?,?,?,?,'fyers_websocket')
              ON CONFLICT(symbol,exchange,resolution,candle_time) DO NOTHING""",
              tuple(b[k] for k in ("symbol","candle_time","open","high","low","close","volume","tick_count","first_event_time","last_event_time","is_partial","volume_reliable","gap_detected")))
