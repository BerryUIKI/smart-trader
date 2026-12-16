---
title: "Get instrument condition"
source: "https://www.exness-api.com/reference/trading/get-instrument-condition"
retrieved: "2026-12-16"
---

# Get instrument condition

```
GET /v1/configuration/accounts/:account_id/instruments/:instrument/conditions
```

Returns trading conditions, trading sessions and commission settings
for one selected instrument.

This response is the source of per-instrument trading validation inputs used by mutating trading methods:

- `volume_min`, `volume_max`, `volume_step` for volume validation
- `point_digits` for price precision and implied price step `10^-point_digits`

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
