---
title: "Get progress reward calculation details"
source: "https://www.exness-api.com/reference/partnership/get-progress-reward-details"
retrieved: "2026-12-16"
---

# Get progress reward calculation details

```
GET /v1/partnership/reports/progress-reward/:compensation_id/detailed
```

Return order-level calculation rows for one progress-reward compensation record. Rows show the original and adjusted reward rates and the resulting progress-reward amount.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Runtime restrictions:

- `compensation_id` must have reward-order rows associated with the partner represented by the API key. Otherwise, the operation returns `NotFound`.

Rules:

- Use `limit` and `offset` together to paginate the result set.
- Keep the same filter set and ordering while retrieving additional pages.
- Only one sort field is applied. Supported fields are `progress_reward_amount_usd` and `reward_date`; prefix the field with `-` for descending order.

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
- `NotFound`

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

#### 404

Requested resource was not found or is not visible to the authenticated partner.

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
