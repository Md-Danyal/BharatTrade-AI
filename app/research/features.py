"""Causal indicators on chronological, validated OHLCV frames."""
import numpy as np
import pandas as pd
from app.services.scanner import calculate_atr, calculate_rsi

def features(frame: pd.DataFrame) -> pd.DataFrame:
    f = frame.copy()
    c, h, l, v = (f[k].astype(float) for k in ("close","high","low","volume"))
    for n in (9,20,21,50):
        f[f"ema{n}"] = c.ewm(span=n, adjust=False, min_periods=n).mean()
    f["sma20"] = c.rolling(20).mean()
    f["rsi"] = calculate_rsi(c)
    f["atr"] = calculate_atr(f)
    f["macd"] = c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean()
    f["macd_signal"] = f.macd.ewm(span=9,adjust=False).mean()
    rmin, rmax = f.rsi.rolling(14).min(), f.rsi.rolling(14).max()
    f["stoch_rsi"] = (f.rsi-rmin)/(rmax-rmin).replace(0,np.nan)
    f["roc"] = c.pct_change(10)
    f["momentum"] = c-c.shift(10)
    sd = c.rolling(20).std()
    f["bb_upper"], f["bb_lower"] = f.sma20+2*sd, f.sma20-2*sd
    f["kc_upper"], f["kc_lower"] = f.ema20+2*f.atr, f.ema20-2*f.atr
    f["historical_vol"] = c.pct_change().rolling(20).std()*np.sqrt(252*375)
    f["vol_expansion"] = f.atr/f.atr.rolling(20).mean().replace(0,np.nan)
    f["volume_ma"] = v.rolling(20).mean().shift(1)
    f["relative_volume"] = v/f.volume_ma.replace(0,np.nan)
    if "volume_reliable" in f:
        reliable=f.volume_reliable.astype(bool)
        f["relative_volume"]=f.relative_volume.where(reliable.rolling(21).min().eq(1))
    f["obv"] = (np.sign(c.diff()).fillna(0)*v).cumsum()
    if "session" in f:
        pv = ((h+l+c)/3*v).groupby(f.session).cumsum()
        f["vwap"] = pv/v.groupby(f.session).cumsum().replace(0,np.nan)
        if "volume_reliable" in f:
            f["vwap"]=f.vwap.where(f.volume_reliable.astype(bool).groupby(f.session).cummin())
    else:
        f["vwap"] = np.nan
    f["vwap_deviation"] = c/f.vwap-1
    up, down = h.diff(), -l.diff()
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    smooth = lambda s: s.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    plus = 100*smooth(up.where((up>down)&(up>0),0))/smooth(tr).replace(0,np.nan)
    minus = 100*smooth(down.where((down>up)&(down>0),0))/smooth(tr).replace(0,np.nan)
    f["adx"] = smooth(100*(plus-minus).abs()/(plus+minus).replace(0,np.nan))
    mid = (h+l)/2
    upper, lower = mid+3*f.atr, mid-3*f.atr
    trend = np.full(len(f), np.nan)
    direction = np.zeros(len(f))
    for i in range(len(f)):
        if not np.isfinite(upper.iloc[i]):
            continue
        if i == 0 or not np.isfinite(trend[i-1]):
            direction[i] = 1
        else:
            if c.iloc[i-1] <= upper.iloc[i-1]:
                upper.iloc[i] = min(upper.iloc[i],upper.iloc[i-1])
            if c.iloc[i-1] >= lower.iloc[i-1]:
                lower.iloc[i] = max(lower.iloc[i],lower.iloc[i-1])
            direction[i] = 1 if c.iloc[i]>upper.iloc[i-1] else -1 if c.iloc[i]<lower.iloc[i-1] else direction[i-1]
        trend[i] = lower.iloc[i] if direction[i]>0 else upper.iloc[i]
    f["supertrend"], f["supertrend_direction"] = trend, direction
    f["resistance"] = h.rolling(20).max().shift(1)
    f["support"] = l.rolling(20).min().shift(1)
    f["swing_high"] = h.eq(h.rolling(5).max())
    f["swing_low"] = l.eq(l.rolling(5).min())
    f["bull_engulf"] = (c>f.open)&(c.shift()<f.open.shift())&(c>=f.open.shift())&(f.open<=c.shift())
    f["bear_engulf"] = (c<f.open)&(c.shift()>f.open.shift())&(c<=f.open.shift())&(f.open>=c.shift())
    return f

def regime(row, minute=None) -> str:
    if minute is not None and minute < 15:
        return "opening_volatility"
    if minute is not None and minute >= 345:
        return "late_session"
    if pd.isna(row.get("adx")) or pd.isna(row.get("atr")):
        return "insufficient"
    if row.vol_expansion > 2.5:
        return "unstable"
    if row.vol_expansion > 1.5:
        return "high_volatility"
    if row.vol_expansion < .65:
        return "low_volatility"
    if row.adx < 20:
        return "sideways"
    bullish = row.ema20 > row.ema50
    return ("strong_" if row.adx >= 30 else "weak_") + ("bullish" if bullish else "bearish")
