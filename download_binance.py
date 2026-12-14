"""Download public Binance USD-M monthly kline archives (no API key)."""
from __future__ import annotations
import argparse, io, zipfile
from pathlib import Path
import requests
import pandas as pd

BASE="https://data.binance.vision/data/futures/um/monthly/klines"
COLS=["open_time","open","high","low","close","volume","close_time","quote_volume","trade_count","taker_buy_base","taker_buy_quote","ignore"]

def download(symbol="BTCUSDT", interval="15m", start="2020-01", end=None, out="data"):
    start_p=pd.Period(start,freq="M")
    end_p=pd.Period(end,freq="M") if end else pd.Period(pd.Timestamp.utcnow(),freq="M")
    if end_p<start_p: raise ValueError("end must not precede start")
    frames=[]; missing=[]
    for p in pd.period_range(start_p,end_p,freq="M"):
        ym=str(p)
        url=f"{BASE}/{symbol}/{interval}/{symbol}-{interval}-{ym}.zip"
        r=requests.get(url,timeout=45)
        if r.status_code==404:
            missing.append(ym); continue
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            csv_name=next(n for n in z.namelist() if n.endswith(".csv"))
            f=pd.read_csv(z.open(csv_name),header=None)
        if f.shape[1]>=12:
            f=f.iloc[:,:12]; f.columns=COLS
        elif f.shape[1]>=6:
            f=f.iloc[:,:6]; f.columns=COLS[:6]
        else: raise ValueError(f"Unexpected kline archive shape for {ym}: {f.shape}")
        frames.append(f)
        print(f"Downloaded {symbol} {interval} {ym}: {len(f)} bars")
    if not frames: raise RuntimeError("No monthly archives downloaded; check symbol, interval and date range")
    d=pd.concat(frames,ignore_index=True)
    raw_ts=pd.to_numeric(d.open_time,errors="coerce")
    unit="us" if raw_ts.dropna().median()>1e14 else "ms"
    d["timestamp"]=pd.to_datetime(raw_ts,unit=unit,utc=True)
    for c in ["open","high","low","close","volume"]:
        d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["timestamp","open","high","low","close","volume"])
    d=d.drop_duplicates("timestamp").sort_values("timestamp")
    Path(out).mkdir(parents=True,exist_ok=True)
    path=Path(out)/f"{symbol}_{interval}_{start}_{end or 'latest'}.csv"
    d[["timestamp","open","high","low","close","volume"]].to_csv(path,index=False)
    print(f"Saved {len(d)} bars to {path}")
    if missing: print("Missing monthly archives:",", ".join(missing))
    return path

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--symbol",default="BTCUSDT")
    p.add_argument("--interval",default="15m",choices=["1m","3m","5m","15m","30m","1h","2h","4h","6h","8h","12h","1d"])
    p.add_argument("--start",default="2020-01")
    p.add_argument("--end",default=None)
    p.add_argument("--out",default="data")
    a=p.parse_args()
    download(a.symbol,a.interval,a.start,a.end,a.out)
