---
title: "Modify active order"
source: "https://www.exness-api.com/reference/trading/modify-order"
retrieved: "2026-12-16"
---

# Modify active order

```
PATCH /v1/trading/accounts/:account_id/orders/:order_id
```

Modifies active pending or SLTP order parameters.

Runtime restrictions:

- unavailable if trade_mode is trading_disabled
- unavailable if account_status is close_only

Supported changes:

- price
- stop_loss_price
- take_profit_price

For `stop_loss_price` and `take_profit_price`:

- omitted field is not changed
- string value sets a new SL/TP price
- `null` removes the corresponding SL/TP value

The method returns ACK response.
Final transaction result is delivered through Server Events.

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
