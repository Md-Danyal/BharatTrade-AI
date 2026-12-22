"""Point-in-time liquidity and price filters."""
from dataclasses import dataclass
from bisect import bisect_left
import math
from app.db import connect

@dataclass(frozen=True)
class Filters:
    min_price: float=20.
    max_price: float=100000.
    min_average_daily_value: float=10000000.

    def __post_init__(self):
        if not all(math.isfinite(x) for x in vars(self).values()) or self.min_price<=0 or self.max_price<self.min_price or self.min_average_daily_value<0:
            raise ValueError("Invalid universe filters")

    def accepts(self,row):
        v=row.get("average_daily_value")
        return self.min_price<=row.close<=self.max_price and v is not None and math.isfinite(v) and v>=self.min_average_daily_value

def annotate(frame,symbol):
    """Use only EOD sessions strictly preceding each intraday session."""
    if frame.empty: return frame
    import pandas as pd
    f=frame.copy()
    bare=symbol.removeprefix("NSE:").removesuffix("-EQ")
    with connect() as c:
        rows=c.execute("SELECT trade_date,close,volume FROM daily_bars WHERE symbol=? AND series='EQ' AND trade_date<? ORDER BY trade_date",
                       (bare,str(f.session.max()))).fetchall()
    dates=[r[0] for r in rows]
    values=pd.Series([float(r[1])*int(r[2]) for r in rows],dtype=float).rolling(20).mean().tolist()
    f["average_daily_value"]=[values[i] if (i:=bisect_left(dates,str(day))-1)>=0 else float("nan") for day in f.session]
    return f
