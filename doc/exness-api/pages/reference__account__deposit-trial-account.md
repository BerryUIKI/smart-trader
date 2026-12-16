---
title: "Deposit to a trial account"
source: "https://www.exness-api.com/reference/account/deposit-trial-account"
retrieved: "2026-12-16"
---

# Deposit to a trial account

```
POST /v1/accounts/:account_id/deposit
```

Send a signed POST to the HTTPS host from the DNS widget in Key Management.
The API key needs Trading Full Access and a grant for the trial account. The account
must belong to the caller. The deposit uses the account currency.

A `202` response means the request was accepted for processing. Crediting is asynchronous.
Choose a new `EXN-IDEMPOTENCY-KEY` for each separate deposit. After a timeout or
`503`, repeat the original request with the same account, amount and key and a fresh
timestamp and signature. See [Trial Account Deposits](https://www.exness-api.com/accounts/guides/trial-deposits).

## Request

## Responses

#### 202

Deposit accepted for asynchronous processing.

#### 400

Invalid request, invalid amount, inaccessible account, non-trial account or rejected deposit.

#### 401

Authentication failed.

Possible errors include:

- `AUTH_INVALID_API_KEY`: the API key does not exist, is revoked or expired, the account is
  not available to the API key, the request comes from an IP address that the API key does not
  allow, or the request has no authentication headers
- `AUTH_INVALID_SIGNATURE`: the signature is invalid, the timestamp is outside the allowed
  window, or the signed path differs from the transmitted path

#### 403

The API key is not allowed to perform this operation.

#### 429

Deposit rate limit reached. The default limit is one request per 10 seconds per API key.

**Response Headers**

**Retry-After**

Seconds to wait before retrying.

#### 500

Internal Server Error.

The `description` ends with the hint to retry later or contact Support.

#### 503

Service temporarily unavailable. The deposit may already have been accepted. Retry the original request with the same idempotency key.
