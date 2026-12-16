---
title: "Set client account comment"
source: "https://www.exness-api.com/reference/partnership/create-report-client-comment"
retrieved: "2026-12-16"
---

# Set client account comment

```
POST /v1/partnership/reports/clients/comment
```

Create or replace the partner comment associated with a client trading account and comment type. After an unknown write outcome, read the Client accounts report before retrying.

Required scopes:

- write: `partnership.all`.

Runtime restrictions:

- The `partner_account` and `client_account` pair must identify a client-account record visible to the partner associated with the API key. Otherwise, the operation returns `NotFound`.

Rules:

- `comment` can contain up to 700 characters. An empty string replaces the current comment with an empty value.
- `comment_type` must be `CLIENT` or `SUBPARTNER`; when omitted, it defaults to `CLIENT`.
- A comment is unique for the `partner_account`, `client_account`, and `comment_type` combination. A subsequent request for the same combination replaces the existing comment.

Rate limits:

- This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.

Consistency and recovery notes:

- The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.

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
