"""Download public Binance USD-M monthly klines and funding history."""
from __future__ import annotations
import argparse, io, zipfile
from pathlib import Path
import requests
import pandas as pd

ROOT="https://data.binance.vision/data/futures/um/monthly"
KLINE_COLS=["open_time","open","high","low","close","volume","close_time","quote_volume","trade_count","taker_buy_base","taker_buy_quote","ignore"]
FUNDING_COLS=["calc_time","funding_interval_hours","last_funding_rate"]

def _get_csv(url, header=None):
    response=requests.get(url,timeout=60)
    if response.status_code==404: return None
    response.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        name=next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        return pd.read_csv(archive.open(name),header=header)

def _timestamp(values):
    x=pd.to_numeric(values,errors="coerce")
    med=x.dropna().median()
    unit="us" if med>1e14 else "ms"
    return pd.to_datetime(x,unit=unit,utc=True,errors="coerce")

def download(symbol="BTCUSDT", interval="15m", start="2020-01", end=None, out="data", with_funding=True):
    start_p=pd.Period(start,freq="M")
    end_p=pd.Period(end,freq="M") if end else pd.Period(pd.Timestamp.utcnow(),freq="M")-1
    if end_p<start_p: raise ValueError("end must not precede start")
    frames=[]; funding_frames=[]; missing=[]
    for period in pd.period_range(start_p,end_p,freq="M"):
        ym=str(period)
        url=f"{ROOT}/klines/{symbol}/{interval}/{symbol}-{interval}-{ym}.zip"
        frame=_get_csv(url,header=None)
        if frame is None:
            missing.append(ym); continue
        if str(frame.iloc[0,0]).strip().lower() in ("open_time","open time","timestamp"):
            frame=frame.iloc[1:].reset_index(drop=True)
        if frame.shape[1]>=12:
            frame=frame.iloc[:,:12]; frame.columns=KLINE_COLS
        elif frame.shape[1]>=6:
            frame=frame.iloc[:,:6]; frame.columns=KLINE_COLS[:6]
        else:
            raise ValueError(f"Unexpected kline archive shape for {ym}: {frame.shape}")
        frames.append(frame)
        print(f"Downloaded klines {symbol} {interval} {ym}: {len(frame)} rows")
        if with_funding:
            furl=f"{ROOT}/fundingRate/{symbol}/{symbol}-fundingRate-{ym}.zip"
            ff=_get_csv(furl,header=0)
            if ff is not None and len(ff):
                ff.columns=[str(x).strip().lower() for x in ff.columns]
                time_col=next((x for x in ff.columns if "time" in x),ff.columns[0])
                rate_col=next((x for x in ff.columns if "funding_rate" in x),ff.columns[-1])
                ff["event_time"]=_timestamp(ff[time_col])
                ff["funding_rate"]=pd.to_numeric(ff[rate_col],errors="coerce")
                funding_frames.append(ff[["event_time","funding_rate"]].dropna())
                print(f"Downloaded funding {symbol} {ym}: {len(ff)} events")
    if not frames: raise RuntimeError("No monthly kline archives downloaded; check symbol, interval and date range")
    d=pd.concat(frames,ignore_index=True)
    d["timestamp"]=_timestamp(d.open_time)
    for col in ["open","high","low","close","volume","taker_buy_base","trade_count"]:
        if col in d: d[col]=pd.to_numeric(d[col],errors="coerce")
    d=d.dropna(subset=["timestamp","open","high","low","close","volume"])
    d=d.drop_duplicates("timestamp").sort_values("timestamp").reset_index(drop=True)
    if "taker_buy_base" in d:
        d["taker_sell_base"]=(d["volume"]-d["taker_buy_base"]).clip(lower=0)
    if with_funding and funding_frames:
        funding=pd.concat(funding_frames,ignore_index=True).dropna().drop_duplicates("event_time").sort_values("event_time")
        d["funding_payment_rate"]=float("nan")
        # Assign each settlement to the first candle opening at or after its timestamp.
        candle_times=d["timestamp"].astype("int64").to_numpy()
        event_times=funding["event_time"].astype("int64").to_numpy()
        indices=pd.Series(candle_times).searchsorted(event_times,side="left")
        valid=(indices>=0)&(indices<len(d))
        for idx,rate in zip(indices[valid],funding.loc[valid,"funding_rate"]):
            d.loc[int(idx),"funding_payment_rate"]=float(rate)
    if "funding_payment_rate" in d:
        d["funding_rate"]=d["funding_payment_rate"].ffill()
    Path(out).mkdir(parents=True,exist_ok=True)
    end_label=str(end_p) if end else "latest"
    path=Path(out)/f"{symbol}_{interval}_{start}_{end_label}.csv"
    keep=["timestamp","open","high","low","close","volume"]
    keep += [c for c in ["trade_count","taker_buy_base","taker_sell_base","funding_rate","funding_payment_rate"] if c in d.columns]
    d[keep].to_csv(path,index=False)
    print(f"Saved {len(d)} bars to {path}")
    if missing: print("Missing kline months:",", ".join(missing))
    if with_funding and not funding_frames: print("WARNING: no funding archive files were found; funding strategies cannot be tested.")
    return path

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--symbol",default="BTCUSDT")
    parser.add_argument("--interval",default="15m",choices=["1m","3m","5m","15m","30m","1h","2h","4h","6h","8h","12h","1d"])
    parser.add_argument("--start",default="2020-01")
    parser.add_argument("--end",default=None)
    parser.add_argument("--out",default="data")
    parser.add_argument("--no-funding",action="store_true")
    args=parser.parse_args()
    download(args.symbol,args.interval,args.start,args.end,args.out,not args.no_funding)
