import unittest
import numpy as np
import pandas as pd
from research_engine import build_features, strategy_catalog, strategy_availability, run_signal, backtest

class StrategyLabTests(unittest.TestCase):
    def setUp(self):
        n=1400
        idx=pd.date_range("2021-01-01",periods=n,freq="15min",tz="UTC")
        rng=np.random.default_rng(42)
        ret=rng.normal(0.00005,0.003,n)
        close=30000*np.exp(np.cumsum(ret))
        op=np.r_[close[0],close[:-1]]
        spread=np.abs(rng.normal(0.001,0.0004,n))*close
        raw=pd.DataFrame({"open":op,"high":np.maximum(op,close)+spread,
            "low":np.minimum(op,close)-spread,"close":close,
            "volume":rng.lognormal(4,0.5,n)},index=idx)
        self.data=build_features(raw)

    def test_catalog_has_60_unique_ids(self):
        s=strategy_catalog()
        self.assertEqual(len(s),60)
        self.assertEqual(len({x.id for x in s}),60)

    def test_ohlcv_strategies_execute(self):
        for st in strategy_catalog():
            available,_=strategy_availability(self.data,st)
            if available:
                with self.subTest(strategy=st.name):
                    sig=run_signal(self.data,st)
                    self.assertEqual(len(sig),len(self.data))
                    self.assertTrue(set(sig.dropna().unique()).issubset({-1.0,0.0,1.0}))

    def test_backtest_metrics_are_bounded(self):
        st=next(x for x in strategy_catalog() if x.id==22)
        result=backtest(self.data,run_signal(self.data,st))
        self.assertGreaterEqual(result["metrics"]["trades"],0)
        self.assertGreaterEqual(result["metrics"]["max_drawdown"],-1.0)

    def test_missing_derivatives_are_blocked(self):
        st=next(x for x in strategy_catalog() if x.id==11)
        available,missing=strategy_availability(self.data,st)
        self.assertFalse(available)
        self.assertIn("funding_rate",missing)

if __name__=="__main__": unittest.main()
