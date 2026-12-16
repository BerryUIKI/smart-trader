---
title: "Get performance statistics (conversion)"
source: "https://www.exness-api.com/reference/partnership/list-conversion-reports"
retrieved: "2026-12-16"
---

# Get performance statistics (conversion)

```
GET /v1/partnership/reports/conversion
```

Analyze how referred clients progress from a link click through registration, deposit, trading, and reward. Group the funnel by one dimension, such as date, campaign, link, country, or referrer, then use filters to narrow the selected population.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Rules:

- When `group_by` is `day`, both `date_from` and `date_to` are required and the period must not exceed 180 days.
- `ordering` is required. Supply at least one supported sort field, for example `-day` when `group_by=day`. A missing or empty value returns HTTP 400.
- Use `limit` and `offset` together to paginate the result set.
- Keep the same filter set and ordering while retrieving additional pages.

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
