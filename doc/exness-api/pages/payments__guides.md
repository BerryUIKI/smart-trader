---
title: "Guides Overview"
source: "https://www.exness-api.com/payments/guides"
retrieved: "2026-12-16"
---

# Guides Overview

Guides walk you through one client task at a time: what you need beforehand, the request, the response, the errors to expect, and how to recover.

To create a transfer and check its status, start with [Create and Track a Transfer](https://www.exness-api.com/payments/get-started/recommended-integration-flow).

## Move funds

[Own accounts

Transfer between your own accounts

You move funds between two of your own accounts on the Exness platform.

](https://www.exness-api.com/payments/guides/transfer-own-accounts)[Partners

Transfer to another client

You are an authorized partner and send funds from your Partner Reward Wallet to another Exness client.

](https://www.exness-api.com/payments/guides/transfer-another-client)

## Track and verify

[Status

Check a transfer status

You track a created transfer until it is `done` or `rejected`.

](https://www.exness-api.com/payments/guides/transfer-status)[Balance

Read an account balance

You check the amount available for transfers before sending money.

](https://www.exness-api.com/payments/guides/account-balance)

## Recover safely

[Recovery

Recovery and idempotency

The outcome of a creation request is unknown — after a timeout, no response, a non-API response (an HTML page, or a JSON body from a proxy), `TRANSFER_OUTCOME_UNKNOWN`, `SYSTEM_INTERNAL_ERROR`, or `SYSTEM_TEMPORARY_UNAVAILABLE` — and you need to recover without sending money twice.

](https://www.exness-api.com/payments/guides/recovery-idempotency)

## Guides and API Reference

Configure request rates, including transfer status checks, with [API Configuration and Limits](https://www.exness-api.com/payments/guides/api-configuration-and-limits).

Guides explain how to complete a task and which rules matter for it. The [API Reference](https://www.exness-api.com/reference/payments/exness-payments-api) lists every operation, parameter, schema, response, and error of the contract. Use the guides to design your integration and the API Reference to implement each call.

## OpenAPI specification

The machine-readable contract of the Payments API is an OpenAPI 3.1 document. Use it to generate clients, import the API into your tools, or validate your requests.

[Download OpenAPI YAML](https://www.exness-api.com/openapi/payments.public.yaml)

## Related pages

[Create and Track a Transfer](https://www.exness-api.com/payments/get-started/recommended-integration-flow) · [Code Examples](https://www.exness-api.com/payments/guides/code-examples) · [Troubleshooting Your API Requests](https://www.exness-api.com/payments/guides/troubleshooting) · [API Reference](https://www.exness-api.com/reference/payments/exness-payments-api)
