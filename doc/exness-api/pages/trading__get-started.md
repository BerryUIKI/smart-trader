---
title: "Trading API overview"
source: "https://www.exness-api.com/trading/get-started"
retrieved: "2026-12-16"
---

# Trading API overview

Use the Trading API to connect external systems to account data, market data, and trading workflows.

Current instrument support

Indices are available for trading and market data, subject to account and instrument conditions and market sessions. Stocks remain restricted for trading and market data. These restrictions do not hide existing orders, positions, trading history, or their transaction-event updates.

Use `tradable_only=true` to filter by static trading eligibility; it does not check market sessions. See [Available instruments](https://www.exness-api.com/reference/trading/get-available-instrument-list).

## Connect your integration to Exness accounts, trading, and market data.

Start with credentials, discover the account Access Point through the Gateway, then use it for signed REST requests and WebSocket connections.

![](https://www.exness-api.com/img/onboarding-banner-trading.jpg)

## Get started in 3 steps

[1

Prepare Credentials

Gather your Account ID, API Key, and Secret Key. Keep your Secret Key secure locally-never hardcode it or commit it to Git.

](https://www.exness-api.com/authentication/api-key-and-host-setup)[2

Resolve the Account Access Point

Use the Gateway host from the DNS widget to resolve the Access Point for your account. This step is required before Trader API REST requests and WebSocket connections.

](https://www.exness-api.com/trading/get-started/access-point-host-discovery)[3

Send Your First Signed Request

Read account details to check your credentials, host and signature before placing a trade or subscribing to WebSocket events.

](https://www.exness-api.com/trading/get-started/send-first-request)

## Prerequisites

- •

  Exness accountYou need an Exness platform-based account.
- •

  Full KYCYou need to provide proof of identity and proof of address (where applicable) before API access can be enabled.
- •

  Account ID, API Key, and Secret KeyAfter eligibility is met, create credentials in Key Management and keep the Secret Key secure locally.

## Expected result

After the quick start, you should have a signed request working, a confirmed account response, and a clear next path: trading operations or market data subscriptions.

## What you can build

- •

  Trading botOpen, modify, and close exposure through signed REST operations.
- •

  Market data integrationStream ticks and load candle history for charts, analytics, or strategy logic.
- •

  Account monitoringTrack balance, equity, used margin, open positions, and orders.
- •

  Automated SLTP managementAttach or modify Stop Loss and Take Profit through order workflows.
- •

  Custom trading dashboardCombine account state, orders, positions, deals, and market data in one interface.

## Core concepts preview

[Account

Accounts

Account trading details, trading status, leverage, margin call, and stop out.

](https://www.exness-api.com/trading/core-concepts)[Trading

Orders

Trading instructions, pending orders, and SLTP objects.

](https://www.exness-api.com/trading/core-concepts)[Exposure

Positions

Open market exposure created by executed operations.

](https://www.exness-api.com/trading/core-concepts)[Execution

Deals

Execution results and balance-affecting events.

](https://www.exness-api.com/trading/core-concepts)[Realtime

Market Data

Ticks, candles, instrument updates, and account state events.

](https://www.exness-api.com/trading/core-concepts)[Risk

Margin & HMR

Margin, leverage, and High Margin Requirement periods.

](https://www.exness-api.com/trading/core-concepts)

## Main paths

[Security

Authentication

Required signed request headers and signature rules.

](https://www.exness-api.com/authentication/request-signing)[Host

Access Point / Host Discovery

How to use the DNS widget host or host discovery before account-scoped requests.

](https://www.exness-api.com/trading/get-started/access-point-host-discovery)[Examples

Code Examples

cURL, Python, and WebSocket examples.

](https://www.exness-api.com/trading/guides/code-examples)[Fix issues

Troubleshooting

HTTP statuses, public API errors, retry guidance, and checklists.

](https://www.exness-api.com/trading/guides/troubleshooting)
