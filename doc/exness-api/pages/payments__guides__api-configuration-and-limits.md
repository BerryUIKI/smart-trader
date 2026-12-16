---
title: "API Configuration and Limits"
source: "https://www.exness-api.com/payments/guides/api-configuration-and-limits"
retrieved: "2026-12-16"
---

# API Configuration and Limits

Use these limits to plan request rates for creating transfers, reading balances, and checking transfer status.

## Request rates

Each operation allows up to **3 requests per second (RPS) per API key**. The limit applies separately to each operation.

| Operation | Requests per second per API key |
| --- | --- |
| [POST `/v1/transfers`](https://www.exness-api.com/reference/payments/create-transfer) | 3 |
| [GET `/v1/transfers/{transfer_id}`](https://www.exness-api.com/reference/payments/get-transfer) | 3 |
| [GET `/v1/accounts/{account_id}/balance`](https://www.exness-api.com/reference/payments/get-account-balance) | 3 |

Requests using the same API key

All applications and workers using the same API key share the limit for each
operation. Requests for different accounts or transfers still count toward
that operation's limit.

## Recommended flow

1. 1

   Prepare credentials and confirm your setup with [Send Your First Request](https://www.exness-api.com/payments/get-started/send-first-request).
2. 2

   Configure request rates for each operation and API key using the table above.
3. 3

   Count requests from all applications and workers using the same key. Include status checks and retries.
4. 4

   On HTTP `429`, wait before retrying and reduce the request rate.

## Request scheduling

Spread requests over time and coordinate the applications and workers that use the same API key.

For example, status requests for three different transfers count toward the same 3 RPS limit for that API key. Balance reads and transfer creation each have their own 3 RPS limit.

Each retry is another API request, even when it uses the same idempotency key. Include retries when counting requests for the operation.

We recommend checking the transfer status every **2 seconds** while it is `processing`. Stop checking when it reaches `done` or `rejected`. Keep the total number of status requests for your API key within 3 RPS, even when checking several transfers. See [Check a Transfer Status](https://www.exness-api.com/payments/guides/transfer-status).

## Rate-limit errors

On HTTP `429` with code `3015` / `REQUEST_RATE_LIMIT`, wait before sending another request. All codes are listed in [Troubleshooting Your API Requests](https://www.exness-api.com/payments/guides/troubleshooting).

During periods of high load, the API may return HTTP `429` even when your request rate is below 3 RPS. Handle these responses in the same way.

- •

  Reduce the request ratePause requests for the affected operation. If rate limiting continues, wait longer between retries (backoff). Include requests from other workers using the same API key.
- •

  Reuse the idempotency keyFor a retry of `POST /v1/transfers`, reuse the same idempotency key and the exact same request. Generate a fresh timestamp and signature for each attempt.
- •

  After an unknown outcomeAfter an unknown outcome, the transfer may still exist even if a retry returns a rate-limit error. Follow [Recovery and idempotency](https://www.exness-api.com/payments/guides/recovery-idempotency).

## Related pages

- [Guides Overview](https://www.exness-api.com/payments/guides)
- [Create and Track a Transfer](https://www.exness-api.com/payments/get-started/recommended-integration-flow)
- [Check a Transfer Status](https://www.exness-api.com/payments/guides/transfer-status)
- [Recovery and idempotency](https://www.exness-api.com/payments/guides/recovery-idempotency)
- [Troubleshooting Your API Requests](https://www.exness-api.com/payments/guides/troubleshooting)
- [API Reference](https://www.exness-api.com/reference/payments/exness-payments-api)
