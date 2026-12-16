---
title: "Get default partner link"
source: "https://www.exness-api.com/reference/partnership/get-default-partner-link"
retrieved: "2026-12-16"
---

# Get default partner link

```
GET /v1/partnership/partner/default-link
```

Return the partner’s default public link as both a complete URL and its domain, path, and code components. Use it when an integration needs the standard link without selecting a custom code.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Runtime restrictions:

- To retrieve your default partner link, complete the identity verification required for your partner account in your country.

Rate limits:

- This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.

Consistency and recovery notes:

- For temporary errors, retry the request with backoff and fresh authentication headers. Honor `Retry-After` when returned. For authentication or access errors, correct the cause before retrying. See [Troubleshooting](https://www.exness-api.com/partnership/guides/troubleshooting) for code-specific actions.

Possible errors:

- `Throttled`
- `ServiceTransportError`
- `Error`
- `AuthenticationFailed`
- `PermissionDenied`
- `ValidationError`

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
