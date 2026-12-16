---
title: "Transfer EXD to clients"
source: "https://www.exness-api.com/reference/partnership/transfer-exd-to-clients"
retrieved: "2026-12-16"
---

# Transfer EXD to clients

```
POST /v1/partnership/exd/transfers/clients
```

Transfer EXD from your partner wallet to one or more eligible referred clients. The `amount` applies to each recipient.

Required scopes:

- write: `partnership.all`.

Business rules:

- EXD transfers must be enabled for your partner account.
- Use the authenticated partner's UID. You can get it from the `uid` field returned by `GET /v1/partnership/partner/summary`.
- Provide 1 to 100 distinct client UIDs. Every client must be referred by you and eligible to receive EXD.
- The amount must be greater than zero and have at most two decimal places. The total is `amount` multiplied by the number of recipients. Your available EXD balance must cover the total after accounting for unfinished transfers.
- Sign the request as usual for the Partnership API. The request body does not require a separate verification token.

Rate limits:

- This operation has a dedicated rate limit of 20 requests per minute per API key. Honor `Retry-After` when returned.

Consistency and recovery notes:

- A successful response returns the operation and its current status. `PENDING` means processing is still in progress. `SUCCESS` means all transfers succeeded, `PARTIAL_SUCCESS` means some succeeded, and `ERROR` means all failed.
- Generate a new `operation_uid` for each new transfer. If the outcome is unknown after a timeout or connection failure, retry with the same body and a fresh signature. The same partner and `operation_uid` identify the existing operation, whose current status can differ from the original response.

Possible errors:

- `InvalidOperationError` (400): Check that the partner UID matches your account, the recipients are eligible referred clients, and the operation UID was generated for this transfer.
- `NotEnoughFundsError` (400): Check your available EXD balance, including transfers still in progress.
- `PermissionDenied` (403): Check whether EXD transfers are enabled for your partner account.
- `ValidationError` (422): Correct the invalid request fields using `details`.

## Request

## Responses

#### 200

The transfer operation and its current status.

#### 400

Invalid request, invalid transfer, or insufficient EXD balance.

#### 401

Authentication failed. Authentication processing errors use numeric codes; a Partnership operation authentication error uses a string code.

#### 403

Operation is not permitted for the authenticated API key, partner, or operation scope.

#### 422

One or more request fields are invalid.

#### 429

Rate limit exceeded.

**Response Headers**

**Retry-After**

Seconds to wait before retrying when the API provides a throttle wait time.

#### 500

The API or a service required by the operation could not complete the request.

#### 502

The API could not complete the request to the Partnership service.

#### 503

A required service is temporarily unavailable or the request deadline was exceeded.
