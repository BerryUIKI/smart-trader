---
title: "Ticks subscription"
source: "https://www.exness-api.com/reference/trading/get-ws-ticks"
retrieved: "2026-12-16"
---

# Ticks subscription

```
POST /v1/server-events/accounts/:account_id/ws/ticks
```

This OpenAPI operation models the WebSocket subscription command message.
Clients SHOULD include `User-Agent` in the HTTP `GET` handshake to identify their application or integration.

For API-key authentication, send all six signing headers. The signed `path` in `EXN-DATA` must
match the exact request path `/v1/server-events/accounts/{account_id}/ws/ticks`, including any query string.

Use this stream for live ticks and optional replay of the latest available tick.
Do not subscribe to `transactions`, `account_state`, `instruments`, or `hmr` through this stream.

Ticks subscription provides realtime Bid/Ask prices for subscribed instruments.

In order to ensure system stability and performance, tick updates may be throttled. The delivery frequency may be reduced up to one update per 500ms.

Set `subscribe.send-last-ticks-on-subscribe` to `true` to request the latest available tick
for each newly subscribed instrument. The option defaults to `false`. Cache misses are resolved
in the background. Initial quotes follow the account's tick delivery policy. In a coalescing
window, live ticks take precedence. During a quiet window, only the requesting connection
receives the fallback. AP skips the fallback if an equally recent or newer tick has already
been queued for the subscription.

Runtime restrictions:

- unavailable if trade_mode is trading_disabled

## Request

## Responses

#### 200

OK

#### 400

Bad Request

Possible reasons:

- bad request
- trading disabled

#### 401

Authentication failed.

Possible public error codes include:

- `AUTH_INVALID_API_KEY`
- `AUTH_INVALID_SIGNATURE`

#### 403

Operation is not permitted for the authenticated API key, account, source IP,
or operation scope.

Possible public error codes include:

- `AUTH_PERMISSION_DENIED`
- `ACCOUNT_DISABLED`
- `ACCOUNT_CLOSE_ONLY`

#### 404

Account not found

#### 429

Public API endpoint quota exceeded.

`REQUEST_RATE_LIMIT` is non-retryable automatically. Clients should use
`GET /v1/configuration/accounts/{account_id}/limits` and local request accounting
to calculate remaining quota before sending more requests.

#### 500

Internal Server Error

The server encountered an unexpected condition that prevented it from fulfilling the request.

#### 503

Service temporarily unavailable.

Possible public error codes include:

- `SYSTEM_TEMPORARY_UNAVAILABLE`
- `MARKET_NO_QUOTES`
