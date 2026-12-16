---
title: "Exness Account API"
source: "https://www.exness-api.com/reference/account/exness-account-api"
retrieved: "2026-12-16"
---

Version: 1.0.0

[Download OpenAPI YAML](https://www.exness-api.com/openapi/account.public.yaml)

# Exness Account API

Change account settings and submit deposits to trial accounts.

General API rules:

Send all Account API requests directly to the HTTPS host shown in the DNS widget in Key Management.

Authorization:

- authentication is request signing with a public API key
- signed requests use the `EXN-*` headers documented in the security schemes
- `EXN-DATA` contains a base64url-encoded JSON payload with the fields that are signed
- `EXN-SIGN` contains the Ed25519 signature of the decoded `EXN-DATA` payload
- `EXN-DATA` and `EXN-SIGN` must use base64url without `=` padding
- `EXN-SIGN-VERSION` must be `1`
- the signed payload must contain:
  - `api_key`: same value as `EXN-API-KEY`
  - `idempotency_key`: same value as `EXN-IDEMPOTENCY-KEY`; empty string for signed `GET` requests
  - `timestamp`: Unix time in milliseconds, same value as `EXN-TIMESTAMP`
  - `sign_version`: same value as `EXN-SIGN-VERSION`
  - `method`: uppercase HTTP method, for example `PATCH`
  - `path`: request path with query string exactly as sent by the client
  - `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding
- `EXN-SIGN` signs the decoded `EXN-DATA` payload bytes, not the base64url string
- for requests without a body, `body_hash` is the SHA-256 hash of the empty string, base64url-encoded without padding
- query strings must be signed exactly as transmitted; clients must not reorder or re-encode query parameters after signing
- duplicate query parameters are rejected
- the timestamp must be close to the server time; clients should generate a fresh signature for every request
- the API key must be allowed to access the requested account, source IP, and operation scope
- authentication headers are modeled as OpenAPI security schemes, not as ordinary operation parameters
- for HTTP `400` on a settings update, a numeric `code` comes with an `error_message`.
  A string `code` may come with a `message` explaining why the update was rejected.

Signed PATCH example:

```http
PATCH /v1/accounts/123456789/leverage_desired HTTP/1.1
EXN-API-KEY: exnsk-live-example
EXN-IDEMPOTENCY-KEY: set-leverage-0001
EXN-TIMESTAMP: 1773656070123
EXN-SIGN-VERSION: 1
EXN-DATA: <base64url_encoded_payload>
EXN-SIGN: <base64url_encoded_signature>
Content-Type: application/json

{"leverage_desired":500}
```

Decoded `EXN-DATA` payload for the signed PATCH:

```json
{
  "api_key": "exnsk-live-example",
  "idempotency_key": "set-leverage-0001",
  "timestamp": 1773656070123,
  "sign_version": 1,
  "method": "PATCH",
  "path": "/v1/accounts/123456789/leverage_desired",
  "body_hash": "pq9tI5ALmpIdBw5JULKI2Py5V97L2kBUOlVNo5g7JI0"
}
```

Date and time:

- all date-time values are returned in UTC
- ISO 8601 format with explicit offset is used, for example: `2026-03-16T12:54:30+00:00`

## Authentication

- API Key: ExnApiKeyAuth
- API Key: ExnTimestampAuth
- API Key: ExnDataAuth
- API Key: ExnSignatureAuth
- API Key: ExnSignVersionAuth
- API Key: ExnIdempotencyKeyAuth

Public API key identifier used by signed requests.

This value must match the `api_key` field inside the signed `EXN-DATA` payload.
An unknown or expired key returns HTTP `401` with `1000 AUTH_INVALID_API_KEY`.
If the key is valid but differs from `api_key` in `EXN-DATA`, the response is
HTTP `400` with `3001 REQUEST_INVALID_PARAMETERS`.

|  |  |
| --- | --- |
| Security Scheme Type: | apiKey |
| Header parameter name: | EXN-API-KEY |

Unix timestamp in milliseconds used by signed requests.

This value must match the `timestamp` field inside the signed `EXN-DATA` payload.
Clients should generate a fresh timestamp and signature for every request.
Requests outside the accepted server time window are rejected.

|  |  |
| --- | --- |
| Security Scheme Type: | apiKey |
| Header parameter name: | EXN-TIMESTAMP |

Base64url-encoded signed data payload, without `=` padding.

The decoded payload is a JSON object with the following fields:

- `api_key`: same value as `EXN-API-KEY`
- `idempotency_key`: same value as `EXN-IDEMPOTENCY-KEY`; empty string for signed `GET` requests
- `timestamp`: same value as `EXN-TIMESTAMP`
- `sign_version`: same value as `EXN-SIGN-VERSION`
- `method`: uppercase HTTP method, for example `PATCH`
- `path`: request path with query string exactly as sent by the client
- `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding

Example decoded payload:

```json
{
  "api_key": "exnsk-live-example",
  "idempotency_key": "set-leverage-0001",
  "timestamp": 1773656070123,
  "sign_version": 1,
  "method": "PATCH",
  "path": "/v1/accounts/123456789/leverage_desired",
  "body_hash": "pq9tI5ALmpIdBw5JULKI2Py5V97L2kBUOlVNo5g7JI0"
}
```

|  |  |
| --- | --- |
| Security Scheme Type: | apiKey |
| Header parameter name: | EXN-DATA |

Ed25519 signature for the decoded `EXN-DATA` payload, encoded as base64url without `=` padding.

Invalid signatures are returned as `AUTH_INVALID_SIGNATURE`.

|  |  |
| --- | --- |
| Security Scheme Type: | apiKey |
| Header parameter name: | EXN-SIGN |

Signature protocol version.

The only supported value is `1`. This value must match the `sign_version` field inside `EXN-DATA`.

|  |  |
| --- | --- |
| Security Scheme Type: | apiKey |
| Header parameter name: | EXN-SIGN-VERSION |

Idempotency and correlation key for signed requests.

For mutating requests, this header is required and must contain a 5..128 character key.
For signed `GET` requests, this header is still required by the signature protocol,
but its value must be empty.
This value must match the `idempotency_key` field inside `EXN-DATA`.

Allowed characters for non-empty keys are `A-Z`, `a-z`, `0-9`, `.`, `_`, `-`, `~`.

|  |  |
| --- | --- |
| Security Scheme Type: | apiKey |
| Header parameter name: | EXN-IDEMPOTENCY-KEY |
