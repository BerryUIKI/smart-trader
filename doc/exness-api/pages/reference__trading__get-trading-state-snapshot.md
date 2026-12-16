---
title: "Get snapshot"
source: "https://www.exness-api.com/reference/trading/get-trading-state-snapshot"
retrieved: "2026-12-16"
---

# Get snapshot

```
GET /v1/trading/accounts/:account_id/snapshot
```

Returns the current trading state snapshot for the selected account.

The payload matches the `trading_state_snapshot` event delivered through
the trading events stream.

The snapshot contains current open orders, open positions, and account_state.

Runtime restrictions:

- unavailable if trade_mode is trading_disabled

## Request

## Responses

#### 200

Trading state snapshot.

#### 400

Bad Request.

Possible public error codes include:

- `REQUEST_INVALID`
- `REQUEST_INVALID_PARAMETERS`
- `REQUEST_INVALID_PRICE`
- `REQUEST_INVALID_TIMEFRAME`
- `REQUEST_INVALID_TIME_RANGE`
- `REQUEST_INVALID_COUNT`
- `REQUEST_INVALID_LIMIT`
- `REQUEST_INVALID_CURSOR`
- `REQUEST_INVALID_PRICE_TYPE`
- `REQUEST_INVALID_FILTER_COMBINATION`
- `REQUEST_UNSUPPORTED_MEDIA_TYPE`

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
