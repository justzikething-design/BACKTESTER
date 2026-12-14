# Binance Futures Strategy Research Lab

Public research code for 60 unconventional Binance USDⓈ-M perpetual-futures strategy candidates.

## Status
This is an initial research framework, **not 60 validated profitable engines**. Strategies with unavailable derivatives/order-book/options/cross-asset inputs are explicitly blocked. No synthetic values are substituted. Some model-labelled candidates are transparent rule-based proxies, not trained HMM/RL/Hawkes models; see strategy descriptions in `research_engine.py`.

## Included
- 60 individually named strategy candidates across liquidity, derivatives, cross-asset, volatility, structure, quant, machine-learning proxies, carry and options.
- OHLCV feature engineering.
- Data-availability checks.
- Next-bar-open entry simulation.
- ATR stop and RR target.
- Fee, slippage and available funding adjustment.
- Per-strategy trade logs and summary report.

## Quick start
```bash
python -m pip install -r requirements.txt
python research_engine.py data/BTCUSDT_15m.csv --out results --fee-bps 5 --slippage-bps 2 --rr 2
```

CSV must contain timestamp (or time/datetime/date/open_time), open, high, low, close, volume. Optional columns can unlock specialized strategies:
`funding_rate, open_interest, top_long_short_ratio, global_long_short_ratio, taker_buy_base, taker_sell_base, cvd, long_liquidations, short_liquidations, bid_depth, ask_depth, book_imbalance, spot_close, perp_mark, implied_volatility, put_call_skew, gamma_exposure, btc_return, market_return, peer_return`.

## Critical research caveats
1. Use timestamp-aligned Binance data; do not mix candle intervals or look ahead.
2. The baseline simulator is deliberately simple. Funding is approximated per bar if a funding column is present; replace with actual funding event timestamps for final tests.
3. Stops/targets are evaluated from subsequent OHLC bars. If both are touched in one bar, stop is conservatively assumed first.
4. It is unlevered and does not simulate liquidation, margin tiers, portfolio concurrency, market impact or maker/taker routing.
5. Cross-sectional, order-book and options candidates need dedicated synchronized data adapters before their results are meaningful.
6. No strategy should be deployed live from these preliminary results. Require walk-forward and untouched out-of-sample validation.

## Research gates
- Report trade count, PF, win rate, net return and max drawdown.
- Require a meaningful trade sample (target >=300 where feasible).
- Validate across BTC, ETH and liquid altcoins, multiple timeframes and market regimes.
- Include realistic fee tiers, spread, slippage, funding and portfolio-level exposure.
- Preserve original parameters and label every optimized variant separately.


## Expanded backtest protocol
The public multi-coin workflow runs BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, ADAUSDT, LINKUSDT, LTCUSDT and TRXUSDT on 15m, 1h and 4h data from January 2020 through the latest completed monthly archive. It downloads Binance USD-M monthly funding archives when available. Funding signals are forward-filled for signal features; funding cash flows are applied only on settlement-event rows.

Reports include full-period, chronological 60/20/20 train/validation/test metrics and year-by-year results. See `docs/BACKTEST_PROTOCOL.md`. Order-book, liquidation and options strategies remain blocked until true historical event datasets are supplied.

## Synchronized multi-asset backtests
Run `python run_panel.py --data data --out results --interval 1h --start 2020-01` after downloading the 10-symbol panel. The public GitHub Actions workflow performs this for 5m, 15m, 1h and 4h. The 5m sample starts in 2022 to keep the run within practical CI limits; the other intervals start in 2020. Panel features include BTC return, equal-weighted market return excluding the target, and peer basket return. Cross-exchange strategy #26 is correctly blocked until a second venue's synchronized historical prices are supplied.

The simulator now suppresses same-direction re-entry after a stop/target/time exit until the signal resets or reverses. Funding settlements are aligned to the first candle opening at or after the funding timestamp and charged as event cash flows, while the latest known funding rate is forward-filled only for signal features.

The multi-coin workflow uploads per-symbol reports, trade logs, yearly metrics, and a combined test-period leaderboard. These are research results, not live-trading instructions.