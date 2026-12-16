---
title: "Close position"
source: "https://www.exness-api.com/reference/trading/close-position"
retrieved: "2026-12-16"
---

# Close position

```
DELETE /v1/trading/accounts/:account_id/positions/:position_id
```

Closes the selected open position.

Runtime restrictions:

- unavailable if trade_mode is trading_disabled

The method supports both:

- full close
- partial close

Rules:

- if volume is omitted, the whole remaining position volume is closed
- if volume is provided, partial close is performed
- volume must be greater than 0, except close-by requests where `volume=0` is accepted
  and treated the same as an omitted volume
- volume must not exceed current open position volume

The method returns ACK response.
Final transaction result is delivered through Server Events.

Supported filters:

- volume: for partial close
- price
- deviation: optional maximum allowed price deviation for position close execution, expressed in points
- close_by_position_id

Consistency and recovery notes:

- Closed positions and final-state orders are retained for 1 month (subject to clarification).
- If `operation_id` is not received in the REST ACK response, or is not received in Server events subscription, or an unknown `operation_id` is received, the client should restart Server events subscription and reconcile state using snapshots of currently open positions and pending orders.

## Request

## Responses

#### 202

ACK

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
