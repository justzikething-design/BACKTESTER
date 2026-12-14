"""Build synchronized cross-asset panels and backtest each symbol."""
from __future__ import annotations
import argparse
from pathlib import Path
import pandas as pd
from research_engine import run_universe

SYMBOLS=["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT","XRPUSDT","DOGEUSDT","ADAUSDT","LINKUSDT","LTCUSDT","TRXUSDT"]

def _read(path):
    d=pd.read_csv(path)
    t=next((c for c in d.columns if c.lower() in ("timestamp","time","datetime","date","open_time")),None)
    if not t: raise ValueError(f"No timestamp column in {path}")
    d[t]=pd.to_datetime(d[t],utc=True,errors="coerce")
    d=d.dropna(subset=[t]).set_index(t).sort_index()
    d=d[~d.index.duplicated(keep="last")]
    return d

def run_panel(data_dir="data",out_dir="results",interval="1h",start="2020-01",fee_bps=5,slippage_bps=2,rr=2):
    data_dir=Path(data_dir); out=Path(out_dir); out.mkdir(parents=True,exist_ok=True)
    raw={}
    for symbol in SYMBOLS:
        path=data_dir/f"{symbol}_{interval}_{start}_latest.csv"
        if not path.exists():
            print(f"SKIP {symbol}: no local archive file")
            continue
        try:
            raw[symbol]=_read(path)
        except Exception as exc:
            print(f"SKIP {symbol}: {exc}")
    if len(raw)<2: raise RuntimeError("At least two symbols with historical data are required for panel tests")
    close=pd.DataFrame({s:d.close for s,d in raw.items()}).sort_index()
    returns=close.pct_change(fill_method=None)
    reports=[]
    for symbol,d in raw.items():
        others=[s for s in raw if s!=symbol]
        peers=[s for s in others if s!="BTCUSDT"]
        enriched=d.copy()
        enriched["btc_return"]=returns["BTCUSDT"] if "BTCUSDT" in returns and symbol!="BTCUSDT" else float("nan")
        enriched["market_return"]=returns[others].mean(axis=1) if others else float("nan")
        enriched["peer_return"]=returns[peers].mean(axis=1) if peers else enriched["market_return"]
        enriched_path=data_dir/f"{symbol}_{interval}_{start}_panel.csv"
        enriched.to_csv(enriched_path,index_label="timestamp")
        target=out/f"{symbol}_{interval}"
        print(f"BACKTEST {symbol} {interval}: {len(enriched)} synchronized bars")
        report=run_universe(enriched_path,str(target),fee_bps,slippage_bps,rr)
        report.insert(0,"symbol",symbol); report.insert(1,"interval",interval)
        reports.append(report)
    if not reports: raise RuntimeError("No symbol reports were generated")
    combined=pd.concat(reports,ignore_index=True,sort=False)
    combined.to_csv(out/f"panel_{interval}_summary.csv",index=False)
    cols=[c for c in ["symbol","interval","id","strategy","status","profit_factor","test_profit_factor","test_trades"] if c in combined]
    print(combined[cols].to_string(index=False))
    return combined

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",default="data"); p.add_argument("--out",default="results")
    p.add_argument("--interval",default="1h"); p.add_argument("--start",default="2020-01")
    p.add_argument("--fee-bps",type=float,default=5); p.add_argument("--slippage-bps",type=float,default=2)
    p.add_argument("--rr",type=float,default=2)
    a=p.parse_args()
    run_panel(a.data,a.out,a.interval,a.start,a.fee_bps,a.slippage_bps,a.rr)
