export interface Env {
  UPSTOX_ACCESS_TOKEN: string;
}

const DEFAULT_INSTRUMENT = "NSE_EQ|INE848E01016";

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname === "/") {
      return json({
        service: "indian-market-upstox-compatibility-test",
        status: "ready",
        routes: ["/health", "/test/upstox"],
        note: "Read-only test. No order endpoints are called.",
      });
    }

    if (url.pathname === "/health") {
      return json({
        status: "ok",
        worker: "running",
        tokenConfigured: Boolean(env.UPSTOX_ACCESS_TOKEN),
      });
    }

    if (url.pathname !== "/test/upstox") {
      return json({ error: "not_found" }, 404);
    }

    if (!env.UPSTOX_ACCESS_TOKEN) {
      return json({
        status: "not_configured",
        error: "Set UPSTOX_ACCESS_TOKEN as a Worker secret.",
      }, 503);
    }

    const instrumentKey = url.searchParams.get("instrument_key") || DEFAULT_INSTRUMENT;
    if (!/^(NSE_EQ|BSE_EQ)\|[A-Z0-9]+$/.test(instrumentKey)) {
      return json({
        error: "invalid_instrument_key",
        expected: "NSE_EQ|ISIN or BSE_EQ|ISIN",
      }, 400);
    }

    const started = Date.now();
    const endpoint = new URL("https://api.upstox.com/v3/market-quote/ltp");
    endpoint.searchParams.set("instrument_key", instrumentKey);

    try {
      const response = await fetch(endpoint.toString(), {
        method: "GET",
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${env.UPSTOX_ACCESS_TOKEN}`,
        },
      });

      const elapsedMs = Date.now() - started;
      const body = await response.json().catch(() => null);

      // Never return request headers, access tokens, or raw authentication material.
      if (!response.ok) {
        return json({
          status: "upstox_error",
          httpStatus: response.status,
          elapsedMs,
          instrumentKey,
          response: body,
          diagnostic: response.status === 401
            ? "Token rejected or expired."
            : response.status === 403
              ? "Token lacks permission or API access is restricted."
              : response.status === 429
                ? "Rate limit reached; retry after the relevant window."
                : "See Upstox response and request details.",
        }, 502);
      }

      return json({
        status: "success",
        provider: "Upstox Market Quote V3",
        httpStatus: response.status,
        elapsedMs,
        instrumentKey,
        receivedAt: new Date().toISOString(),
        data: body,
      });
    } catch (error) {
      return json({
        status: "network_error",
        elapsedMs: Date.now() - started,
        message: error instanceof Error ? error.message : "Unknown fetch error",
      }, 502);
    }
  },
};
