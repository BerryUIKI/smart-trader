---
title: "Get clients report"
source: "https://www.exness-api.com/reference/partnership/list-report-clients"
retrieved: "2026-12-16"
---

# Get clients report

```
GET /v1/partnership/reports/clients
```

Return client-level partner reporting data, including registration, activity, reward, rebate, KYC, deposit, balance, and contact-sharing attributes. This report does not return a list of the client’s trading accounts; use the Client accounts report for account-level rows.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Rules:

- Use `limit` and `offset` together to paginate the result set.
- Keep the same filter set and ordering while retrieving additional pages.
- When `trade_fn_from` or `trade_fn_to` is used, the report returns only clients with a positive reward.

Rate limits:

- This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.

Consistency and recovery notes:

- This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.

Possible errors:

- `Throttled`
- `ServiceTransportError`
- `Error`
- `AuthenticationFailed`
- `PermissionDenied`
- `ValidationError`

## Request

## Responses

#### 200

Successful response.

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

#### 504

A service required by the Partnership operation could not be reached or timed out.
