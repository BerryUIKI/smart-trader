---
title: "Get client transactions"
source: "https://www.exness-api.com/reference/partnership/list-order-reports"
retrieved: "2026-12-16"
---

# Get client transactions

```
GET /v1/partnership/reports/orders
```

Return closed client-order rows used in partner reward reporting for the requested reward-date range. The `order_id` filter accepts only the numeric order number, while each response row returns `order_id` as `<server_code>:<order_number>`; extract the part after `:` before filtering by a returned value.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Rules:

- Use `limit` and `offset` together to paginate the result set.
- Keep the same filter set and ordering while retrieving additional pages.
- `date_to` must be no more than 32 days after `date_from`.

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
