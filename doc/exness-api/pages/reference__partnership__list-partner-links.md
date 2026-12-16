---
title: "Get partner links list"
source: "https://www.exness-api.com/reference/partnership/list-partner-links"
retrieved: "2026-12-16"
---

# Get partner links list

```
GET /v1/partnership/partner/links
```

List partner link codes and their reward schema, default, blocked, custom, and account-binding attributes. Use this list to select a valid link for campaigns or client acquisition.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Rules:

- `exclude_ra=true` removes referral-agent links from the returned list.
- Returned links are ordered with default links first, then custom links, then by link code.

Rate limits:

- This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.

Consistency and recovery notes:

- The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.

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
