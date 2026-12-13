# Indian Market Technical Ratings & Intelligence

Status: Phase 0 — integration and feasibility validation  
Scope: NSE + BSE equities, Nifty 500 universe, all supported timeframes  
Market-data provider: Upstox  
Infrastructure target: Cloudflare Free + GitHub; no Supabase/Vercel  
Trading: read-only analytics; no order placement

## Non-negotiable acceptance gates

1. Authenticate to Upstox using a secret stored only in Cloudflare Worker secrets.
2. Resolve and validate the Nifty 500 instrument universe, including NSE/BSE identifiers and ISIN mapping.
3. Fetch historical candles for a small test basket before scaling to 500 instruments.
4. Verify Upstox live Market Data Feed V3 compatibility, including authorization, WebSocket handshake, Protobuf decoding, subscription, heartbeat, reconnect and token expiry behavior.
5. Verify one-minute scheduling and actual end-to-end completion time on Cloudflare Free.
6. Measure Worker CPU, D1/R2 usage, queue backlog, API latency, candle freshness and missing data.
7. Do not claim live or one-minute readiness until the above tests pass under market-session conditions.

## Architecture

- Cloudflare Workers: HTTP API, scheduled tasks and bounded calculation jobs.
- Cloudflare D1: instrument metadata, latest ratings, run status, signal records and compact aggregates.
- Cloudflare R2: optional compressed historical candle archives and test artifacts.
- Cloudflare Queues: bounded, retryable per-instrument/per-timeframe calculation jobs where available within free quotas.
- Durable Objects: only if required after proving the live connection design and free-tier limits.
- GitHub Actions: CI, deterministic indicator tests, offline historical backtests and release checks.
- Upstox: historical candles, quotes and live market feed.

## Important runtime constraint

Cloudflare Workers Free currently documents 100,000 requests/day and 10 ms CPU per invocation. This is a strict constraint for CPU-heavy indicator calculations. The first benchmark must determine whether calculations can be split into small jobs within free limits. Do not assume 500 stocks × all timeframes can be processed in one invocation.

A Cron Trigger can schedule work, but a one-minute schedule does not by itself prove that every batch completes within one minute. Record scheduled_at, started_at, completed_at, data_as_of and lag_seconds for every run.

## Upstox integration test sequence

- T0: validate token against a read-only profile/authorized endpoint without logging the token.
- T1: fetch instrument master and identify Nifty 500 securities.
- T2: fetch historical candles for a small basket (e.g. 5 liquid NSE equities) at 1m, 5m, 15m, 1h and 1D.
- T3: request bulk quotes for 5, then 50, then up to 500 instruments; measure response time and missing keys.
- T4: establish Market Data Feed V3 WebSocket, decode Protobuf payloads, subscribe to a small basket, validate ticks and heartbeat.
- T5: test reconnect and token-expiry handling.
- T6: benchmark calculation workload and storage writes on Cloudflare Free.
- T7: only after T0–T6 pass, expand to the full Nifty 500 universe.

## Analytical implementation order

1. TradingView-compatible indicator formulas and deterministic unit tests.
2. Moving-average ratings (15) and oscillator ratings (11).
3. Overall rating aggregation and documented thresholds.
4. Pivot calculations.
5. Multi-timeframe rating matrix.
6. Advanced intelligence modules, kept separate from replica ratings.
7. Historical signal outcomes, out-of-sample validation and probability calibration.

## Security

- Never commit Upstox access tokens, Cloudflare API tokens, account IDs paired with secrets, Telegram tokens or private credentials.
- Store runtime credentials as Cloudflare Worker secrets.
- Use least-privilege Cloudflare API tokens.
- Redact Authorization headers and token values from logs.
- This project is read-only and must not place orders.

## Current state

Documentation and test plan only. No authenticated Upstox call or deployed Cloudflare test has been run yet. A real compatibility result requires the user's Upstox token to be entered directly into Cloudflare secrets and a deployed test Worker.

## First user setup tasks

1. Confirm access to the Cloudflare account and Workers & Pages.
2. Create a Cloudflare API token scoped to Workers, D1 and R2 only when needed; do not paste it into chat.
3. Create a test Worker named `indian-market-api-test`.
4. Add `UPSTOX_ACCESS_TOKEN` as a Worker secret in the Cloudflare dashboard.
5. Share the deployed test Worker URL and non-secret execution logs. Never share the token.
