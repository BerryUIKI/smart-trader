---
title: "Get Access Point"
source: "https://www.exness-api.com/reference/host-discovery/get-trading-access-point"
retrieved: "2026-12-16"
---

# Get Access Point

```
GET /v1/trading/access-point
```

Returns the Access Point URL of a trading account. Use it for the Trader API requests and
WebSocket connections of this account.

Use the host from the DNS widget

Send this request to the **host shown in the DNS widget** in Key Management,
**not** to the account Access Point.

Requires the **Trading Full Access** or **Trading Read-only** scope. `account_id` must be a
trading account that the API key is allowed to access.

Sign the request as `GET`: include the complete path and query in the signed `path`, exactly as
sent. `EXN-IDEMPOTENCY-KEY` is required and its value must be empty.

The request is rate limited. Resolve the Access Point once and cache it in your application
instead of calling this operation before every request.

Errors use the codes from [Trading Error Codes](https://www.exness-api.com/trading/guides/troubleshooting#trading-error-codes).

## Request

## Responses

#### 200

The Access Point is resolved.

#### 400

Bad Request.

`REQUEST_INVALID_PARAMETERS` is returned when a signing header is missing, the signed data
does not match the request, or `account_id` is missing, repeated or malformed.

#### 401

Authentication failed.

Possible errors include:

- `AUTH_INVALID_API_KEY`: the API key does not exist, is revoked or expired, the account is
  not available to the API key, the request comes from an IP address that the API key does not
  allow, or the request has no authentication headers
- `AUTH_INVALID_SIGNATURE`: the signature is invalid, the timestamp is outside the allowed
  window, or the signed path differs from the transmitted path

#### 403

The API key is not allowed to perform this operation.

#### 429

Endpoint rate limit exceeded.

#### 500

Internal Server Error.

The `description` ends with the hint to retry later or contact Support.

#### 503

Service temporarily unavailable.

This error can be returned before the API key is checked.
