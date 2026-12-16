---
title: "Get reward rates per lot"
source: "https://www.exness-api.com/reference/partnership/get-lot-commission"
retrieved: "2026-12-16"
---

# Get reward rates per lot

```
GET /v1/partnership/lot-commission
```

Return the per-lot reward rates needed to calculate an expected reward for a selected client trading-account type and trading instrument. This operation accepts `account_type` and `symbol`; it does not accept a number of lots or return a final reward amount. `multipliers` contains the available reward-per-lot rates for the requested account type and instrument, keyed by lowercase tier name. To estimate the reward for your current tier, obtain `tier_name` from `GET /v1/partnership/partner-tier/partner-state` and convert it to lowercase (for example, `Bronze` to `bronze`). Look up that key in `multipliers` and multiply the returned rate by the number of lots. If the key is absent, the rate is unavailable in this response; do not treat it as zero.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Runtime restrictions:

- Rates are retrieved using the partner's country.

Rules:

- For revenue-share (spread-share) account types, a calculated total is an estimate and can vary with spread.
- For fixed-per-lot account types, `multipliers` contains fixed per-lot rates.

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
