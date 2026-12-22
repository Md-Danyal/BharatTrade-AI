"""Local research dashboard. Paper actions are explicitly requested."""
from dataclasses import asdict
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from app.research.schema import upgrade
from app.research import service,paper
from app.research.market import clock
from app.research.strategies import REGISTRY,Setup
from app.research.risk import Risk
from app.db import connect

st.set_page_config(page_title="BharatTrade AI",layout="wide")
upgrade()
st.title("BharatTrade AI")
st.caption("Indian equity research · simulated trading only · Asia/Kolkata")
pages=["Overview","Scanner","Charts","Paper trading","Strategy analytics","Data health","Configuration"]
page=st.sidebar.radio("Workspace",pages)
status=clock()
st.sidebar.write("NSE · "+status["state"])
st.sidebar.caption(status["timestamp"])
st.sidebar.caption(status["note"])
symbols=service.universe()
if page=="Overview":
    st.subheader("Market overview")
    st.write(status)
    cov=service.coverage()
    cols=st.columns(4)
    for col,key in zip(cols,["available","historical","subscribed","fresh"]):
        col.metric(key.title(),cov[key])
    st.info("Live coverage includes only symbols with recent observed ticks. Start the collector separately.")
    from app.research.context import breadth,indices
    st.subheader("Observed breadth")
    st.write(breadth())
    st.subheader("Index context")
    st.caption("Index quotes require an active FYERS data entitlement.")
    if st.button("Fetch NIFTY and BANK NIFTY quotes"):
        try: st.dataframe(pd.DataFrame(indices()),hide_index=True)
        except Exception: st.warning("Index quotes unavailable. Check the data connection.")
    if symbols:
        sym=st.selectbox("Regime symbol",symbols)
        f,q,fresh=service.analyse(sym)
        if fresh and not f.empty:
            from app.research.features import regime
            st.write("Stock regime",regime(f.iloc[-1],int(f.minute.iloc[-1])))
        else: st.caption("No fresh stock regime available.")
elif page=="Scanner":
    st.subheader("Live research scanner")
    if not symbols: st.info("Configure a watchlist first.")
    if st.button("Refresh scanner"):
        st.session_state["scan"]=service.scan(symbols)
    rows=st.session_state.get("scan",[])
    if rows:
        df=pd.DataFrame(rows)
        actions=st.multiselect("Actions",["BUY","SELL","WAIT","NO TRADE"])
        if actions: df=df[df.action.isin(actions)]
        search=st.text_input("Search symbols")
        if search: df=df[df.symbol.str.contains(search.upper(),regex=False)]
        if "strategy" in df:
            chosen=st.multiselect("Strategies",list(REGISTRY))
            if chosen: df=df[df.strategy.isin(chosen)]
            order=st.selectbox("Sort by",["score","net_rr"])
            df=df.sort_values(order,ascending=False,na_position="last")
        st.dataframe(df,hide_index=True)
        setups=[x for x in rows if "strategy" in x]
        if setups:
            choice=st.selectbox("Setup",range(len(setups)),format_func=lambda i: setups[i]["symbol"]+" · "+setups[i]["strategy"])
            x=setups[choice]; st.json(x)
            if st.button("Simulate entry"):
                try:
                    current=next(v for v in service.scan([x["symbol"]]) if v.get("strategy")==x["strategy"])
                    obj=Setup(**{k:v for k,v in current.items() if k in Setup.__dataclass_fields__})
                    paper.enter(obj,int(datetime.now(ZoneInfo("Asia/Kolkata")).timestamp()))
                    st.success("Paper position opened.")
                except (ValueError,StopIteration) as e: st.warning(str(e) or "Setup no longer eligible.")
    st.caption("Scores are technical rankings. Unvalidated setups remain WAIT. Refresh before using a setup.")
elif page=="Charts":
    st.subheader("Candle analysis")
    source=st.radio("Source",["historical","live"],horizontal=True)
    sym=st.text_input("FYERS symbol","NSE:SBIN-EQ").strip().upper()
    resolution=st.selectbox("Minutes",[1,5])
    if st.button("Load chart"):
        f,q,fresh=service.analyse(sym,resolution,source)
        if f.empty: st.info("No eligible candles.")
        else:
            st.caption(f"{source} · quality {q} · fresh {fresh}")
            f=f.tail(200)
            x=pd.to_datetime(f.candle_time,unit="s",utc=True).dt.tz_convert("Asia/Kolkata")
            fig=make_subplots(rows=4,cols=1,shared_xaxes=True,vertical_spacing=.03,row_heights=[.55,.15,.15,.15])
            fig.add_trace(go.Candlestick(x=x,open=f.open,high=f.high,low=f.low,close=f.close,name="Price"),row=1,col=1)
            for k in ["ema9","ema20","ema50","vwap","support","resistance"]:
                fig.add_trace(go.Scatter(x=x,y=f[k],name=k,mode="lines"),row=1,col=1)
            fig.add_trace(go.Bar(x=x,y=f.volume.where(f.volume_reliable.astype(bool)),name="Reliable volume"),row=2,col=1)
            fig.add_trace(go.Scatter(x=x,y=f.rsi,name="RSI"),row=3,col=1)
            for k in ["macd","macd_signal","atr"]:
                fig.add_trace(go.Scatter(x=x,y=f[k],name=k),row=4,col=1)
            fig.update_layout(height=800,xaxis_rangeslider_visible=False)
            st.plotly_chart(fig,width="stretch",alt="Price, moving averages, volume and momentum over time")
elif page=="Paper trading":
    st.subheader("Paper journal")
    ps=paper.marked_positions()
    if ps: st.dataframe(pd.DataFrame(ps),hide_index=True)
    st.json(paper.performance())
    with st.expander("Simulated orders and fills"):
        st.dataframe(pd.DataFrame(paper.orders()),hide_index=True)
    sym=st.text_input("Symbol to update","NSE:SBIN-EQ").upper()
    if st.button("Apply completed live candles"):
        from app.research.market import candles
        f=candles(sym,1,"live",5000)
        if not f.empty: paper.mark(sym,f[(f.is_partial==0)&(f.gap_detected==0)])
        st.success("Journal updated from available candles.")
    opened=[p for p in ps if p["closed"] is None]
    if opened:
        pid=st.selectbox("Position to close", [p["id"] for p in opened])
        if st.button("Simulate exit at latest fresh close"):
            from app.research.market import candles
            p=next(p for p in opened if p["id"]==pid)
            f=candles(p["symbol"],1,"live",1)
            now=int(datetime.now(ZoneInfo("Asia/Kolkata")).timestamp())
            if f.empty or not 0<=now-int(f.candle_time.iloc[-1])-60<=120:
                st.warning("No fresh completed candle.")
            else:
                st.write("Net P&L",paper.close_position(pid,float(f.close.iloc[-1]),now))
elif page=="Strategy analytics":
    st.subheader("Walk-forward research")
    sym=st.text_input("FYERS symbol","NSE:SBIN-EQ").upper()
    strategy=st.selectbox("Strategy",list(REGISTRY))
    resolution=st.selectbox("Minutes",[1,5])
    if st.button("Run historical evaluation"):
        try:
            r=service.backtest(sym,strategy,resolution)
            st.write(r["validation"]); st.json(r["out_of_sample"])
        except ValueError as e: st.warning(str(e))
    with connect() as c:
        rows=c.execute("SELECT at,strategy,payload FROM backtest_runs ORDER BY id DESC LIMIT 50").fetchall()
    for r in rows:
        import json
        st.write(r["strategy"],json.loads(r["payload"]).get("validation"))
elif page=="Data health":
    st.subheader("Feed and candle health")
    st.json(service.coverage())
    with connect() as c:
        st.dataframe(pd.read_sql_query("SELECT * FROM feed_state ORDER BY symbol",c))
        st.dataframe(pd.read_sql_query("SELECT * FROM quality_events ORDER BY id DESC LIMIT 100",c))
        st.write(pd.read_sql_query("SELECT count(*) AS candles, coalesce(sum(tick_count),0) AS ticks, coalesce(sum(gap_detected),0) AS gaps FROM live_intraday_bars",c))
    st.caption("Historical and live candles are stored separately. Subscription counts reflect observed ticks.")
else:
    st.subheader("Risk controls")
    r=asdict(paper.risk_config())
    with st.form("risk"):
        values={k:st.number_input(k.replace("_"," ").title(),value=v,min_value=0 if isinstance(v,int) else 0.0) for k,v in r.items()}
        if st.form_submit_button("Save risk settings"):
            try: paper.configure(Risk(**values)); st.success("Saved.")
            except ValueError as e: st.warning(str(e))
    st.subheader("Watchlist")
    with st.form("watch"):
        text=st.text_area("One FYERS symbol per line","\n".join(symbols))
        if st.form_submit_button("Save watchlist"):
            from app.research.routes import put_watch,Watch
            try: put_watch(Watch(symbols=[s.strip() for s in text.splitlines() if s.strip()])); st.success("Saved.")
            except Exception: st.warning("Use NSE:SYMBOL-EQ symbols.")
    if st.button("Select liquid stocks from EOD history"):
        from app.research.routes import select_watch
        select_watch(50,20.,10000000.)
        st.success("Watchlist updated.")
    from app.research import settings
    from app.research.costs import Costs
    st.subheader("Strategy and risk controls")
    active=settings.get("strategies",list(REGISTRY))
    selected=st.multiselect("Active strategies",list(REGISTRY),default=active)
    if st.button("Save active strategies"):
        settings.put("strategies",selected); st.success("Saved.")
    locked=st.checkbox("Disable new signals and paper entries",value=settings.locked())
    if st.button("Save kill switch"):
        settings.set_lock(locked); st.success("Saved.")
    from app.research.universe import Filters
    st.subheader("Universe filters")
    with st.form("universe_filters"):
        vals={k:st.number_input(k.replace("_"," ").title(),value=float(v),min_value=0.0) for k,v in asdict(settings.filters()).items()}
        if st.form_submit_button("Save universe filters"):
            try: settings.put("universe_filters",asdict(Filters(**vals))); st.success("Saved.")
            except ValueError as e: st.warning(str(e))
    st.subheader("Sector assignments")
    import json
    with st.form("sectors"):
        sector_text=st.text_area("Symbol to sector mapping in JSON",json.dumps(settings.get("sectors",{}),indent=2))
        if st.form_submit_button("Save sectors"):
            try:
                from app.research.controls import sectors,Sectors
                sectors(Sectors(sectors=json.loads(sector_text))); st.success("Saved.")
            except Exception: st.warning("Enter a JSON object mapping FYERS symbols to sector names.")
    st.subheader("Exchange calendar")
    with st.form("calendar"):
        day=st.date_input("Session date")
        is_open=st.checkbox("Market open on this date")
        if st.form_submit_button("Save session override"):
            from app.research.controls import session,Session
            session(Session(date=day,is_open=is_open)); st.success("Saved.")
    st.subheader("Estimated transaction costs")
    with st.form("costs"):
        values={k:st.number_input(k.replace("_"," ").title(),value=float(v),min_value=0.0,format="%.6f") for k,v in asdict(settings.costs()).items()}
        if st.form_submit_button("Save cost schedule"):
            try: settings.put("costs",asdict(Costs(**values))); st.success("Saved.")
            except ValueError as e: st.warning(str(e))
    st.caption("FYERS credentials are read from the existing .env file. The dashboard never displays them.")
