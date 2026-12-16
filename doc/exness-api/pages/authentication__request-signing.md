---
title: "Authentication"
source: "https://www.exness-api.com/authentication/request-signing"
retrieved: "2026-12-16"
---

# Authentication

Sign every request with the current API key flow and EXN-* headers.

## How signed requests work

The client signs request metadata with an Ed25519 private key. The server validates the API key, timestamp, signed payload fields, path and query, body hash, signature, and access scope.

For API key creation options and the public key registration format, see [API key creation options](https://www.exness-api.com/authentication/api-key-and-host-setup#api-key-creation-options).

## Signed request headers

For Trading REST requests and WebSocket handshakes:

Clients SHOULD include a User-Agent header identifying the
application, integration, or library making the request.

This information helps Exness analyze API usage and
troubleshoot integration issues.

User-Agent is an HTTP header outside the signed `EXN-DATA` payload.

| Header | Required | Purpose |
| --- | --- | --- |
| `EXN-API-KEY` | Yes | Public API key identifier. Must match `api_key` inside `EXN-DATA`. |
| `EXN-IDEMPOTENCY-KEY` | Yes | Empty for signed GET requests; non-empty for mutating requests. |
| `EXN-TIMESTAMP` | Yes | Unix timestamp in milliseconds. Must match `timestamp` inside `EXN-DATA`. |
| `EXN-SIGN-VERSION` | Yes | Signature protocol version. Current value: `1`. |
| `EXN-DATA` | Yes | Base64url-encoded signed payload without `=` padding. |
| `EXN-SIGN` | Yes | Ed25519 signature of the decoded `EXN-DATA` payload bytes, base64url-encoded without `=` padding. |

## Decoded EXN-DATA payload

| Field | Description |
| --- | --- |
| `api_key` | Same value as `EXN-API-KEY`. |
| `idempotency_key` | Same value as `EXN-IDEMPOTENCY-KEY`; empty string for signed GET requests. |
| `timestamp` | Same value as `EXN-TIMESTAMP`, in Unix milliseconds. |
| `sign_version` | Same value as `EXN-SIGN-VERSION`. |
| `method` | Uppercase HTTP method, for example `GET` or `POST`. |
| `path` | Request path with query string exactly as sent by the client. |
| `body_hash` | SHA-256 hash of the exact request body, base64url-encoded without padding. |

## Signing rules

- `EXN-SIGN` signs the decoded `EXN-DATA` payload bytes, not the base64url string.
- `EXN-DATA` and `EXN-SIGN` must use base64url without `=` padding.
- For requests without a body, `body_hash` is the SHA-256 hash of the empty byte sequence: `47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU`.
- Query strings must be signed exactly as transmitted. Do not reorder, normalize, or re-encode query parameters after signing.
- Duplicate query parameters are rejected.
- For signed GET requests, `EXN-IDEMPOTENCY-KEY` must be present with an empty value.
- For mutating requests, `EXN-IDEMPOTENCY-KEY` must be non-empty.
- Generate a fresh timestamp and signature for every request.

## Example

For the Account API, use [Send Your First Request](https://www.exness-api.com/accounts/guides/account-settings#send-your-first-request) to sign a PATCH and send it directly to the DNS widget host.

For the Trader API, use the [complete read-only example](https://www.exness-api.com/trading/guides/code-examples#complete-read-only-example) to import your private key, discover your Access Point and send a signed request. The curl below shows the request shape only; generate fresh signed headers before sending it. Replace the host with the `access_point` returned by [Access Point / Host Discovery](https://www.exness-api.com/trading/get-started/access-point-host-discovery). The semicolon sends the required empty header in curl.

```bash
curl -X GET "https://ap-4decef67.exness.com/v1/configuration/accounts/123456/account" \
  -H "User-Agent: MyTradingApp/1.0" \
  -H "EXN-API-KEY: exnsk-{your_public_api_key}" \
  -H "EXN-IDEMPOTENCY-KEY;" \
  -H "EXN-TIMESTAMP: 1773656070123" \
  -H "EXN-SIGN-VERSION: 1" \
  -H "EXN-DATA: <base64url_encoded_payload>" \
  -H "EXN-SIGN: <base64url_encoded_signature>"
```

```json
{
  "api_key": "exnsk-{your_public_api_key}",
  "idempotency_key": "",
  "timestamp": 1773656070123,
  "sign_version": 1,
  "method": "GET",
  "path": "/v1/configuration/accounts/123456/account",
  "body_hash": "47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU"
}
```

## Common auth errors

| Code | `error_message` | Client action |
| --- | --- | --- |
| 1000 | `AUTH_INVALID_API_KEY` | Check `EXN-API-KEY`, key expiry, and `api_key` inside `EXN-DATA`. |
| 1001 | `AUTH_INVALID_SIGNATURE` | Check `EXN-DATA`, `EXN-SIGN`, private key, payload serialization, body hash, timestamp, and base64url encoding. |
| 1002 | `AUTH_PERMISSION_DENIED` | Check account access, source IP restrictions, and API key permissions. |

## Continue your journey

Now that you know how signing works, put it into practice by sending your first request to the API you are integrating with.

[Trading

Trading API

Learn how to get your API host and send your first request to view your account details

](https://www.exness-api.com/trading/get-started/access-point-host-discovery)[Accounts

Account API

Follow the steps to send a signed account settings update to the DNS widget host.

](https://www.exness-api.com/accounts/get-started#recommended-integration-flow)[Partnership

Partnership API

Send your first request to retrieve your default partner link

](https://www.exness-api.com/partnership/get-started/send-first-request)[Payments

Payments API

Send your first request to read the balance of one of your accounts

](https://www.exness-api.com/payments/get-started/send-first-request)
