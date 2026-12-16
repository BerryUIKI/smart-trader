---
title: "Account Settings"
source: "https://www.exness-api.com/accounts/guides/account-settings"
retrieved: "2026-12-16"
---

# Account Settings

Use these operations to change desired leverage or execution type. Send them to the **API host shown in the DNS widget in Key Management**, not to the account Access Point.

## Before you start

- Set up your [API key and signing key](https://www.exness-api.com/authentication/api-key-and-host-setup).
- Have a validated helper that generates the signed headers, including `EXN-DATA` and `EXN-SIGN`, as described in [Request signing](https://www.exness-api.com/authentication/request-signing).
- Select **Trading Full Access** and grant the API key access to the trading account.
- Use an account that is not archived and has no migration in progress.
- For execution type, use a Pro account whose account configuration supports switching execution type for its currency.

## Choose the setting

| Setting | Method and path | JSON body | Accepted format |
| --- | --- | --- | --- |
| Desired leverage | `PATCH /v1/accounts/{account_id}/leverage_desired` | `{"leverage_desired":500}` | Whole number from `1` to `2100000000`. |
| Execution type | `PATCH /v1/accounts/{account_id}/execution_type` | `{"execution_type":"MARKET"}` | `INSTANT` or `MARKET`, uppercase and case-sensitive. |

The leverage range specifies the request format. The leverage available to a particular account also depends on the limits applicable to that client and account type.

For an API key, the default rate limit is one request per 10 seconds for each operation. Changing desired leverage and changing execution type have separate limits.

See [Set desired leverage](https://www.exness-api.com/reference/account/patch-account-leverage-desired) and [Set execution type](https://www.exness-api.com/reference/account/patch-account-execution-type) in the API Reference.

## Send Your First Request

These pseudo-code examples set desired leverage to `500`. Use the HTTPS origin from the DNS widget as the base URL and replace `123456` with your trading account number. Pass a fresh UUID as the idempotency key. Sign and send the same body bytes.

#### JavaScript

```javascript
const path = "/v1/accounts/123456/leverage_desired";
const body = '{"leverage_desired":500}';
const headers = new Headers(await signRequest({ method: "PATCH", path, body, idempotencyKey: crypto.randomUUID() }));
headers.set("Content-Type", "application/json");

const response = await fetch(apiHost + path, {
  method: "PATCH", headers, body, redirect: "error",
});
```

#### Python

```python
path = "/v1/accounts/123456/leverage_desired"
body = b'{"leverage_desired":500}'
headers = sign_request(method="PATCH", path=path, body=body, idempotency_key=str(uuid.uuid4()))
headers["Content-Type"] = "application/json"

response = requests.patch(api_host + path, headers=headers, data=body, allow_redirects=False, timeout=15)
```

#### Go

```go
path := "/v1/accounts/123456/leverage_desired"
body := []byte(`{"leverage_desired":500}`)
headers := signRequest("PATCH", path, body, requestID) // requestID is a fresh UUID.

req, err := http.NewRequest("PATCH", apiHost+path, bytes.NewReader(body))
if err != nil {
    return err
}
req.Header = headers
req.Header.Set("Content-Type", "application/json")
resp, err := client.Do(req) // Use an HTTP client with redirects disabled.
if err != nil {
    return err
}
defer resp.Body.Close()
```

### Example response

For either setting, HTTP `200 OK` confirms that the update has been applied. The response body is an empty JSON object.

```json
{}
```

### Change execution type

Use `/v1/accounts/123456/execution_type` as the path and `{"execution_type":"MARKET"}` as the body, substituting your account number. Choose `MARKET` or `INSTANT` for an eligible account. Call the signing helper with the new path, body and a fresh idempotency key, then send the PATCH as above.

## Errors and retries

See [Accounts Troubleshooting](https://www.exness-api.com/accounts/guides/troubleshooting) for rejected requests and updates with an unknown outcome.
