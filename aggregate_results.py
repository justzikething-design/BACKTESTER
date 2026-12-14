"""Aggregate per-symbol/timeframe backtest artifacts into public leaderboards."""
from __future__ import annotations
import argparse
from pathlib import Path
import pandas as pd

def aggregate(root):
    root=Path(root)
    frames=[]
    for path in root.rglob("strategy_report.csv"):
        try:
            df=pd.read_csv(path)
            if df.empty: continue
            df["dataset"]=path.parent.name
            frames.append(df)
        except Exception as exc:
            print(f"Skipping {path}: {exc}")
    if not frames:
        return pd.DataFrame(),pd.DataFrame()
    all_rows=pd.concat(frames,ignore_index=True,sort=False)
    if "status" in all_rows:
        tested=all_rows[all_rows.status=="TESTED"].copy()
    else:
        tested=pd.DataFrame()
    if not tested.empty:
        tested["test_pf"]=pd.to_numeric(tested.get("test_profit_factor"),errors="coerce")
        tested["test_trades"]=pd.to_numeric(tested.get("test_trades"),errors="coerce").fillna(0)
        tested["sample_gate"]=tested["test_trades"]>=300
        tested=tested.sort_values(["sample_gate","test_pf","test_trades"],ascending=[False,False,False])
    coverage=(all_rows.groupby(["id","strategy","family","status"],dropna=False)
        .size().rename("dataset_count").reset_index())
    return tested,coverage

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",nargs="?",default="results")
    p.add_argument("--out",default="results/combined_leaderboard.csv")
    a=p.parse_args()
    leaderboard,coverage=aggregate(a.root)
    out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True)
    leaderboard.to_csv(out,index=False)
    coverage.to_csv(out.parent/"strategy_coverage.csv",index=False)
    print(f"Datasets: {leaderboard.dataset.nunique() if not leaderboard.empty else 0}")
    print(f"Tested rows: {len(leaderboard)}")
    print(f"Saved {out} and {out.parent/'strategy_coverage.csv'}")
