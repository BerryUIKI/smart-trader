---
title: "Set execution type"
source: "https://www.exness-api.com/reference/account/patch-account-execution-type"
retrieved: "2026-12-16"
---

# Set execution type

```
PATCH /v1/accounts/:account_id/execution_type
```

Sets the execution type of a trading account.

Use the host from the DNS widget

Send this request to the **host shown in the DNS widget** in Key Management,
**not** to the account Access Point.

Requires the **Trading Full Access** scope. `account_id` must be a trading account that the
API key is allowed to access.

A `200` response means the setting is applied. The platform does not retry failed requests.
For a `4xx` error, fix the cause first. After a timeout, a `5xx` or a `503` response, you can
repeat the same request: it is safe. The last accepted request wins: do not repeat an
outdated value after you have sent a newer one.

`EXN-IDEMPOTENCY-KEY` is required for signing. The operation is synchronous, does not
deduplicate requests by this key and does not return `operation_id`.

For rejected updates, see [Accounts Troubleshooting](https://www.exness-api.com/accounts/guides/troubleshooting).
The account must not have a migration in progress.

Allowed values: `INSTANT` or `MARKET`. Values are uppercase and case-sensitive.
The operation is available only for accounts of the Pro type.

The operation is not available for archived accounts.

## Request

## Responses

#### 200

OK. The response body is an empty JSON object.

#### 400

Check the account number, signing headers and JSON body. The signed method and body hash
must match the request you send. Provide a supported execution type and verify that
the account is eligible for the change.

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

#### 404

`NOT_FOUND` means the account was not found. Check the trading account number in the request path.

#### 429

The request limit was reached. The response may contain `1003 AUTH_RATE_LIMIT` or a different error body.
If present, wait the number of seconds in the `Retry-After` header or until the timestamp in the
`retry_after` field before retrying.

**Response Headers**

**Retry-After**

Number of seconds to wait before retrying.

#### 500

Internal server error. The response can have a numeric or string `code`.

#### 502

The account update could not be confirmed.

#### 503

Service temporarily unavailable.
