---
title: "Get account balance"
source: "https://www.exness-api.com/reference/payments/get-account-balance"
retrieved: "2026-12-16"
---

# Get account balance

```
GET /v1/accounts/:account_id/balance
```

Returns the balance of one of the accounts available to your API key:
the amount available for transfers from this account.

The signed `EXN-IDEMPOTENCY-KEY` header is required with an empty value
for this GET request.

## Request

## Responses

#### 200

Account balance available for transfers.

#### 400

Request is malformed.

#### 401

Authentication failed.

#### 403

The API key is not allowed to perform this operation (scope or source IP).

#### 404

The account does not exist or is not available to your API key.

#### 422

Request parameters did not pass validation.

#### 429

Public API endpoint quota exceeded.

#### 500

Unexpected internal error.

#### 503

Service temporarily unavailable.
