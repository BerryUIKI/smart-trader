---
title: "Send Your First Request"
source: "https://www.exness-api.com/payments/get-started/send-first-request"
retrieved: "2026-12-16"
---

# Send Your First Request

Your first request reads the balance of one of your accounts. It is read-only, changes nothing, and exercises the complete request-signing flow.

## Before you begin

- •

  API key and signing credentialsWith the `Internal transfers` or `Partner transfers` scope. See [API key and host setup](https://www.exness-api.com/authentication/api-key-and-host-setup).
- •

  API hostProvided during onboarding. The path below is relative to that host.
- •

  Request signingEvery request carries the signed `EXN-*` headers described in [Request signing](https://www.exness-api.com/authentication/request-signing). A complete signing helper is available in [Code Examples](https://www.exness-api.com/payments/guides/code-examples).
- •

  An account numberUse one of your wallets (Personal Area → Payments & wallet) or trading accounts on the Exness platform (Personal Area → Trading → Accounts). Partners can use their Reward Wallet number (Partner Personal Area → Wallet accounts). Send the account number as a string, exactly as shown.

## Example requests

`GET /v1/accounts/{account_id}/balance`

The example below is structural: replace the placeholders in angle brackets with your values. For a runnable implementation, see [Read a balance](https://www.exness-api.com/payments/guides/code-examples#read-a-balance) in Code Examples.

```http
GET /v1/accounts/8066808/balance HTTP/1.1
EXN-API-KEY: <your API key>
EXN-IDEMPOTENCY-KEY:
EXN-TIMESTAMP: <current Unix time in milliseconds>
EXN-SIGN-VERSION: 1
EXN-DATA: <base64url-encoded signed payload>
EXN-SIGN: <base64url-encoded signature>
```

For this GET request

- `EXN-IDEMPOTENCY-KEY` is present with an empty value, and the signed `idempotency_key` field is an empty string.
- The request has no body, so the signed `body_hash` is the SHA-256 hash of the empty string: `47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU`.
- The signed `path` is `/v1/accounts/8066808/balance`, exactly as sent.

## What to expect in return

HTTP `200` with the account balance:

```json
{
  "account_id": "8066808",
  "balance": "1000.00",
  "currency": "USD"
}
```

`balance` is the amount available for transfers from the account, as a non-negative decimal string in the account currency.

A `200` response proves that your API key is active, your key has access to the account, and your request signature is correct. To create transfers and track their status, continue with [Create and Track a Transfer](https://www.exness-api.com/payments/get-started/recommended-integration-flow).

## Troubleshooting common errors

| HTTP | code | error_message | What to do |
| --- | --- | --- | --- |
| 401 | 1000 | `AUTH_INVALID_API_KEY` | The API key is invalid or inactive. Check the `EXN-API-KEY` header and the signed `api_key` field. |
| 401 | 1001 | `AUTH_INVALID_SIGNATURE` | Rebuild the signed payload: check the method, the signed path, `body_hash`, the timestamp in milliseconds, and base64url encoding without padding. |
| 403 | 1002 | `AUTH_PERMISSION_DENIED` | Check that your key has a Payments scope and that your source IP is allowed for the key. |
| 404 | 2000 | `ACCOUNT_NOT_FOUND` | The account does not exist or is not available to your API key. Check the account number. |
| 400 | 3000 | `REQUEST_INVALID` | The request structure is invalid. Fix it and send the request again. |
| 422 | 3001 | `REQUEST_INVALID_PARAMETERS` | The account number did not pass validation. Send it as a string, exactly as shown in your Personal Area. |

For all error codes, see [Troubleshooting Your API Requests](https://www.exness-api.com/payments/guides/troubleshooting).

## Related pages

[Request signing](https://www.exness-api.com/authentication/request-signing) · [Read an account balance](https://www.exness-api.com/payments/guides/account-balance) · [Code Examples](https://www.exness-api.com/payments/guides/code-examples)
