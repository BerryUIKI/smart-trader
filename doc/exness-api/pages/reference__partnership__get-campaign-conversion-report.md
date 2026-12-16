---
title: "Get performance statistics (campaign)"
source: "https://www.exness-api.com/reference/partnership/get-campaign-conversion-report"
retrieved: "2026-12-16"
---

# Get performance statistics (campaign)

```
GET /v1/partnership/reports/conversion/campaign/:campaign_code
```

Return acquisition and conversion performance for one campaign. Use the campaign code from the Campaigns API and optional date, country, tag, and referrer filters to narrow the result.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Runtime restrictions:

- Metrics are evaluated in the partner context associated with the API key and restricted to the `campaign_code` in the path. If no matching conversion events exist, the report returns an empty result set.

Rules:

- The campaign is selected only by the required `campaign_code` path parameter.
- You can provide at most four `tags`. Each tag must contain one to 16 letters, digits, or underscores.
- `campaign_title`, when supplied, can contain up to 100 characters.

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
