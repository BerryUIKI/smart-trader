---
title: "Get rebate group client accounts list"
source: "https://www.exness-api.com/reference/partnership/list-rebate-group-clients"
retrieved: "2026-12-16"
---

# Get rebate group client accounts list

```
GET /v1/partnership/autorebates/groups/:group_id/clients
```

List the client trading accounts assigned to a rebate group. Rows include the effective rebate percentage, reward and processed-rebate amounts, destination account, and account attributes.

Required scopes:

- read: `partnership.all:read` or `partnership.all`.

Rules:

- Use `limit` and `offset` together to paginate the result set.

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
