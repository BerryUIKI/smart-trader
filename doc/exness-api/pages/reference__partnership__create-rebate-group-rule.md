---
title: "Create rebate group rule"
source: "https://www.exness-api.com/reference/partnership/create-rebate-group-rule"
retrieved: "2026-12-16"
---

# Create rebate group rule

```
POST /v1/partnership/autorebates/groups/:group_id/rules
```

Add a rule that determines which rebate percentage applies to eligible client accounts. The new rule is active immediately at 0%, has no matching conditions, and comes after existing active rules. It can apply to accounts not matched by an earlier rule. Use the returned rule ID to set the intended percentage and qualifying account types or reward volumes with the update operation. If the group's active-rule limit has been reached, creation returns HTTP 400. Adding a rule to an `AUTO` group can switch it to `MANUAL`.

Required scopes:

- write: `partnership.all`.

Rate limits:

- This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.

Consistency and recovery notes:

- This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule, client settings, or rebate rows before deciding whether to send the write again.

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

Rule created.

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
