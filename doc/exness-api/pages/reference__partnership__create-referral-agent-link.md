---
title: "Add referral agent"
source: "https://www.exness-api.com/reference/partnership/create-referral-agent-link"
retrieved: "2026-12-16"
---

# Add referral agent

```
POST /v1/partnership/referral-agent-links
```

Set up a referral agent for the person identified by email by creating a dedicated master-partner-owned link and assigning a partner-visible alias. The referral agent must satisfy the service eligibility checks; the response returns the new link and the agent's current commercial configuration.

Required scopes:

- write: `partnership.all`.

Runtime restrictions:

- `email` must identify an existing registered user who has completed the required KYC.
- The referral agent cannot be the same person as the partner creating the link.
- `alias` must be unique within the partner's referral-agent links.

Rules:

- `alias` must not exceed 50 characters.

Rate limits:

- This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
- An additional limit of **5 requests per 60 seconds** applies to this operation. Both limits apply.

Consistency and recovery notes:

- The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.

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
