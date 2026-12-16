---
title: "Subscribe To WebSocket Events"
source: "https://www.exness-api.com/trading/get-started/subscribe-to-websocket-events"
retrieved: "2026-12-16"
---

# Subscribe To WebSocket Events

Use the dedicated ticks WebSocket endpoint for live prices, and the server events endpoint for trading, account, instrument, and HMR events.

## Before you connect

1. 1

   Prepare your [API credentials](https://www.exness-api.com/authentication/api-key-and-host-setup).
2. 2

   [Resolve the account Access Point](https://www.exness-api.com/trading/get-started/access-point-host-discovery) through the DNS widget Gateway host. This is required before connecting. You can check the account connection with [your first REST request](https://www.exness-api.com/trading/get-started/send-first-request).
3. 3

   Choose the stream path below for that account. Follow [Request signing](https://www.exness-api.com/authentication/request-signing) to sign the WebSocket handshake as `GET`, not the subscription message as an HTTP `POST`.

Use the returned Access Point for this account's REST requests and WebSocket connections. Sign each REST request or WebSocket handshake using the exact path and query sent to the server.

For the handshake, follow the [User-Agent recommendation](https://www.exness-api.com/trading/get-started/send-first-request#user-agent).

## WebSocket endpoints

| Use case | WebSocket path | Subscription payload |
| --- | --- | --- |
| Live ticks | `/v1/server-events/accounts/{account_id}/ws/ticks` | `id` + `subscribe.event = ticks` + `subscribe.instruments` |
| Transactions | `/v1/server-events/accounts/{account_id}/ws/events` | `id` + `subscribe.event = transactions` |
| Account state | `/v1/server-events/accounts/{account_id}/ws/events` | `id` + `subscribe.event = account_state` |
| Instrument updates | `/v1/server-events/accounts/{account_id}/ws/events` | `id` + `subscribe.event = instruments` + optional `subscribe.instruments` |
| HMR updates | `/v1/server-events/accounts/{account_id}/ws/events` | `id` + `subscribe.event = hmr` + `subscribe.instruments` |

For WebSocket authentication, sign the WebSocket handshake as a `GET` request. The signed path inside `EXN-DATA` must exactly match the WebSocket connection path.

## Example: XAUUSD ticks subscription

Connect to the dedicated ticks path and then send this subscription message:

```json
{
  "id": "ticks-xauusd-1",
  "subscribe": {
    "event": "ticks",
    "instruments": ["XAUUSD"],
    "send-last-ticks-on-subscribe": true
  }
}
```

`send-last-ticks-on-subscribe` is optional and defaults to `false`. This example requests the latest available tick for each newly subscribed instrument. Acknowledgement does not guarantee an initial tick: fallback delivery follows the account's tick policy, and cache lookup may run in the background. See [Tick delivery](https://www.exness-api.com/trading/guides/runtime-semantics#tick-delivery).

## Example: transaction events

Use the server events path for trading transaction events:

```json
{
  "id": "subscribe-transactions-1",
  "subscribe": {
    "event": "transactions"
  }
}
```

```json
{
  "event_type": "transaction_event",
  "operation_id": "789",
  "status": "success",
  "client_request_id": "order-2026-06-22-0001"
}
```

## Reconnect and resubscribe

1. 1

   Reconnect with backoff.
2. 2

   Sign the new WebSocket handshake with the exact path you connect to.
3. 3

   Restart subscriptions.
4. 4

   Request or wait for a fresh snapshot where the stream supports snapshots.
5. 5

   Reconcile local state before continuing incremental processing.

Transaction events contain changed entities and must not be treated as a full account snapshot.

## Common errors

| Scenario | Client action |
| --- | --- |
| Authentication or signature failure | Sign the WebSocket handshake as GET and make sure `EXN-DATA.path` matches the WebSocket path. |
| `REQUEST_INVALID` / 3000 for ticks | Use `/ws/ticks`, the nested `id + subscribe` payload, and `instruments`. |
| Invalid instrument list | Check that each instrument is available for the account. |
| Rate limit | Back off and avoid reconnect loops. |
| Connection drop | Reconnect, resubscribe, and reconcile state. |
