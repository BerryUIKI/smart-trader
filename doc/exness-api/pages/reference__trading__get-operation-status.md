---
title: "Get operation status"
source: "https://www.exness-api.com/reference/trading/get-operation-status"
retrieved: "2026-12-16"
---

# Get operation status

```
GET /v1/trading/accounts/:account_id/operations/:operation_id
```

Returns the current status of an asynchronous trading operation.

Use this endpoint to poll for the result of a trading operation when the
corresponding `transaction_event` is not received through the Trading events
subscription within an expected time window.

Rules:

- the operation must belong to the specified account
- pending operations may transition to a terminal state at any time
- operations are retained for 24 hours

Operation status values:

- `pending`: the operation has been accepted and is being processed
- `confirmed`: the operation completed successfully; state changes are reflected in the account
- `rejected`: the operation was rejected by trading rules or risk checks
- `failed`: the operation could not be processed due to an internal error

## Request

## Responses

#### 200

Operation status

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

Operation or account not found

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
