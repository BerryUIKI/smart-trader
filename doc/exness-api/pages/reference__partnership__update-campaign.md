---
title: "Update campaign"
source: "https://www.exness-api.com/reference/partnership/update-campaign"
retrieved: "2026-12-16"
---

# Update campaign

```
PATCH /v1/partnership/campaigns/:campaign_code
```

Change the title, description, or archived state of a campaign. An archived campaign cannot be updated. The response returns the campaign after the update; read it again after an unknown write outcome before deciding whether to retry.

Required scopes:

- write: `partnership.all`.

Runtime restrictions:

- The campaign must belong to the partner associated with the API key. Archived campaigns cannot be updated.

Rules:

- `title`, when supplied, can contain up to 100 characters.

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
- `NotUnique`

## Request

## Responses

#### 200

Successful response.

#### 400

Invalid campaign or campaign-link request, including the conflicts and limits declared by the operation. The response uses the numeric request-processing or Partnership string-code envelope.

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
