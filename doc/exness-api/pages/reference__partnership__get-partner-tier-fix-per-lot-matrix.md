---
title: "Get tier fixed-per-lot matrices"
source: "https://www.exness-api.com/reference/partnership/get-partner-tier-fix-per-lot-matrix"
retrieved: "2026-12-16"
---

# Get tier fixed-per-lot matrices

```
GET /v1/partnership/partner-tier/tier/:tier_id/fix-per-lot-matrix
```

Return fixed-per-lot reward matrices for the requested tier. The `raw` and `zero` matrices apply to their respective client trading-account types: the matrix for the account on which a client trades is used to calculate the reward. Each matrix is grouped by instrument group and symbol, and includes first-level and, when available, second-level reward per lot.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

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
