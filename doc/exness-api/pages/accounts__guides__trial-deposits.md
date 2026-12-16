---
title: "Trial Account Deposits"
source: "https://www.exness-api.com/accounts/guides/trial-deposits"
retrieved: "2026-12-16"
---

# Trial Account Deposits

Use [`POST /v1/accounts/{account_id}/deposit`](https://www.exness-api.com/reference/account/deposit-trial-account) to fund your own trial trading account in its account currency.

## Before you start

- Create an API key with **Trading Full Access** and select the trial account in [Key Management](https://www.exness-api.com/authentication/api-key-and-host-setup). Copy the HTTPS host from the DNS widget.
- Use your [signing helper](https://www.exness-api.com/authentication/request-signing) to generate the headers. Generate and save one idempotency key for this deposit, such as a UUID. Use a new key for each separate deposit.
- Supply `amount` as a positive decimal **string**, for example `"100.25"`. You can use up to 19 digits in total, including leading zeroes, and up to four digits after the decimal point. The account determines the currency.

## Example request

Replace `123456` with your account number. The examples use the DNS widget host and the idempotency key you saved for this deposit. Pass the same body bytes to the signer and the HTTP client.

#### JavaScript

```javascript
const path = "/v1/accounts/123456/deposit";
const body = '{"amount":"100.25"}';
const headers = new Headers(await signRequest({ method: "POST", path, body, idempotencyKey: depositKey }));
headers.set("Content-Type", "application/json");

const response = await fetch(apiHost + path, { method: "POST", headers, body, redirect: "error" });
```

#### Python

```python
path = "/v1/accounts/123456/deposit"
body = b'{"amount":"100.25"}'
headers = sign_request(method="POST", path=path, body=body, idempotency_key=deposit_key)
headers["Content-Type"] = "application/json"

response = requests.post(api_host + path, headers=headers, data=body, allow_redirects=False, timeout=15)
```

#### Go

```go
path := "/v1/accounts/123456/deposit"
body := []byte(`{"amount":"100.25"}`)
headers := signRequest("POST", path, body, depositKey)

req, err := http.NewRequest("POST", apiHost+path, bytes.NewReader(body))
if err != nil {
    return err
}
req.Header = headers
req.Header.Set("Content-Type", "application/json")
resp, err := client.Do(req) // Use a client with redirects disabled.
if err != nil {
    return err
}
defer resp.Body.Close()
```

## Example response

HTTP `202 Accepted` means the deposit was accepted for processing. The balance may update later.

```json
{}
```

## Errors and retries

| Result | What to do |
| --- | --- |
| `400` | Check the amount and idempotency key, and verify that you own the account and it is a trial account. Read the error description for the reason. |
| `401` or `403` | Verify the signature, API key, Trading Full Access scope and account grant. |
| `429` | The default deposit limit is one request per 10 seconds per API key. Wait for the interval in `Retry-After` before retrying. |
| Timeout, lost response or `503` | The deposit may already have been accepted. Retry with the **same account, body and idempotency key**. Generate a fresh timestamp and signature for the retry. A new key starts a separate deposit. |
