"""Research-grade Binance USD-M perpetual strategy lab.

Public matrix: 10 symbols x 3 timeframes; see docs/BACKTEST_PROTOCOL.md.

Signals are evaluated on closed bars and executed at the next bar open.
Missing non-OHLCV data disables the relevant strategy; it is never imputed.
This is a research simulator, not a live trading bot.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable
import numpy as np
import pandas as pd

OPTIONAL = {
    "funding": ["funding_rate"], "oi": ["open_interest"],
    "positioning": ["top_long_short_ratio", "global_long_short_ratio"],
    "flow": ["taker_buy_base", "taker_sell_base", "cvd"],
    "liquidations": ["long_liquidations", "short_liquidations"],
    "book": ["bid_depth", "ask_depth", "book_imbalance"],
    "basis": ["spot_close", "perp_mark"],
    "options": ["implied_volatility", "put_call_skew", "gamma_exposure"],
    "cross_asset": ["btc_return", "market_return", "peer_return"],
}
@dataclass(frozen=True)
class Strategy:
    id: int
    name: str
    family: str
    required: tuple[str, ...]
    description: str
    signal: Callable[[pd.DataFrame], pd.Series]

def _s(x, n=20): return x.rolling(n, min_periods=n).mean()
def _ema(x, n): return x.ewm(span=n, adjust=False).mean()
def _z(x, n=50):
    m=x.rolling(n,min_periods=n).mean(); d=x.rolling(n,min_periods=n).std()
    return (x-m)/d.replace(0,np.nan)
def _rsi(x,n=14):
    d=x.diff(); up=d.clip(lower=0).ewm(alpha=1/n,adjust=False).mean()
    dn=(-d.clip(upper=0)).ewm(alpha=1/n,adjust=False).mean()
    return 100-100/(1+up/dn.replace(0,np.nan))
def _atr(d,n=14):
    pc=d.close.shift()
    tr=pd.concat([(d.high-d.low),(d.high-pc).abs(),(d.low-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/n,adjust=False).mean()
def _dir(x):
    idx=x.index if hasattr(x,"index") else None
    return pd.Series(np.where(x>0,1,np.where(x<0,-1,0)),index=idx,dtype=float)
def _cross(a,b): return _dir(a-b)
def _col(d,c): return d[c] if c in d else pd.Series(np.nan,index=d.index)
def _rolling_rank(x,n=100):
    return x.rolling(n,min_periods=n).apply(lambda a: pd.Series(a).rank(pct=True).iloc[-1],raw=False)

def build_features(raw: pd.DataFrame) -> pd.DataFrame:
    d=raw.copy()
    d.columns=[str(c).lower() for c in d.columns]
    required={"open","high","low","close","volume"}
    missing=required-set(d.columns)
    if missing: raise ValueError(f"Missing required OHLCV columns: {sorted(missing)}")
    for c in required: d[c]=pd.to_numeric(d[c],errors="coerce")
    for c in {name for group in OPTIONAL.values() for name in group}:
        if c in d.columns: d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["open","high","low","close","volume"]).sort_index()
    d=d[~d.index.duplicated(keep="last")]
    d["ret"]=d.close.pct_change(fill_method=None)
    if not isinstance(d.index, pd.DatetimeIndex):
        # Preserve deterministic order; time-of-day strategy is explicitly unavailable.
        pass
    d["atr"]=_atr(d)
    d["atr_pct"]=d.atr/d.close
    d["ema_fast"]=_ema(d.close,12); d["ema_slow"]=_ema(d.close,48)
    d["ema_trend"]=_ema(d.close,200)
    d["rsi"]=_rsi(d.close)
    d["vol_z"]=_z(d.volume,50)
    d["range"]=(d.high-d.low)/d.close
    d["range_z"]=_z(d.range,50)
    d["vwap_proxy"]=(d.close*d.volume).rolling(48).sum()/d.volume.rolling(48).sum()
    d["don_hi"]=d.high.shift(1).rolling(20).max()
    d["don_lo"]=d.low.shift(1).rolling(20).min()
    d["ret_z"]=_z(d.ret,50)
    d["momentum_12"]=d.close.pct_change(12,fill_method=None)
    d["momentum_48"]=d.close.pct_change(48,fill_method=None)
    d["momentum_96"]=d.close.pct_change(96,fill_method=None)
    d["volatility"] = d.ret.rolling(48).std()
    d["vol_rank"]=_rolling_rank(d.volatility,200)
    d["funding_z"]=_z(_col(d,"funding_rate"),100)
    d["oi_change"]=_col(d,"open_interest").pct_change(fill_method=None)
    d["oi_z"]=_z(d.oi_change,50)
    d["book_imbalance"]=_col(d,"book_imbalance")
    if "taker_sell_base" not in d and "taker_buy_base" in d:
        d["taker_sell_base"]=(d["volume"]-d["taker_buy_base"]).clip(lower=0)
    d["flow_imbalance"]=(_col(d,"taker_buy_base")-_col(d,"taker_sell_base"))/(_col(d,"taker_buy_base")+_col(d,"taker_sell_base"))
    if "taker_buy_base" in d and "taker_sell_base" in d:
        d["cvd"]=(_col(d,"taker_buy_base")-_col(d,"taker_sell_base")).cumsum()
    if "cvd" in d: d["cvd_div"]=_z(d.cvd.diff(12),50)-_z(d.close.pct_change(12,fill_method=None),50)
    else: d["cvd_div"]=np.nan
    d["liq_imbalance"]=(_col(d,"short_liquidations")-_col(d,"long_liquidations"))/(_col(d,"short_liquidations")+_col(d,"long_liquidations"))
    d["positioning_z"]=_z(_col(d,"top_long_short_ratio"),100)
    d["global_positioning_z"]=_z(_col(d,"global_long_short_ratio"),100)
    d["basis"]=_col(d,"perp_mark")/_col(d,"spot_close")-1
    d["basis_z"]=_z(d.basis,100)
    d["iv_z"]=_z(_col(d,"implied_volatility"),100)
    d["skew_z"]=_z(_col(d,"put_call_skew"),100)
    d["gamma"]=_col(d,"gamma_exposure")
    d["btc_ret"]=_col(d,"btc_return")
    d["market_ret"]=_col(d,"market_return")
    d["peer_ret"]=_col(d,"peer_return")
    return d

def _mk(i,name,fam,req,desc,fn):
    return Strategy(i,name,fam,tuple(req),desc,fn)

def strategy_catalog():
    """60 distinct candidate rules. A signal of +1/-1 means long/short."""
    S=[]
    add=lambda *a:S.append(_mk(*a))
    c=lambda d:d.close
    # 1-10: liquidation / microstructure
    add(1,"Liquidation Cascade Reversal","liquidity",("long_liquidations","short_liquidations"),"Fade extreme one-sided forced liquidation after price extension.",lambda d:_dir(-_z(d.liq_imbalance,50)*((d.rsi-50)/50)))
    add(2,"Liquidation Cluster Magnet","liquidity",("long_liquidations","short_liquidations"),"Trade toward the dominant liquidation-side pressure.",lambda d:_dir(d.liq_imbalance))
    add(3,"Stop-Hunt Reversal","liquidity",(),"Failed 20-bar breakout with close back inside prior range.",lambda d:_dir(np.where((d.low<d.don_lo)&(c(d)>d.don_lo),1,np.where((d.high>d.don_hi)&(c(d)<d.don_hi),-1,0))))
    add(4,"Orderbook Absorption","microstructure",("book_imbalance",),"Price/visible depth disagreement as absorption proxy.",lambda d:_dir(-d.book_imbalance*d.ret))
    add(5,"Hidden Liquidity Replenishment","microstructure",("bid_depth","ask_depth"),"Repeated depth imbalance; requires event-level book snapshots.",lambda d:_dir(_z(d.bid_depth-d.ask_depth,30)))
    add(6,"CVD Divergence","microstructure",("cvd",),"Price and cumulative volume delta divergence.",lambda d:_dir(d.cvd_div))
    add(7,"Aggressive Flow Exhaustion","microstructure",("taker_buy_base","taker_sell_base"),"Extreme taker imbalance against fading price momentum.",lambda d:_dir(-_z(d.flow_imbalance,50)*d.momentum_12))
    add(8,"Liquidity Vacuum Breakout","liquidity",("bid_depth","ask_depth"),"Breakout with unusually thin displayed depth.",lambda d:_dir((c(d)-d.don_hi).where(c(d)>d.don_hi,0)-(d.don_lo-c(d)).where(c(d)<d.don_lo,0)) )
    add(9,"Failed Auction Reversal","structure",(),"Close returns inside prior 20-bar auction range.",lambda d:_dir(np.where((d.high>d.don_hi)&(c(d)<d.don_hi),-1,np.where((d.low<d.don_lo)&(c(d)>d.don_lo),1,0))))
    add(10,"Liquidation Imbalance Momentum","liquidity",("long_liquidations","short_liquidations"),"Follow dominant forced liquidation flow.",lambda d:_dir(d.liq_imbalance))
    # 11-20 derivatives
    add(11,"Funding Extremity Reversal","derivatives",("funding_rate",),"Fade extreme funding z-score against price trend.",lambda d:_dir(-d.funding_z))
    add(12,"Funding Momentum Continuation","derivatives",("funding_rate",),"Follow price momentum when funding is not extreme.",lambda d:_dir(d.momentum_48.where(d.funding_z.abs()<1.5,0)))
    add(13,"Open Interest Divergence","derivatives",("open_interest",),"Price/OI directional disagreement.",lambda d:_dir(d.oi_change-d.ret*10))
    add(14,"OI Expansion Breakout","derivatives",("open_interest",),"Breakout confirmed by rising open interest.",lambda d:_dir(_cross(c(d),d.don_hi).where(d.oi_change>0,0)-_cross(c(d),d.don_lo).where(d.oi_change>0,0)))
    add(15,"OI Flush Reversal","derivatives",("open_interest",),"Sharp OI contraction with stretched RSI.",lambda d:_dir(-d.ret_z.where(d.oi_z<-1.5,0)))
    add(16,"Long Short Crowding Reversal","derivatives",("top_long_short_ratio",),"Fade extreme top-trader positioning.",lambda d:_dir(-d.positioning_z))
    add(17,"Basis Compression Expansion","derivatives",("spot_close","perp_mark"),"Trade directional price expansion after basis compression.",lambda d:_dir(d.momentum_12.where(d.basis_z.abs()<0.5,0)))
    add(18,"Funding Acceleration","derivatives",("funding_rate",),"Trade changes in funding expectations with price confirmation.",lambda d:_dir(d.funding_z.diff().where(d.momentum_12*d.funding_z.diff()>0,0)))
    add(19,"Perpetual Premium Dislocation","derivatives",("spot_close","perp_mark"),"Fade extreme perpetual premium.",lambda d:_dir(-d.basis_z))
    add(20,"Funding-Basis Regime Switch","derivatives",("funding_rate","spot_close","perp_mark"),"Switch directional bias based on funding and basis extremes.",lambda d:_dir(-(d.funding_z+d.basis_z)))
    # 21-30 cross asset
    add(21,"Cross-Sectional Residual Momentum","cross_asset",("market_return",),"Momentum after subtracting market beta; needs panel preprocessing.",lambda d:_dir(d.ret-d.market_ret))
    add(22,"Volatility-Normalized Momentum","quant",(),"Momentum scaled by realized volatility.",lambda d:_dir(d.momentum_48/d.volatility))
    add(23,"Lead-Lag Coin Propagation","cross_asset",("peer_return",),"Trade lagged peer returns.",lambda d:_dir(d.peer_ret.shift(1)))
    add(24,"BTC-to-Altcoin Transmission","cross_asset",("btc_return",),"Trade delayed BTC impulse in altcoins.",lambda d:_dir(d.btc_ret.shift(2)))
    add(25,"Coin Relationship Breakdown","cross_asset",("peer_return",),"Fade extreme rolling residual from peer.",lambda d:_dir(-_z(d.ret-d.peer_ret,100)))
    add(26,"Cross-Exchange Price Dislocation","cross_asset",("exchange_return",),"Trade synchronized cross-venue price dislocation; requires a second venue feed.",lambda d:_dir(-_z(d.ret-d.exchange_return,50)))
    add(27,"Perpetual-Spot Statistical Arbitrage","derivatives",("spot_close","perp_mark"),"Mean-revert perpetual/spot basis.",lambda d:_dir(-d.basis_z))
    add(28,"Volatility-Adjusted Pairs Trading","cross_asset",("peer_return",),"Mean-revert beta-adjusted peer residual.",lambda d:_dir(-_z(d.ret-d.peer_ret,100)))
    add(29,"Correlation Regime Reversal","cross_asset",("peer_return",),"Trade residuals when rolling correlation breaks down.",lambda d:_dir(-_z(d.ret-d.peer_ret,50).where(d.ret.rolling(30).corr(d.peer_ret).abs()<0.3,0)))
    add(30,"Residual Mean Reversion","cross_asset",("market_return",),"Mean-revert market-adjusted residual.",lambda d:_dir(-_z(d.ret-d.market_ret,100)))
    # 31-40 volatility / structure
    add(31,"Volatility Risk Premium Proxy","volatility",("implied_volatility",),"Compare implied and realized volatility; options feed required.",lambda d:_dir(-_z(d.iv_z-d.volatility,100)))
    add(32,"Volatility Compression Memory","volatility",(),"Breakout after persistent low realized volatility.",lambda d:_dir((c(d)-d.don_hi).where((d.vol_rank<0.2)&(c(d)>d.don_hi),0)-(d.don_lo-c(d)).where((d.vol_rank<0.2)&(c(d)<d.don_lo),0)))
    add(33,"Volatility Shock Continuation","volatility",(),"Follow directional return shock with expanding range.",lambda d:_dir(d.ret_z.where(d.range_z>1,0)))
    add(34,"Jump Reversal","volatility",(),"Fade extreme single-bar return jumps.",lambda d:_dir(-d.ret_z.where(d.ret_z.abs()>2.5,0)))
    add(35,"Intraday Volatility Seasonality","seasonality",(),"Historical time-of-day drift using only prior observations; requires timestamp index.",lambda d:_dir(d.ret.groupby(d.index.hour).transform(lambda x: x.shift(1).rolling(30,min_periods=10).mean())))
    add(36,"Multi-Scale Fractal Regime","structure",(),"Use agreement of short and long momentum horizons.",lambda d:_dir(d.momentum_12.where(d.momentum_12*d.momentum_96>0,0)))
    add(37,"Entropy-Based Trend Detection","quant",(),"Use return sign entropy as a trend persistence proxy.",lambda d:_dir(d.momentum_48.where(d.ret.rolling(30).apply(lambda x: -(pd.Series(x).value_counts(normalize=True)*np.log2(pd.Series(x).value_counts(normalize=True))).sum(),raw=False)<0.9,0)))
    add(38,"Hurst-Adaptive Trading","quant",(),"Approximate persistence using lagged return autocorrelation.",lambda d:_dir(d.momentum_48.where(d.ret.rolling(50).apply(lambda x: pd.Series(x).autocorr(),raw=False)>0.1,-d.ret_z.where(d.ret.rolling(50).apply(lambda x: pd.Series(x).autocorr(),raw=False)<-0.1,0))))
    add(39,"Change-Point Detection","quant",(),"Detect abrupt return mean shift using rolling z-score.",lambda d:_dir(d.ret_z.where(d.ret_z.abs()>2,0)))
    add(40,"Adaptive Range Expansion","structure",(),"Break prior range when current range expands.",lambda d:_dir((c(d)-d.don_hi).where((d.range_z>0.5)&(c(d)>d.don_hi),0)-(d.don_lo-c(d)).where((d.range_z>0.5)&(c(d)<d.don_lo),0)))
    # 41-50 model-based proxies
    add(41,"Hidden Markov Regime Proxy","machine_learning",(),"Transparent regime-state proxy; not a fitted HMM.",lambda d:_dir(d.momentum_48.where(d.vol_rank>0.5,0)))
    add(42,"Bayesian Signal Updating Proxy","machine_learning",(),"Rolling hit-rate-free Bayesian evidence proxy from returns.",lambda d:_dir(_s(d.ret,20)/d.ret.rolling(20).std())
    )
    add(43,"Online Learning Momentum","machine_learning",(),"Adaptive rolling linear trend proxy; not a trained ML model.",lambda d:_dir(d.close.pct_change(5,fill_method=None).rolling(30).mean()))
    add(44,"Reinforcement Learning Execution Proxy","machine_learning",(),"Volatility-aware entry timing proxy; no RL training.",lambda d:_dir(d.momentum_12.where(d.vol_rank<0.8,0)))
    add(45,"Meta-Labeling Filter Proxy","machine_learning",(),"Primary breakout filtered by trend and volume confirmation.",lambda d:_dir((c(d)-d.don_hi).where((c(d)>d.don_hi)&(d.vol_z>0)&(d.close>d.ema_trend),0)-(d.don_lo-c(d)).where((c(d)<d.don_lo)&(d.vol_z>0)&(d.close<d.ema_trend),0)))
    add(46,"Triple-Barrier Probability Proxy","machine_learning",(),"ATR-scaled directional barrier proxy; not a calibrated probability model.",lambda d:_dir(d.momentum_12/d.atr_pct))
    add(47,"Hawkes Event Clustering Proxy","microstructure",("long_liquidations","short_liquidations"),"Cluster forced-liquidation events; proper Hawkes fit is future work.",lambda d:_dir(_s(d.liq_imbalance,5)))
    add(48,"Order-Flow State Classification","microstructure",("taker_buy_base","taker_sell_base"),"Classify aggressive buy/sell flow states.",lambda d:_dir(d.flow_imbalance))
    add(49,"Ensemble Regime Allocation","ensemble",(),"Vote across trend, breakout and reversal sub-signals.",lambda d:_dir((_dir(d.momentum_48)+_dir(c(d)-d.don_hi)+_dir(d.rsi-50))))
    add(50,"Adversarial Regime Breaker","risk",(),"Suppress momentum after abrupt volatility/return shocks.",lambda d:_dir(d.momentum_48.where((d.vol_rank<0.95)&(d.ret_z.abs()<2.5,0)))
    )
    # 51-60 carry/options/hybrid
    add(51,"Delta-Neutral Funding Carry","carry",("funding_rate",),"Carry exposure direction opposite funding; hedging legs not simulated.",lambda d:_dir(-d.funding_rate))
    add(52,"Dynamic Funding Carry","carry",("funding_rate",),"Funding carry signal scaled by funding z-score.",lambda d:_dir(-d.funding_z))
    add(53,"Funding Reversal + Liquidation Confirmation","hybrid",("funding_rate","long_liquidations","short_liquidations"),"Combine funding extremes and liquidation imbalance.",lambda d:_dir(-d.funding_z+d.liq_imbalance))
    add(54,"Options-Implied Volatility Transmission","options",("implied_volatility",),"Use IV changes as volatility-regime confirmation.",lambda d:_dir(d.momentum_12.where(d.iv_z.diff()>0,0)))
    add(55,"Put/Call Skew Transmission","options",("put_call_skew",),"Use options skew change as directional pressure proxy.",lambda d:_dir(-d.skew_z)
    )
    add(56,"Gamma Exposure Reversal","options",("gamma_exposure",),"Trade price reversal near gamma exposure sign changes.",lambda d:_dir(-d.gamma)
    )
    add(57,"Options-Perpetual Basis Arbitrage","options",("implied_volatility","spot_close","perp_mark"),"Options/perpetual relative-value signal; options pricing model required.",lambda d:_dir(-d.basis_z*d.iv_z))
    add(58,"Volatility Surface Regime Prediction","options",("implied_volatility","put_call_skew"),"Combine IV and skew regime shifts.",lambda d:_dir(d.iv_z.diff()-d.skew_z.diff()))
    add(59,"Derivatives Positioning Squeeze","hybrid",("open_interest","funding_rate","long_liquidations","short_liquidations"),"Combine OI, funding and liquidation imbalance.",lambda d:_dir(d.oi_z+d.liq_imbalance-d.funding_z))
    add(60,"Multi-Market Information Fusion","ensemble",("btc_return","market_return","funding_rate","open_interest"),"Fuse BTC, market, funding and OI features.",lambda d:_dir(d.btc_ret+d.market_ret+d.oi_change-d.funding_z))
    return S

def strategy_availability(df: pd.DataFrame, strategy: Strategy):
    missing=[c for c in strategy.required if c not in df.columns or df[c].notna().sum()==0]
    return (not missing, missing)

def run_signal(df: pd.DataFrame, strategy: Strategy) -> pd.Series:
    ok,missing=strategy_availability(df,strategy)
    if not ok: raise ValueError(f"{strategy.name} unavailable; missing populated columns: {missing}")
    s=strategy.signal(df).reindex(df.index).replace([np.inf,-np.inf],np.nan).fillna(0)
    return _dir(s).fillna(0)

def backtest(df: pd.DataFrame, signal: pd.Series, fee_bps=5.0, slippage_bps=2.0,
             funding_col="funding_payment_rate", stop_atr=2.0, target_rr=2.0,
             max_holding=96, allow_short=True):
    """Single-position simulator: closed-bar signal, next-open entry, ATR exits.

    Funding cash flows are applied only on rows containing an actual settlement
    event. If only a forward-filled funding signal is supplied, do not pass it
    as funding_col. Stop is assumed first when stop and target touch in one bar.
    """
    d=df.copy(); sig=signal.reindex(d.index).fillna(0).astype(int)
    if not allow_short: sig=sig.clip(lower=0)
    cost=(fee_bps+slippage_bps)/10000.0
    trades=[]; pos=0; entry_px=sl=tp=None; entry_i=None; bars=0; equity=1.0; blocked_direction=0
    for i in range(1,len(d)-1):
        row=d.iloc[i]; nxt=d.iloc[i+1]
        if pos:
            bars+=1
            exit_px=None; reason=None
            if pos==1:
                if row.low<=sl: exit_px=sl; reason="stop"
                elif row.high>=tp: exit_px=tp; reason="target"
            else:
                if row.high>=sl: exit_px=sl; reason="stop"
                elif row.low<=tp: exit_px=tp; reason="target"
            if exit_px is None and (sig.iloc[i]!=pos or bars>=max_holding):
                exit_px=float(nxt.open); reason="signal_flip" if sig.iloc[i]!=pos else "time"
            if exit_px is not None:
                gross=pos*(exit_px/entry_px-1)
                funding=0.0
                if funding_col in d.columns:
                    f=pd.to_numeric(d[funding_col].iloc[entry_i+1:i+1],errors="coerce").fillna(0)
                    funding=float((-pos*f).sum())
                net=gross-2*cost+funding
                equity*=max(0.000001,1+net)
                trades.append({"entry_time":d.index[entry_i],"exit_time":d.index[i],
                    "side":"LONG" if pos==1 else "SHORT","entry":entry_px,"exit":exit_px,
                    "gross_return":gross,"funding_return":funding,"net_return":net,
                    "bars":bars,"exit_reason":reason,"equity":equity})
                blocked_direction=pos
                pos=0; entry_px=sl=tp=None; entry_i=None; bars=0
        current_signal=int(sig.iloc[i])
        if current_signal==0:
            blocked_direction=0
        if not pos and current_signal!=0 and current_signal!=blocked_direction:
            candidate=current_signal; atr=float(d.atr.iloc[i]) if "atr" in d and pd.notna(d.atr.iloc[i]) else np.nan
            if not np.isfinite(atr) or atr<=0: continue
            pos=candidate; entry_i=i+1; entry_px=float(nxt.open)
            sl=entry_px-pos*stop_atr*atr
            tp=entry_px+pos*stop_atr*atr*target_rr
    # Mark any still-open position to the last close so no trade disappears.
    if pos and entry_i is not None:
        last_i=len(d)-1; exit_px=float(d.close.iloc[last_i])
        gross=pos*(exit_px/entry_px-1); funding=0.0
        if funding_col in d.columns:
            f=pd.to_numeric(d[funding_col].iloc[entry_i+1:last_i+1],errors="coerce").fillna(0)
            funding=float((-pos*f).sum())
        net=gross-2*cost+funding
        equity*=max(0.000001,1+net)
        trades.append({"entry_time":d.index[entry_i],"exit_time":d.index[last_i],
            "side":"LONG" if pos==1 else "SHORT","entry":entry_px,"exit":exit_px,
            "gross_return":gross,"funding_return":funding,"net_return":net,
            "bars":bars,"exit_reason":"end_of_data","equity":equity})
    t=pd.DataFrame(trades)
    if t.empty:
        return {"trades":t,"metrics":{"trades":0,"profit_factor":0.0,"win_rate":0.0,
            "net_return":0.0,"max_drawdown":0.0,"avg_trade":0.0}}
    wins=t.loc[t.net_return>0,"net_return"].sum()
    losses=-t.loc[t.net_return<0,"net_return"].sum()
    eq=pd.Series([1.0]+t.equity.tolist())
    dd=(eq/eq.cummax()-1).min()
    metrics={"trades":len(t),"profit_factor":float(wins/losses) if losses>0 else float("inf"),
        "win_rate":float((t.net_return>0).mean()),"net_return":float(t.equity.iloc[-1]-1),
        "max_drawdown":float(dd),"avg_trade":float(t.net_return.mean())}
    return {"trades":t,"metrics":metrics}

def load_csv(path):
    d=pd.read_csv(path)
    time_col=next((c for c in d.columns if c.lower() in ("timestamp","time","datetime","date","open_time")),None)
    if time_col:
        d[time_col]=pd.to_datetime(d[time_col],utc=True,errors="coerce")
        d=d.dropna(subset=[time_col]).set_index(time_col)
    return build_features(d)

def _trade_metrics(trades):
    if trades is None or trades.empty:
        return {"trades":0,"profit_factor":0.0,"win_rate":0.0,"net_return":0.0,"max_drawdown":0.0}
    w=trades.loc[trades.net_return>0,"net_return"].sum()
    l=-trades.loc[trades.net_return<0,"net_return"].sum()
    eq=(1+trades.net_return).cumprod()
    path=pd.concat([pd.Series([1.0]),eq.reset_index(drop=True)],ignore_index=True)
    dd=(path/path.cummax()-1).min()
    return {"trades":len(trades),"profit_factor":float(w/l) if l>0 else float("inf"),
        "win_rate":float((trades.net_return>0).mean()),"net_return":float(eq.iloc[-1]-1),
        "max_drawdown":float(dd)}

def run_universe(csv_path, out_dir="results", fee_bps=5, slippage_bps=2, rr=2):
    from pathlib import Path
    out=Path(out_dir); out.mkdir(parents=True,exist_ok=True)
    d=load_csv(csv_path); rows=[]; yearly_rows=[]; catalog=strategy_catalog()
    for st in catalog:
        available,missing=strategy_availability(d,st)
        if not available:
            rows.append({"id":st.id,"strategy":st.name,"family":st.family,
                "status":"BLOCKED_MISSING_DATA","missing_columns":",".join(missing)})
            continue
        try:
            sig=run_signal(d,st)
            full=backtest(d,sig,fee_bps=fee_bps,slippage_bps=slippage_bps,target_rr=rr)
            trades=full["trades"]
            row={"id":st.id,"strategy":st.name,"family":st.family,"status":"TESTED",**full["metrics"]}
            # Chronological 60/20/20 split; features use only their trailing past.
            n=len(d); cut1=int(n*0.60); cut2=int(n*0.80)
            for label,left,right in [("train",0,cut1),("validation",cut1,cut2),("test",cut2,n)]:
                if right-left<3:
                    metrics=_trade_metrics(pd.DataFrame())
                else:
                    part=backtest(d.iloc[left:right],sig.iloc[left:right],fee_bps=fee_bps,
                        slippage_bps=slippage_bps,target_rr=rr)["trades"]
                    metrics=_trade_metrics(part)
                for key,value in metrics.items(): row[f"{label}_{key}"]=value
            rows.append(row)
            trades.to_csv(out/f"trades_{st.id:02d}.csv",index=False)
            if not trades.empty:
                trades=trades.copy()
                trades["year"]=pd.to_datetime(trades.exit_time,utc=True).dt.year
                for year,group in trades.groupby("year"):
                    yearly_rows.append({"id":st.id,"strategy":st.name,"year":int(year),**_trade_metrics(group)})
        except Exception as exc:
            rows.append({"id":st.id,"strategy":st.name,"family":st.family,"status":"ERROR","error":str(exc)})
    report=pd.DataFrame(rows)
    if "profit_factor" in report:
        report=report.sort_values(["status","profit_factor"],ascending=[True,False],na_position="last")
    report.to_csv(out/"strategy_report.csv",index=False)
    pd.DataFrame(yearly_rows).to_csv(out/"yearly_results.csv",index=False)
    return report

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("csv",help="OHLCV CSV; optional data columns unlock specialized strategies")
    p.add_argument("--out",default="results"); p.add_argument("--fee-bps",type=float,default=5)
    p.add_argument("--slippage-bps",type=float,default=2); p.add_argument("--rr",type=float,default=2)
    a=p.parse_args()
    print(run_universe(a.csv,a.out,a.fee_bps,a.slippage_bps,a.rr).to_string(index=False))
