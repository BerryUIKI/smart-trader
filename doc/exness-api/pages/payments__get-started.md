---
title: "Payments API overview"
source: "https://www.exness-api.com/payments/get-started"
retrieved: "2026-12-16"
---

# Payments API overview

The Exness Payments API lets you move funds between Exness accounts from your own systems: between your own accounts, or — if you are an authorized partner — from your Partner Reward Wallet to an account of another Exness client. You can also read the balance of your accounts and the status of your transfers.

## Move funds between Exness accounts from your own systems.

Create an API key, confirm your setup with a read-only balance request, then create transfers and track them to their final status.

![](https://www.exness-api.com/img/onboarding-banner-payments.jpg)

## Get started in 3 steps

[1

Create an API key

Create a key with the scope you need and store your credentials securely.

](https://www.exness-api.com/authentication/api-key-and-host-setup)[2

Send your first request

Read the balance of one of your accounts to confirm that your key, host, and request signing work.

](https://www.exness-api.com/payments/get-started/send-first-request)[3

Create your first transfer

Choose the guide for your use case — your own accounts or another client — then track the transfer to its final status.

](https://www.exness-api.com/payments/guides#move-funds)

## Prerequisites

- •

  API key and signing credentialsWith the `Internal transfers` scope for transfers between your own accounts, or the `Partner transfers` scope for transfers to other clients. See [Payments scopes](https://www.exness-api.com/authentication/api-key-and-host-setup#api-key-scopes).
- •

  API hostProvided during onboarding, together with your API credentials. All paths in this documentation are relative to that host.
- •

  Request signingImplemented as described in [Request signing](https://www.exness-api.com/authentication/request-signing).
- •

  Account numbersThe accounts you use. You find your wallets in your Personal Area under Payments & wallet, and your trading accounts under Trading → Accounts. Partners find their Reward Wallet number in the Partner Personal Area under Wallet accounts. See [Accounts and identifiers](https://www.exness-api.com/payments/core-concepts#accounts-and-identifiers).
- •

  Supported accountsOnly accounts on the Exness platform are supported. MT4 and MT5 accounts cannot be used as a source or a destination.

## Expected result

After the first request you receive the balance of your account with HTTP `200`. This confirms that your API key is active, your request reaches the API host, your key has access to the account, and your request signature is correct. You are ready to create the transfers that the scopes of your key allow.

## What you can build

- •

  Transfers between your own accountsMove funds between your wallets and trading accounts, for example to rebalance funds from an automated strategy.
- •

  Partner payoutsAs an authorized partner, send funds from your Reward Wallet to your clients' accounts.
- •

  Balance checksCheck how much is available for transfers on an account before you send money.
- •

  Transfer trackingFollow each transfer to its final status and reconcile the results in your own systems.

## Core concepts preview

[Transfer

Transfers

A movement of funds between two Exness accounts, identified by `transfer_id`. Transfers cannot be cancelled or reversed through the API.

](https://www.exness-api.com/payments/core-concepts)[Destination

Destination type

Every transfer states whose account receives the money: `own_account` or `another_client`.

](https://www.exness-api.com/payments/core-concepts)[Lifecycle

Transfer status

`processing` while the transfer is in progress; `done` or `rejected` once it is final.

](https://www.exness-api.com/payments/core-concepts)[Safety

Idempotency key

A key you generate for each transfer; resending the same request with the same key never sends the money twice.

](https://www.exness-api.com/payments/core-concepts)[Accounts

Balance

The amount available for transfers from an account.

](https://www.exness-api.com/payments/core-concepts)

## Main paths

[Start

Send Your First Request

Verify your setup with a safe read-only request.

](https://www.exness-api.com/payments/get-started/send-first-request)[Flow

Create and Track a Transfer

Create transfers, check their status, and handle errors.

](https://www.exness-api.com/payments/get-started/recommended-integration-flow)[Concepts

Core Concepts

Transfers, accounts, statuses, amounts, and idempotency.

](https://www.exness-api.com/payments/core-concepts)[Guides

Guides

Task-oriented walkthroughs and the OpenAPI YAML download.

](https://www.exness-api.com/payments/guides)[Fix issues

Troubleshooting

Error codes and what to do about them.

](https://www.exness-api.com/payments/guides/troubleshooting)[Reference

API Reference

Every operation, parameter, schema, and error.

](https://www.exness-api.com/reference/payments/exness-payments-api)
