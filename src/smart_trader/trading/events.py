"""Server Events WebSocket feed for trading state, transactions and account state.

The stream has no replay or resume: after every reconnect the feed resubscribes and the
server sends a fresh `trading_state_snapshot`, which the local `TradingState` treats as
the new baseline. Transaction events are matched to operations by `client_request_id`
and `operation_id`.
"""
from __future__ import annotations

import json
import threading
import time

from ..exness.signing import build_signed_headers
from ..exness.ticks import WS_SUBPROTOCOL, ws_url
from ..exness.transport import USER_AGENT
from .state import TradingState

DEFAULT_SUBSCRIPTIONS = ("transactions", "account_state")


def _default_connect():
    from websockets.sync.client import connect
    return connect


class EventsFeed(threading.Thread):
    """Background thread that keeps the Server Events WebSocket subscribed and reconnects with backoff."""

    def __init__(self, access_point: str, path: str, *, api_key: str, private_key,
                 state: TradingState, user_agent: str = USER_AGENT,
                 reconnect_base: float = 1.0, reconnect_max: float = 30.0,
                 recv_timeout: float = 0.5, connect=None,
                 subscriptions=DEFAULT_SUBSCRIPTIONS):
        super().__init__(name="events-feed", daemon=True)
        self.access_point = access_point
        self.path = path
        self.api_key = api_key
        self.private_key = private_key
        self.state = state
        self.user_agent = user_agent
        self.reconnect_base = reconnect_base
        self.reconnect_max = reconnect_max
        self.recv_timeout = recv_timeout
        self.subscriptions = tuple(subscriptions)
        self._connect = connect
        self._stop_event = threading.Event()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=timeout)

    def run(self) -> None:
        backoff = self.reconnect_base
        while not self._stop_event.is_set():
            connected_once = False
            try:
                connected_once = self._connect_once()
            except Exception as error:  # noqa: BLE001 - the feed must survive network errors
                self.state.set_feed(connected=False, last_error=f"{type(error).__name__}: {error}")
            finally:
                self.state.set_feed(connected=False)
            if self._stop_event.is_set():
                break
            self.state.bump_reconnects()
            delay = self.reconnect_base if connected_once else backoff
            if self._stop_event.wait(delay):
                break
            backoff = self.reconnect_base if connected_once else min(backoff * 2, self.reconnect_max)

    def _connect_once(self) -> bool:
        connect = self._connect or _default_connect()
        uri = ws_url(self.access_point, self.path)
        headers = build_signed_headers(self.api_key, self.private_key, "GET", self.path)
        with connect(uri, additional_headers=headers, subprotocols=[WS_SUBPROTOCOL],
                     user_agent_header=self.user_agent, open_timeout=10, close_timeout=3,
                     max_size=2 ** 20) as connection:
            self.state.set_feed(connected=True, last_error=None)
            stamp = int(time.time())
            for index, event in enumerate(self.subscriptions):
                connection.send(json.dumps({
                    "id": f"smarttrader-events-{stamp}-{index}",
                    "subscribe": {"event": event},
                }))
            while not self._stop_event.is_set():
                try:
                    raw = connection.recv(timeout=self.recv_timeout)
                except TimeoutError:
                    continue
                text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw
                try:
                    message = json.loads(text)
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                event_type = message.get("event_type")
                if event_type == "trading_state_snapshot":
                    payload = message.get("payload")
                    self.state.apply_snapshot(
                        payload if isinstance(payload, dict) else {},
                        event_time=message.get("event_time"),
                    )
                elif event_type == "transaction_event":
                    self.state.apply_transaction(message)
                elif event_type == "account_state_event":
                    self.state.apply_account_state_event(message)
                elif message.get("error_message"):
                    self.state.set_feed(last_error=str(message.get("error_message")))
                    break
        return True
