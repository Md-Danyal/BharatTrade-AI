"""Purged chronological logistic-regression research using NumPy."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from app.db import connect
from app.research.features import features
from app.research import settings

FEATURES=["rsi","adx","roc","atr_pct","ema_spread","relative_volume","vol_expansion","vwap_deviation"]
IST=ZoneInfo("Asia/Kolkata")

def design(frame):
    f=features(frame.sort_values("candle_time").reset_index(drop=True))
    f["atr_pct"]=f.atr/f.close
    f["ema_spread"]=f.ema20/f.ema50-1
    return f.replace([np.inf,-np.inf],np.nan)

def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-35,35)))

def fit(x,y):
    mean=x.mean(axis=0); scale=x.std(axis=0); scale=np.where(scale>1e-12,scale,1.)
    a=np.column_stack((np.ones(len(x)),(x-mean)/scale))
    beta=np.zeros(a.shape[1])
    penalty=np.eye(len(beta)); penalty[0,0]=0
    for _ in range(50):
        p=sigmoid(a@beta)
        gradient=a.T@(p-y)+penalty@beta
        hessian=(a.T*(p*(1-p)))@a+penalty+np.eye(len(beta))*1e-8
        step=np.linalg.solve(hessian,gradient)
        beta-=np.clip(step,-2,2)
        if np.max(np.abs(step))<1e-6: break
    return mean,scale,beta

def predict(x,model):
    mean,scale,beta=model
    return sigmoid(beta[0]+((x-mean)/scale)@beta[1:])

def select_features(x,y):
    """Rank on training labels and remove strongly correlated features."""
    frame=pd.DataFrame(x,columns=FEATURES)
    scores=frame.apply(lambda s:abs(s.corr(pd.Series(y)))).fillna(0).sort_values(ascending=False)
    chosen=[]
    for key in scores.index:
        if frame[key].std()==0: continue
        if all(abs(frame[key].corr(frame[old]))<.9 for old in chosen):
            chosen.append(key)
        if len(chosen)==5: break
    if not chosen: raise ValueError("No varying features")
    return chosen

def evaluate(frame,horizon=5):
    if horizon<1 or horizon>30: raise ValueError("Invalid horizon")
    f=design(frame)
    future=f.close.shift(-horizon); next_open=f.open.shift(-1)
    same=f.session.eq(f.session.shift(-horizon))
    costs=settings.costs()
    threshold=2*(costs.slippage_bps+costs.spread_bps/2)/10000 + 2*(costs.brokerage_rate+costs.exchange+costs.sebi+costs.ipft+costs.stt+costs.stamp)*1.18
    f["label"]=(future/next_open-1>threshold).astype(int)
    f=f[same & future.notna() & next_open.notna() & f.volume_reliable.astype(bool)].dropna(subset=FEATURES)
    if len(f)<200: raise ValueError("At least 200 eligible observations required")
    x=f[FEATURES].to_numpy(); y=f.label.to_numpy()
    bounds=np.linspace(len(f)//4,len(f),4,dtype=int)
    folds=[]; model=None
    for start,end in zip(bounds,bounds[1:]):
        train_end=start-horizon
        if train_end<30 or len(np.unique(y[:train_end]))<2: continue
        selected=select_features(x[:train_end],y[:train_end])
        columns=[FEATURES.index(k) for k in selected]
        model=fit(x[:train_end,columns],y[:train_end])
        prob=predict(x[start:end,columns],model); yt=y[start:end]
        ranks=pd.Series(prob).rank().to_numpy()
        positives=int(yt.sum()); negatives=len(yt)-positives
        auc=float((ranks[yt==1].sum()-positives*(positives+1)/2)/(positives*negatives)) if positives and negatives else None
        folds.append(dict(start=int(f.candle_time.iloc[start]),end=int(f.candle_time.iloc[end-1]),
          accuracy=float(np.mean((prob>=.5)==yt)),baseline=float(max(yt.mean(),1-yt.mean())),
          brier=float(np.mean((prob-yt)**2)),auc=auc,features=selected))
    if model is None: raise ValueError("Insufficient class variation")
    mean,scale,beta=model
    baseline={}
    for j,key in enumerate(selected):
        values=x[:train_end,columns[j]]
        edges=np.unique(np.quantile(values,[.1,.2,.3,.4,.5,.6,.7,.8,.9]))
        counts=np.bincount(np.searchsorted(edges,values),minlength=len(edges)+1)
        baseline[key]=dict(edges=edges.tolist(),fractions=(counts/counts.sum()).tolist())
    artifact=dict(features=selected,horizon=horizon,baseline=baseline,trained_through=int(f.candle_time.iloc[train_end-1]),
      coefficients=beta[1:].tolist(),intercept=float(beta[0]),mean=mean.tolist(),scale=scale.tolist(),folds=folds,
      usage="Research only. Independent calibration and validation required before use.")
    at=int(datetime.now(IST).timestamp())
    with connect() as c:
        cur=c.execute("INSERT INTO model_versions(at,payload) VALUES (?,?)",(at,json.dumps(artifact)))
        c.execute("INSERT INTO model_evaluations(model_id,at,payload) VALUES (?,?,?)",(cur.lastrowid,at,json.dumps(folds)))
        artifact["model_id"]=cur.lastrowid
    return artifact

def monitor(model_id,frame):
    with connect() as c:
        row=c.execute("SELECT payload FROM model_versions WHERE id=?",(model_id,)).fetchone()
    if not row: raise ValueError("Model not found")
    artifact=json.loads(row[0])
    f=design(frame)
    selected=artifact["features"]
    f=f[f.candle_time>artifact["trained_through"]].dropna(subset=selected)
    if len(f)<50: raise ValueError("At least 50 later eligible observations required")
    psi={}
    for key in selected:
        base=artifact["baseline"][key]
        counts=np.bincount(np.searchsorted(base["edges"],f[key].to_numpy()),minlength=len(base["fractions"]))
        actual=np.maximum(counts/counts.sum(),.0001)
        expected=np.maximum(base["fractions"],.0001)
        psi[key]=float(np.sum((actual-expected)*np.log(actual/expected)))
    report=dict(observations=len(f),population_stability_index=psi)
    with connect() as c:
        c.execute("INSERT INTO model_evaluations(model_id,at,payload) VALUES (?,?,?)",
                  (model_id,int(datetime.now(IST).timestamp()),json.dumps(report)))
    return report
