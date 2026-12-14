# Backtest protocol

## Initial public run
The GitHub Actions matrix tests 10 Binance USD-M perpetual symbols across 15m, 1h and 4h candles from January 2020 through the latest available monthly archive. Each job tests every candidate whose required input columns exist in that dataset.

Symbols: BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, ADAUSDT, LINKUSDT, LTCUSDT, TRXUSDT.

Baseline assumptions: 5 bps fee per side and 2 bps slippage per side; ATR stop 2x; target 2R; one position at a time; next-bar-open entries; OHLC stop/target collision resolved conservatively by stop-first. Funding is not present in the OHLCV-only run, so funding-dependent strategies remain blocked.

## Interpretation
A strategy report row with status TESTED means the available data was sufficient to run the current implementation, not that the strategy is profitable or validated. BLOCKED_MISSING_DATA means the required input is absent. ERROR requires investigation. No performance claim should be made without reviewing trade count, PF, drawdown, net returns, year-by-year stability and out-of-sample performance.

## Follow-on work
Add historical funding and futures metrics feeds, order-book/trade-level feeds and options data as separate datasets. Build event-time-aware funding accounting, synchronized cross-asset panel backtests, walk-forward splits and portfolio-level concurrency before strategy selection.


## Cross-asset panel
The panel runner aligns each symbol by UTC candle timestamp, creates BTC return, equal-weighted market return excluding the target symbol, and peer-basket return excluding the target and BTC. Strategy #26 (cross-exchange dislocation) remains blocked until a synchronized second-exchange feed is added. Missing symbol history is skipped and logged rather than filled with synthetic candles.
