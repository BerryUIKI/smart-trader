---
title: "Exness API overview"
source: "https://www.exness-api.com/"
retrieved: "2026-12-16"
---

# Exness API overview

Use Exness API to connect external systems to Exness trading, partner, payments, and account-related workflows.

## Build integrations with Exness products.

Create or receive an API key, sign requests with EXN-* headers, then choose the product area you want to integrate: Trading, Accounts, Partnership, or Payments.

[Start onboarding](https://www.exness-api.com/authentication/api-key-and-host-setup)

![](https://www.exness-api.com/img/onboarding-banner-home.jpg)

## Build integrations with Exness products

Exness API is one unified developer platform to access different products within the Exness ecosystem. Choose the path that matches what you want to build.

[Trading

Trading API

Build trading integrations, trading bots, dashboards, market data tools, and account monitoring flows.

](https://www.exness-api.com/trading/get-started)[Accounts

Account API

Change trading account settings or submit a deposit to your trial account.

](https://www.exness-api.com/accounts/get-started)[Partnership

Partnership API

Work with reports, campaign and link data, rewards, rebates, and partner analytics.

](https://www.exness-api.com/partnership/get-started)[Payments

Payments API

Create supported transfers, check account balances, and read transfer status.

](https://www.exness-api.com/payments/get-started)[Security

Authentication

Create API keys, sign requests, manage permissions, and use the correct API host for the product.

](https://www.exness-api.com/authentication/api-key-and-host-setup)

## Get started in 3 steps

[1

Set up credentials

Create or receive an API key for the product you want to use. Keep the secret key private and use it only in a trusted server-side environment.

](https://www.exness-api.com/authentication/api-key-and-host-setup)[2

Sign your request

Use signed `EXN-*` headers and generate a fresh signature for every request.

](https://www.exness-api.com/authentication/request-signing)3

Send your first request

Open the product documentation, choose an endpoint, and use API Reference for exact request and response details.

## What you can build

Start from a product, then choose a concrete integration scenario.

### Trading

[Orders

Trading Operations

Place, modify, cancel, or close trading exposure through signed REST operations.

](https://www.exness-api.com/trading/get-started/place-first-trade)[Streams

Real-time Events

Subscribe to trading events, account state updates, ticks, and HMR events.

](https://www.exness-api.com/trading/get-started/subscribe-to-websocket-events)[Data

Market Data

Stream ticks and read candle history for charts, analytics, or strategy logic.

](https://www.exness-api.com/trading/get-started/subscribe-to-websocket-events)[Controls

API Configuration and Limits

Understand request limits, history caps, and runtime constraints.

](https://www.exness-api.com/trading/guides/api-configuration-and-limits)

### Partnership

[Clients

Client Reports

Read client-level and account-level partner reports for referred clients and their trading accounts.

](https://www.exness-api.com/partnership/guides/reports)[Performance

Performance Analysis

Analyse conversion, acquisition traffic, funnel metrics, and partner performance by supported dimensions.

](https://www.exness-api.com/partnership/guides/campaigns)[Rewards

Rewards History

Review partner rewards and reward orders associated with eligible client trading activity.

](https://www.exness-api.com/partnership/guides/partner-tiers)[Rebates

Rebates

Monitor rebate groups, rebate rows, payment status, and rebate processing results for reconciliation.

](https://www.exness-api.com/partnership/guides/autorebates)

### Payments

[Create

Create Transfer

Create a supported transfer from a source account to a destination account.

](https://www.exness-api.com/payments/guides/transfer-own-accounts)[Balance

Read Account Balance

Read the amount available for transfers from an account available to the API key.

](https://www.exness-api.com/payments/guides/account-balance)[Status

Check Transfer Status

Check whether a created transfer is still processing, done, or rejected.

](https://www.exness-api.com/payments/guides/transfer-status)[Client transfers

Transfer to Another Client

Send a supported transfer to another Exness client account.

](https://www.exness-api.com/payments/guides/transfer-another-client)[Partners

Partner Transfers

Send supported transfers from a Partner Reward Wallet to another Exness client account.

](https://www.exness-api.com/payments/guides/transfer-another-client)

## Prerequisites

- •

  Exness product accessYou need access to the Exness product you want to integrate with: Trading, Accounts, Partnership, or Payments.
- •

  API keyYou need an active API key and the signing credentials required for signed requests.
- •

  Scopes and access rightsYour API key must have permissions for the product and operation you want to use.
- •

  API hostUse the correct API host for the product. For Trader API, use the DNS widget Gateway host to discover the account Access Point before REST requests or WebSocket connections.

Security note

Keep secret keys private. Do not expose signing secrets in browser code, mobile apps, public repositories, or client-side scripts.

## Main paths

[Security

Authentication

Start here to understand API keys, signed requests, headers, scopes, permissions, and host setup.

](https://www.exness-api.com/authentication/request-signing)[First request

Send Your First Trading Request

Use the Trader API to read your account details.

](https://www.exness-api.com/trading/get-started/send-first-request)[Reference

API Reference

Use API Reference when you need exact endpoint details generated from OpenAPI YAML.

](https://www.exness-api.com/reference/trading/exness-trader-api)

## Recommended next step

Start with Authentication, then choose your product.

Set up API credentials, send a signed request, open the product guide for your use case, and use API Reference for exact request and response details.
