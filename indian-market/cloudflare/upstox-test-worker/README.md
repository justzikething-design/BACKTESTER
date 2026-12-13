# Upstox + Cloudflare compatibility test

This is a read-only first connectivity test. It calls only Upstox Market Quote V3 (LTP). It does not place orders.

## Deploy using the Cloudflare dashboard

1. Open Workers & Pages in Cloudflare.
2. Create a Worker named `indian-market-upstox-test`.
3. Deploy the code from `src/index.ts` (or connect this repository and set the root directory to this folder).
4. In Worker Settings → Variables and Secrets, add a secret named `UPSTOX_ACCESS_TOKEN`.
5. Paste your current Upstox access token directly into the Cloudflare secret field. Never put it in GitHub or ChatGPT.
6. Deploy/redeploy after adding the secret.

## Test

- Open `https://<your-worker>.workers.dev/health` — confirms the Worker is running and whether the secret is configured.
- Open `https://<your-worker>.workers.dev/test/upstox` — tests the default documented NSE instrument key.
- Optionally test another instrument with URL-encoded key, e.g. `?instrument_key=NSE_EQ%7CINE848E01016`.

A successful result must show `status: success`, HTTP 200 and an Upstox data object. A failure response reports the HTTP status and diagnostic but never returns the token.

## What this proves / does not prove

A successful LTP request proves outbound HTTPS from Cloudflare Workers to Upstox and validates that the supplied token can access this read-only market-data endpoint. It does not yet prove historical candles, 500-instrument mapping, WebSocket streaming, Protobuf decoding, or one-minute end-to-end completion. Those are separate tests.

## Security

- Never commit an Upstox token.
- Never share screenshots containing the token.
- Share only the Worker URL and sanitized JSON result.
- Delete or rotate the token if it is ever exposed.
