---
title: "Send Your First Request"
source: "https://www.exness-api.com/trading/get-started/send-first-request"
retrieved: "2026-12-16"
---

# Send Your First Request

Before you start executing live trading operations, it is highly recommended to verify your connection with a simple test request.
By sending a basic request to view your account details, you can confirm that your API key, security signature, account access, and host connection are all working properly.

## Before you begin

Make sure you have the following ready before making your request:

- Your API key and secret, stored securely.
- Your specific account ID.
- The account Access Point returned by [Access Point / Host Discovery](https://www.exness-api.com/trading/get-started/access-point-host-discovery). Call discovery on the DNS widget Gateway host before sending this request.
- The ability to generate your EXN-DATA and EXN-SIGN security headers using [Request signing](https://www.exness-api.com/authentication/request-signing).

## User-Agent

Clients SHOULD include a User-Agent header identifying the
application, integration, or library making the request.

This information helps Exness analyze API usage and
troubleshoot integration issues.

## Example requests

For a complete runnable example that loads your private key, discovers the Access Point and sends this request, see [Code Examples](https://www.exness-api.com/trading/guides/code-examples#complete-read-only-example).

Use your selected host and account ID in the request below. The example hostname is illustrative. Keep the account ID in the URL and signed path identical; sign the path and query exactly as sent.

Here is an example of what a test request looks like using a command-line tool like curl:

```bash
curl -X GET "https://ap-4decef67.exness.com/v1/configuration/accounts/152706877/account" \
  -H "EXN-API-KEY: exnsk-{your_public_api_key}" \
  -H "EXN-IDEMPOTENCY-KEY;" \
  -H "EXN-TIMESTAMP: 1773656070123" \
  -H "EXN-SIGN-VERSION: 1" \
  -H "EXN-DATA: <base64url_encoded_payload>" \
  -H "EXN-SIGN: <base64url_encoded_signature>"
```

If you are building this into your own code, here is a basic structural example using a validated signing helper:

```python
# Pseudo-code: use your validated signing helper.
headers = sign_request(
    method="GET",
    path="/v1/configuration/accounts/152706877/account",
    body=None,
    idempotency_key="",
)
response = http.get("https://ap-4decef67.exness.com/v1/configuration/accounts/152706877/account", headers=headers)
```

## What to expect in return

A successful request returns account details. Illustrative response using the schema's example values:

```json
{
  "account_id": "152706877",
  "stream_id": "Standard",
  "account_type": "Standard",
  "account_name": "My trading account",
  "create_date": "2024-03-14T11:46:30+00:00",
  "is_demo": false
}
```

`account_id` is a string. Treat `stream_id` as an opaque price-stream identifier, distinct from `account_type`. `is_demo` identifies a demo trading server. When returned, account configuration such as currency and leverage is nested under `settings`. See [Get account details](https://www.exness-api.com/reference/trading/get-account-details) for the complete schema.

## Troubleshooting common errors

If your request fails, refer to this table to diagnose the issue and find a quick solution.

| HTTP status / code | What It Means | How to Fix It |
| --- | --- | --- |
| 401 / 1000 | Invalid API key | Check your API key value, expiration date, and account access. |
| 401 / 1001 | Invalid signature | Double-check your payload data, private key, timestamp, and data encoding format. |
| 404 / 2000 | Account not found | Verify your account ID and check your API key permissions. |
| 429 / 1 | Rate limited | You are sending requests too quickly; slow down and try again later. |
| 503 / 2 | Temporary unavailability | Our systems are temporarily busy; wait a moment and retry your request. |
