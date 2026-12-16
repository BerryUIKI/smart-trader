---
title: "Get available instrument list"
source: "https://www.exness-api.com/reference/trading/get-available-instrument-list"
retrieved: "2026-12-16"
---

# Get available instrument list

```
GET /v1/configuration/accounts/:account_id/instruments
```

Returns only names of instruments available for the selected account.
By default, the list includes configured instruments whose trading is disabled,
including instruments restricted by Exness API policy.

Indices are available for market data and trading through the Public Trading API,
subject to instrument and account trading conditions and market sessions.
The Stocks category remains restricted for market data and trading operations.
These category restrictions do not hide existing orders, positions, or trading
history, or prevent their transaction-event updates.

Set `tradable_only=true` to return only unrestricted instruments enabled by
the instrument and account trading conditions. Close-only instruments are included.
This filter does not evaluate trading sessions: an included instrument can still
report `trade_mode: trading_disabled` from the conditions endpoint during market closures.

## Request

## Responses

#### 200

OK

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
