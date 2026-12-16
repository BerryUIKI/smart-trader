---
title: "Get EXD partner wallet balance"
source: "https://www.exness-api.com/reference/partnership/get-exd-partner-wallet-balance"
retrieved: "2026-12-16"
---

# Get EXD partner wallet balance

```
GET /v1/partnership/exd/partner-wallet
```

Return the current balance, incoming EXD total, and EXD transfer availability for the partner associated with your API key.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Business rules:

- Send the signed GET request without query parameters or a request body.
- Check `service_enabled` to see whether EXD transfers are enabled for your partner account.
- If EXD transfers are disabled, the API returns HTTP 200 with `service_enabled: false` and both balances are `"0.00"`.
- Both balances are decimal strings. Parse them as decimals and allow a variable number of decimal places.
- A positive current balance does not guarantee a transfer will succeed. Transfers also check client eligibility and funds needed for unfinished transfers.

Rate limits:

- This operation counts toward the shared [Partnership API rate limit](https://www.exness-api.com/partnership/guides/api-configuration-and-limits).

Consistency and recovery notes:

- For temporary errors, retry with backoff and fresh authentication headers. Honor `Retry-After` when returned. For authentication or access errors, correct the cause before retrying.

## Responses

#### 200

EXD partner wallet balance and transfer availability.

#### 400

Bad request or validation error. The response uses either the numeric request-processing error response or the Partnership string-code error response.

#### 401

Authentication failed. Authentication processing errors use numeric codes; a Partnership operation authentication error uses a string code.

#### 403

Operation is not permitted for the authenticated API key, partner, or operation scope.

#### 429

Rate limit exceeded.

**Response Headers**

**Retry-After**

Seconds to wait before retrying when the API provides a throttle wait time.

#### 500

The API or a service required by the operation could not complete the request.

#### 502

The API could not complete the request to the Partnership service.

#### 503

A required service is temporarily unavailable or the request deadline was exceeded.
