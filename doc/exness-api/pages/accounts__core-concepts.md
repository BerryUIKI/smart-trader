---
title: "Core Concepts"
source: "https://www.exness-api.com/accounts/core-concepts"
retrieved: "2026-12-16"
---

# Core Concepts

The concepts used by the Account API.

## Settings

- •

  Desired leverageRequest a whole number from `1` to `2100000000`. The leverage available to a particular account also depends on the client and account type.
- •

  Execution typeThe execution type of a trading account: `INSTANT` or `MARKET`, uppercase and case-sensitive. Available only for accounts of the Pro type.

## How settings updates work

- •

  API hostRequests go to the host shown in the DNS widget in Key Management, not to the account Access Point.
- •

  Scope and accessRequires the Trading Full Access scope. The API key must be allowed to access the trading account.
- •

  Synchronous updateA `200` response with `{}` means the setting is applied. There is no ACK and no `operation_id`.
- •

  RetriesAfter a timeout, a 5xx or a 503 response you can repeat the same request. The last accepted request wins, so do not repeat an outdated value after you have sent a newer one.
- •

  Account stateThe operations are not available for archived accounts or accounts with a migration in progress.

## Related guides

| Concept | Guide | Reference |
| --- | --- | --- |
| Desired leverage | [Account Settings](https://www.exness-api.com/accounts/guides/account-settings) | [Set desired leverage](https://www.exness-api.com/reference/account/patch-account-leverage-desired) |
| Execution type | [Account Settings](https://www.exness-api.com/accounts/guides/account-settings) | [Set execution type](https://www.exness-api.com/reference/account/patch-account-execution-type) |
| Asynchronous trial deposit | [Trial Account Deposits](https://www.exness-api.com/accounts/guides/trial-deposits) | [Deposit to a trial account](https://www.exness-api.com/reference/account/deposit-trial-account) |
| API host | [API key and host setup](https://www.exness-api.com/authentication/api-key-and-host-setup) | — |
