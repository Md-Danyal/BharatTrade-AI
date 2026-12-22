"""Market context from timestamped, read-only data snapshots."""
from datetime import datetime
from zoneinfo import ZoneInfo
from app.db import connect

IST=ZoneInfo("Asia/Kolkata")

def breadth():
    now=int(datetime.now(IST).timestamp())
    today=datetime.now(IST).date().isoformat()
    with connect() as c:
        rows=c.execute("""SELECT b.symbol,b.close FROM live_intraday_bars b
          JOIN (SELECT symbol,MAX(candle_time) ts FROM live_intraday_bars
          WHERE is_partial=0 AND gap_detected=0 AND candle_time BETWEEN ? AND ? GROUP BY symbol) latest
          ON b.symbol=latest.symbol AND b.candle_time=latest.ts
          WHERE b.is_partial=0 AND b.gap_detected=0""",(now-180,now-60)).fetchall()
        changes=[]
        for row in rows:
            bare=row["symbol"].removeprefix("NSE:").removesuffix("-EQ")
            prev=c.execute("SELECT close FROM daily_bars WHERE symbol=? AND series='EQ' AND trade_date<? ORDER BY trade_date DESC LIMIT 1",(bare,today)).fetchone()
            if prev: changes.append(row["close"]-prev[0])
    return dict(scope="Fresh observed symbols versus previous EOD close",count=len(changes),
                advancing=sum(x>0 for x in changes),declining=sum(x<0 for x in changes),
                unchanged=sum(x==0 for x in changes))

def indices():
    """Fetch index quotes on explicit request. Missing timestamps remain unknown."""
    from app.services.fyers_intraday import _get_fyers_client
    result=_get_fyers_client().quotes(data={"symbols":"NSE:NIFTY50-INDEX,NSE:NIFTYBANK-INDEX"})
    if not isinstance(result,dict) or result.get("s")!="ok":
        raise RuntimeError("Index quotes unavailable")
    now=int(datetime.now(IST).timestamp())
    out=[]
    for item in result.get("d",[]):
        v=item.get("v",{})
        try: ts=int(v.get("tt") or 0)
        except (ValueError,TypeError): ts=0
        out.append(dict(symbol=item.get("n"),price=v.get("lp"),change=v.get("ch"),
          timestamp=datetime.fromtimestamp(ts,IST).isoformat() if ts>0 else None,
          freshness="recent" if ts and 0<=now-ts<=120 else "stale or unknown"))
    return out
