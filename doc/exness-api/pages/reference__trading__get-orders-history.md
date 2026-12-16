---
title: "Get orders history"
source: "https://www.exness-api.com/reference/trading/get-orders-history"
retrieved: "2026-12-16"
---

# Get orders history

```
GET /v1/history/accounts/:account_id/orders
```

Returns historical closed orders within the configured history age and range limits.

Orders:

- available order states: filled, cancelled, rejected
- open, placed, or pending orders are not returned by this method and should be retrieved through the trading state snapshot
- positions of filled orders are not returned by this method and can be calculated based on deals with type = 'open', 'close'

Query rules:

- `from` is required when `cursor` is not provided
- `from` must be earlier than the current server time
- the requested history window must be within the configured history age
- the requested range length must not exceed the configured history range
- retrieve the current values from `GET /v1/configuration/accounts/{account_id}/limits`
- use either:
  - 'from' + optional 'to'
  - or 'cursor'
  - 'to' must be later than 'from'
  - 'cursor' cannot be combined with filters other than `limit`
  - `limit` must be between 1 and 200
  - returned orders are sorted in ascending order by `event_time`, from older to newer

Filtering:

- by order state: filled, cancelled, rejected
- by instrument

Response composition:

- each item contains exactly one historical order
- orders are returned only if their own `event_time` is within the requested range
- related objects outside the requested range are not expanded into the response

Runtime restrictions:

- unavailable if trade_mode is trading_disabled

## Request

## Responses

#### 200

Orders history returned successfully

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
