---
title: "Accounts overview"
source: "https://www.exness-api.com/accounts/get-started"
retrieved: "2026-12-16"
---

# Accounts overview

Use the Account API to change the desired leverage or execution type of a trading account, or to [deposit into your trial trading account](https://www.exness-api.com/accounts/guides/trial-deposits).

## Manage your trading account.

Create an API key to change account settings or fund your trial account.

![](https://www.exness-api.com/img/onboarding-banner-accounts.jpg)

## Recommended Integration Flow

[1

Prepare credentials and API Host

In Key Management, create an API key with Trading Full Access for your trading account and save your signing credentials. Copy the HTTPS host from the DNS widget and send Account API requests directly to it.

](https://www.exness-api.com/authentication/api-key-and-host-setup#key-management-flow)[2

Sign the request

Use your signing helper to generate the headers for your request.

](https://www.exness-api.com/authentication/request-signing#signing-rules)[3

Send Your First Request

Send a signed leverage update for your chosen account. HTTP 200 with an empty JSON object confirms the update.

](https://www.exness-api.com/accounts/guides/account-settings#send-your-first-request)

## Prerequisites

- •

  API key and signing credentialsWith the `Trading Full Access` scope and access to the trading account. See [API key and host setup](https://www.exness-api.com/authentication/api-key-and-host-setup).
- •

  API hostThe host shown in the DNS widget in Key Management. Send account-settings requests to this host, not to the account Access Point.
- •

  Request signingImplemented as described in [Request signing](https://www.exness-api.com/authentication/request-signing).
- •

  An eligible accountFor settings changes, the account must not be archived or undergoing migration. Changing execution type requires a Pro account. Deposits require a trial account that you own.

## Expected result

A settings update returns HTTP `200` with `{}` once applied. A trial deposit returns HTTP `202` with `{}` when accepted for processing. The balance may update later.

## What you can do

- •

  Set desired leverageSend `PATCH /v1/accounts/{account_id}/leverage_desired` with a whole number from `1` to `2100000000`.
- •

  Set execution typeSend `PATCH /v1/accounts/{account_id}/execution_type` with `INSTANT` or `MARKET`.
- •

  Deposit to a trial accountSend `POST /v1/accounts/{account_id}/deposit` with a positive decimal amount in the account currency. See [Trial Account Deposits](https://www.exness-api.com/accounts/guides/trial-deposits).

## Main paths

[Concepts

Core Concepts

The settings, the API host and the synchronous update model.

](https://www.exness-api.com/accounts/core-concepts)[Guide

Account Settings

Choose a setting and run your first signed update.

](https://www.exness-api.com/accounts/guides/account-settings)[Guide

Troubleshooting

Resolve a rejected request or an update with an unknown outcome.

](https://www.exness-api.com/accounts/guides/troubleshooting)[Reference

Account API Reference

Generated operations, parameters and responses.

](https://www.exness-api.com/reference/account/patch-account-leverage-desired)
