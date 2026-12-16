---
title: "Exness Trader API"
source: "https://www.exness-api.com/reference/trading/exness-trader-api"
retrieved: "2026-12-16"
---

Version: 1.0.2

[Download OpenAPI YAML](https://www.exness-api.com/openapi/trading.public.yaml)

# Exness Trader API

## Access Point discovery

1. Copy the Gateway HTTPS base URL from the DNS widget in Key Management.
2. On that Gateway, send a signed `GET /v1/trading/access-point`. Set the required `account_id` query parameter
   to the trading account ID as a decimal string. Sign the exact path and query you send.
3. Read `access_point` from the `200` response. Use that HTTPS URL as the REST base URL for the account.
   For WebSocket connections, change its scheme to `wss://` and append the stream path.
   Discovery is rate limited, so cache the Access Point for each account.

Set `EXN_DISCOVERY_BASE_URL` to the Gateway base URL without a trailing slash. In the example below,
set `path` in the signed payload to `/v1/trading/access-point?account_id=123456`. Generate fresh signed
headers before sending the request. The `EXN-IDEMPOTENCY-KEY;` argument tells curl to send an empty header value.

```bash
curl "${EXN_DISCOVERY_BASE_URL}/v1/trading/access-point?account_id=123456" \
  -H 'User-Agent: MyTradingApp/1.0' \
  -H 'EXN-API-KEY: <api_key>' \
  -H 'EXN-IDEMPOTENCY-KEY;' \
  -H 'EXN-TIMESTAMP: <unix_time_ms>' \
  -H 'EXN-SIGN-VERSION: 1' \
  -H 'EXN-DATA: <base64url_encoded_payload>' \
  -H 'EXN-SIGN: <base64url_encoded_signature>'
```

The `200` response includes the Access Point URL and echoes `account_id` as a JSON string.

```json
{
  "access_point": "https://access-point.example",
  "account_id": "123456"
}
```

## Request headers

Send **all six signing headers** with every signed request, including discovery, REST, and WebSocket handshakes.
If any of the following five headers is missing, the request can be rejected before it reaches the API.

- `EXN-API-KEY`
- `EXN-DATA`
- `EXN-SIGN`
- `EXN-SIGN-VERSION`
- `EXN-TIMESTAMP`

The signing protocol also requires `EXN-IDEMPOTENCY-KEY`. For signed `GET` requests, include the header
with an empty value and set `idempotency_key` in the signed payload to an empty string. For requests that
change data, send a non-empty key and use the same value in the signed payload.

For REST requests and WebSocket handshakes to the account's Access Point, clients SHOULD include
`User-Agent` to identify their application or integration, for example `MyTradingApp/1.0`.

## HTTP 403 with Cloudflare error 1010

Cloudflare error `1010` indicates that access was denied based on the client's signature. If the response is JSON,
look for `cloudflare_error: true` and `error_code: 1010`. Stop automatic retries and contact Exness Support with
the Ray ID and UTC timestamp from the response.
See [Cloudflare Error 1010](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1010/).

## Domain model

- Order = trading instruction
- Position = open exposure
- Operational and Trading history via Trading
- Realtime updates via Server Events
- Static and semi-static settings via Configuration

## General API rules

Authorization:

- To authenticate with a public API key, sign each request with your Ed25519 private key.
- `EXN-DATA` contains a base64url-encoded JSON payload with the fields that are signed.
- `EXN-SIGN` contains the Ed25519 signature of the decoded `EXN-DATA` payload.
- `EXN-DATA` and `EXN-SIGN` must use base64url without `=` padding.
- `EXN-SIGN-VERSION` must be `1`.
- The signed payload must contain:
  - `api_key`: same value as `EXN-API-KEY`
  - `idempotency_key`: same value as `EXN-IDEMPOTENCY-KEY`; empty string for signed `GET` requests
  - `timestamp`: Unix time in milliseconds, same value as `EXN-TIMESTAMP`
  - `sign_version`: same value as `EXN-SIGN-VERSION`
  - `method`: uppercase HTTP method, for example `POST`
  - `path`: request path with query string exactly as sent by the client
  - `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding
- `EXN-SIGN` signs the decoded `EXN-DATA` payload bytes, not the base64url string.
- For requests without a body, `body_hash` is the SHA-256 hash of the empty string, base64url-encoded without padding.
- Query strings must be signed exactly as transmitted. Clients must not reorder or re-encode query parameters after signing.
- Duplicate query parameters are rejected.
- The timestamp must be close to the server time. Clients should generate a fresh signature for every request.
- The API key must be allowed to access the requested account, source IP, and operation scope.
- Authentication headers are modeled as OpenAPI security schemes, not as ordinary operation parameters.
  This keeps generated clients and Swagger UI from showing duplicate credential inputs.
- Identify Exness API authentication errors by the `code` and `error_message` fields.

The following examples use the Access Point returned by discovery. Generate fresh signed headers before sending either request.

**Signed POST example**

```http
POST /v1/trading/accounts/123456/orders HTTP/1.1
Host: access-point.example
User-Agent: MyTradingApp/1.0
EXN-API-KEY: exnsk-live-example
EXN-IDEMPOTENCY-KEY: order-20260316-0001
EXN-TIMESTAMP: 1773656070123
EXN-SIGN-VERSION: 1
EXN-DATA: <base64url_encoded_payload>
EXN-SIGN: <base64url_encoded_signature>
Content-Type: application/json
Content-Length: 85

{"instrument":"EURUSD","side":"buy","type":"limit","volume":"0.10","price":"1.07500"}
```

Decoded `EXN-DATA` payload for the signed POST:

```json
{
  "api_key": "exnsk-live-example",
  "idempotency_key": "order-20260316-0001",
  "timestamp": 1773656070123,
  "sign_version": 1,
  "method": "POST",
  "path": "/v1/trading/accounts/123456/orders",
  "body_hash": "LJ2GwCbTBUhiaZ50AipLEHBxbwSZQMNDYbJ_CHBLrpg"
}
```

**Signed GET example**

```http
GET /v1/configuration/accounts/123456/account HTTP/1.1
Host: access-point.example
User-Agent: MyTradingApp/1.0
EXN-API-KEY: exnsk-live-example
EXN-IDEMPOTENCY-KEY:
EXN-TIMESTAMP: 1773656070123
EXN-SIGN-VERSION: 1
EXN-DATA: <base64url_encoded_payload>
EXN-SIGN: <base64url_encoded_signature>
```

Decoded `EXN-DATA` payload for the signed GET:

```json
{
  "api_key": "exnsk-live-example",
  "idempotency_key": "",
  "timestamp": 1773656070123,
  "sign_version": 1,
  "method": "GET",
  "path": "/v1/configuration/accounts/123456/account",
  "body_hash": "47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU"
}
```

Date and time:

- all date-time values are returned in UTC
- ISO 8601 format with explicit offset is used, for example: `2026-03-16T12:54:30+00:00`

Pagination:

- cursor is an opaque continuation token
- cursor must not be parsed or modified by the client
- when cursor is used, it cannot be combined with filters except `limit`, unless explicitly stated otherwise

Sorting:

- historical collections are returned in ascending chronological order, from older to newer, unless explicitly stated otherwise

Monetary values and numeric precision:

- account monetary values are represented as decimal strings, expressed in the account currency, and rounded according to the decimal precision of that currency
- examples with 2 decimal places assume an account currency that uses 2 decimal places
- trading volumes are represented as decimal strings to avoid precision loss
- trading request/entity price fields are represented as decimal strings to avoid precision loss
- market data prices, including tick bid/ask and candle OHLC values, are represented as JSON numbers and modeled in OpenAPI as `type: number`, `format: double`
- volume and instrument price precision are instrument-specific and must not be inferred from account currency precision

Idempotency:

- mutating trading methods require an idempotency key
- clients should use the same idempotency key when safely retrying the same request
- if the same idempotency key is reused for the same account, operation kind, and request payload,
  the duplicate request is accepted with the original `operation_id` and is not executed again
- if the same idempotency key is reused for the same account and operation kind with a different
  request payload, the request is rejected as a duplicate key conflict
- idempotency records are retained for a limited time; after the retention period expires, the same key may
  be treated as a new request
- when an idempotency key is provided, it is echoed back as `client_request_id` in the ACK response,
  in the corresponding `transaction_event`, and in the operation status response;
  this allows correlating events with originating requests without storing the `operation_id` mapping
- idempotency key length must be 5..128 characters
- allowed characters are `A-Z`, `a-z`, `0-9`, `.`, `_`, `-`, `~`

Async trading operations:

- mutating trading methods return ACK with `operation_id`
- final execution result is delivered through Server Events and can be read from operation status
- clients should use `operation_id` or `client_request_id` to correlate REST requests with operation and transaction events
- REST errors before ACK are limited to synchronous request, authentication, authorization, account lookup,
  rate limit, and service availability failures
- trading-rule and execution failures after ACK are represented by public `error_code` and `error_message`
  fields in `transaction_event` and operation status payloads
- operation-level `x-public-error-codes` lists synchronous REST error codes
- operation-level `x-public-async-error-codes` lists final asynchronous trading result codes

Current state vs history:

- current trading state is available through Trading Snapshot and Server Events
- historical closed orders and deals are available through Trading History
- open orders and open positions are not returned by Trading History

## Authentication

- API Key: ExnApiKeyAuth
- API Key: ExnTimestampAuth
- API Key: ExnDataAuth
- API Key: ExnSignatureAuth
- API Key: ExnSignVersionAuth
- API Key: ExnIdempotencyKeyAuth

Public API key identifier used by signed requests.

This value must match the `api_key` field inside the signed `EXN-DATA` payload.
Unknown, expired, or mismatched API keys are returned as `AUTH_INVALID_API_KEY`.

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
- `method`: uppercase HTTP method, for example `POST`
- `path`: request path with query string exactly as sent by the client
- `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding

Example decoded payload:

```json
{
  "api_key": "exnsk-live-example",
  "idempotency_key": "order-20260316-0001",
  "timestamp": 1773656070123,
  "sign_version": 1,
  "method": "POST",
  "path": "/v1/trading/accounts/123456789/orders",
  "body_hash": "47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU"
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
