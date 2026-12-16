---
title: "Accounts Troubleshooting"
source: "https://www.exness-api.com/accounts/guides/troubleshooting"
retrieved: "2026-12-16"
---

# Accounts Troubleshooting

Use this guide for the desired-leverage and execution-type PATCH requests sent to the DNS widget host. A successful request returns HTTP `200` with `{}`. For a deposit, follow [Trial Account Deposits → Errors and retries](https://www.exness-api.com/accounts/guides/trial-deposits#errors-and-retries).

## Rejected requests

Start with the HTTP status. Errors from the API gateway include a numeric `code` and an `error_message`. An account update rejected during processing can return a string `code` and a `message`.

| Response | What to check |
| --- | --- |
| `400` | Check the account number, required signing headers, HTTP method and hash of the transmitted body. For a rejected setting, check [account eligibility](https://www.exness-api.com/accounts/guides/account-settings#before-you-start) and the [field name and accepted values](https://www.exness-api.com/accounts/guides/account-settings#choose-the-setting). A validation failure can return `code: "VALIDATION_FAILED"`. |
| `400 REQUEST_INVALID_PARAMETERS` | If the description says `api_key mismatch`, sign the request again with the same API key identifier in `EXN-API-KEY` and in the `api_key` field of `EXN-DATA`. |
| `401 AUTH_INVALID_API_KEY` | Verify that the key is active, has access to the account in the request path and allows the source IP. Check that the request includes the API key identifier and authentication headers. |
| `401 AUTH_INVALID_SIGNATURE` | Verify that the signed path exactly matches the path sent. Check the private key and timestamp. Sign the payload bytes with Ed25519 and use unpadded base64url for the payload and signature. See the [signed PATCH example](https://www.exness-api.com/accounts/guides/account-settings#send-your-first-request). |
| `403 AUTH_PERMISSION_DENIED` | Check that the key has Trading Full Access. If your profile has restricted API access, contact Support. |
| `404` | Verify the trading account number in the request path. A missing account can return `code: "NOT_FOUND"`. |
| `429` | Pause requests to the affected endpoint. The `Retry-After` header gives the number of seconds to wait. In a `1003 AUTH_RATE_LIMIT` response, `retry_after` gives the UTC time when you can retry. Other `429` responses may have a different body. |

Correct other `4xx` failures before repeating the request.

## Standard error codes

The standard error response contains a numeric `code` and an `error_message`. An optional `description` gives more detail.

| `code` | `error_message` |
| --- | --- |
| `1` | `SYSTEM_BAD_GATEWAY` |
| `2` | `SYSTEM_TEMPORARY_UNAVAILABLE` |
| `3` | `SYSTEM_INTERNAL_ERROR` |
| `1000` | `AUTH_INVALID_API_KEY` |
| `1001` | `AUTH_INVALID_SIGNATURE` |
| `1002` | `AUTH_PERMISSION_DENIED` |
| `1003` | `AUTH_RATE_LIMIT` |
| `3001` | `REQUEST_INVALID_PARAMETERS` |

For a failed deposit, see [Trial Account Deposits → Errors and retries](https://www.exness-api.com/accounts/guides/trial-deposits#errors-and-retries).

## Timeout or server error

For HTTP `500`, the response contains either numeric `code: 3` with `error_message: "SYSTEM_INTERNAL_ERROR"` or string `code: "INTERNAL_ERROR"` with a `message`. HTTP `502` returns `code: 1` with `error_message: "SYSTEM_BAD_GATEWAY"`.

After a timeout, a lost response or a `5xx`, the update may already have taken effect. The platform does not retry failed requests. If the same value is still intended, you can send the same update again with a fresh timestamp and signature. If you have since requested a newer value, skip the older update. The last accepted request wins.

The two settings operations apply the update synchronously. They require `EXN-IDEMPOTENCY-KEY` for signing and do not deduplicate updates by that key or return an `operation_id` to poll.
