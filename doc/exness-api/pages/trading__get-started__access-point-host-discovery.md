---
title: "Access Point / Host Discovery"
source: "https://www.exness-api.com/trading/get-started/access-point-host-discovery"
retrieved: "2026-12-16"
---

# Access Point / Host Discovery

Resolve the Access Point before using account-scoped trading, configuration, history, market-data or WebSocket endpoints. Start with the API host shown in the DNS widget, then use the returned Access Point for that account.

## Before you start

- Create or obtain your [API key identifier and private signing key](https://www.exness-api.com/authentication/api-key-and-host-setup).
- Have the trading account ID that your API key can access.
- Copy the API host from the DNS widget in Key Management.

The DNS widget provides the API host for discovery. It is not the account Access Point. Call the discovery endpoint below before using account-scoped trading, configuration, history, market-data endpoints or WebSocket connections.

## API host and account Access Point

| Value | Use |
| --- | --- |
| API host from the DNS widget | Send the discovery request to this host. |
| `access_point` returned by discovery | Use it for account-scoped trading, configuration, history, market-data requests and WebSocket connections. |

Do not copy a hostname from an example or guess the API host URL from an account Access Point.

Discovery is rate limited. Resolve the Access Point once and cache it in your application instead of calling discovery before every request.

## Resolve an Access Point programmatically

Use `GET /v1/trading/access-point`. It requires `account_id` as a query parameter: a trading account ID represented as an unsigned 64-bit integer string.

1. 1

   Use the API host from the DNS widget as the discovery base URL.
2. 2

   Build `/v1/trading/access-point?account_id=123456`, replacing `123456` with your account ID.
3. 3

   [Sign the request](https://www.exness-api.com/authentication/request-signing) as `GET`. Include the complete path and query in `EXN-DATA.path`, exactly as sent.
4. 4

   Send the request and read `access_point` from the HTTP `200` response.
5. 5

   Use the returned Access Point for this account's trading, configuration, history, market-data requests and WebSocket connections. Sign the exact path and query sent to the server.

For signed Trader API GET requests, the `EXN-IDEMPOTENCY-KEY` header is required and its value must be empty. Do not omit the header. The signed `idempotency_key` field in `EXN-DATA` must also be an empty string.

### Request-shape example

Set `EXN_DISCOVERY_BASE_URL` to the API base URL from the DNS widget without a trailing slash. Replace the account ID and authentication placeholders before sending. This example does not generate a signature.

```bash
curl "${EXN_DISCOVERY_BASE_URL}/v1/trading/access-point?account_id=123456" \
  -H "EXN-API-KEY: <your-api-key>" \
  -H "EXN-IDEMPOTENCY-KEY;" \
  -H "EXN-TIMESTAMP: <fresh-unix-milliseconds>" \
  -H "EXN-SIGN-VERSION: 1" \
  -H "EXN-DATA: <base64url-encoded-signed-data>" \
  -H "EXN-SIGN: <base64url-encoded-signature>"
```

The semicolon in curl's `EXN-IDEMPOTENCY-KEY;` option sends the required header with an empty value. For this example, the signed `path` is `/v1/trading/access-point?account_id=123456`, not a full URL.

Illustrative HTTP `200` response; the URL is a placeholder:

```json
{
  "access_point": "https://access-point.example",
  "account_id": "123456"
}
```

`access_point` is a URL. The echoed `account_id` is a string, not a JSON number.

## Continue with the selected host

1. 1

   [Send your first REST request](https://www.exness-api.com/trading/get-started/send-first-request) to read account details. Replace the example host and account ID with your selected values.
2. 2

   Sign the exact request path and query as described in [Request signing](https://www.exness-api.com/authentication/request-signing). The signed `path` is not a full URL.
3. 3

   For streams, follow [Subscribe to WebSocket Events](https://www.exness-api.com/trading/get-started/subscribe-to-websocket-events). Sign the handshake as `GET` using the exact connection path and query sent to the server.

## If discovery fails

| HTTP status | What to check |
| --- | --- |
| `400` | Check the required `account_id` query parameter and request format. |
| `401` | Check the API key, signed headers and signature. |
| `403` | For API JSON, check the returned error code and account access. For HTML or plain text, see [403 response troubleshooting](https://www.exness-api.com/trading/guides/troubleshooting#a-403-response-contains-html-or-plain-text). |
| `429` | Retry after the time indicated by `Retry-After` or `retry_after`. |
| `500` | Read the response's `description` for more information. |
| `503` | The service is temporarily unavailable; retry later. |

If the API host is unavailable, obtain it from Key Management before sending the discovery request. Do not switch to a hostname copied from an example.
