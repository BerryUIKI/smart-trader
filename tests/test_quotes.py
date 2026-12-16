import json
import threading
import time

import pytest
from websockets.sync.server import serve

from smart_trader.data.quotes import QuoteStore, TicksFeed
from smart_trader.exness.signing import TEST_VECTOR, load_signing_key


def make_feed(port: int, store: QuoteStore, instruments: list[str]) -> TicksFeed:
    return TicksFeed(
        f"http://127.0.0.1:{port}", "/v1/server-events/accounts/123456/ws/ticks",
        api_key="k", private_key=load_signing_key(TEST_VECTOR["private_key_hex"]),
        instruments=instruments, store=store, reconnect_base=0.05, reconnect_max=0.1,
    )


def wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_quote_store_update_and_snapshot():
    store = QuoteStore()
    assert store.update_tick({"instrument": "EURUSD", "bid": 1.1, "ask": 1.1002, "timestamp": "t1"}) is True
    assert store.update_tick({"instrument": "EURUSD", "bid": 1.1}) is False
    assert store.update_tick({"bid": 1.1, "ask": 1.2}) is False

    snap = store.snapshot()
    quote = snap["quotes"]["EURUSD"]
    assert quote["bid"] == 1.1 and quote["ask"] == 1.1002
    assert quote["spread"] == pytest.approx(0.0002)
    assert quote["timestamp"] == "t1"
    assert snap["feed"]["last_tick_at"] == quote["received_at"]
    assert snap["feed"]["connected"] is False

    store.set_feed(connected=True)
    store.bump_reconnects()
    snap = store.snapshot()
    assert snap["feed"]["connected"] is True
    assert snap["feed"]["reconnects"] == 1


def test_ticks_feed_subscribes_and_updates_quotes():
    received = []
    subscribed = threading.Event()

    def handler(connection):
        assert connection.subprotocol == "exness-ws-protocol"
        message = json.loads(connection.recv(timeout=5))
        received.append(message)
        subscribed.set()
        connection.send(json.dumps({"id": message.get("id"), "code": 200}))
        connection.send(json.dumps({
            "instrument": "EURUSD", "bid": 1.1010, "ask": 1.1012, "timestamp": "2026-12-16T09:00:00Z",
        }))
        connection.send(json.dumps({
            "instrument": "XAUUSD", "bid": 2650.5, "ask": 2650.9, "timestamp": "2026-12-16T09:00:01Z",
        }))
        try:
            connection.recv(timeout=10)  # keep the connection open until the client stops
        except Exception:
            pass

    server = serve(handler, "127.0.0.1", 0, subprotocols=["exness-ws-protocol"])
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    store = QuoteStore()
    feed = make_feed(port, store, ["EURUSD", "XAUUSD"])
    feed.start()
    try:
        assert subscribed.wait(5), "feed never subscribed"
        assert wait_until(lambda: len(store.snapshot()["quotes"]) == 2)
        snap = store.snapshot()
        assert snap["quotes"]["EURUSD"]["bid"] == 1.1010
        assert snap["quotes"]["XAUUSD"]["ask"] == 2650.9
        assert snap["feed"]["connected"] is True
        assert snap["feed"]["instruments"] == ["EURUSD", "XAUUSD"]
    finally:
        feed.stop()
        server.shutdown()
        thread.join(timeout=5)

    subscription = received[0]["subscribe"]
    assert subscription["event"] == "ticks"
    assert subscription["instruments"] == ["EURUSD", "XAUUSD"]
    assert subscription["send-last-ticks-on-subscribe"] is True


def test_ticks_feed_reconnects_after_disconnect():
    hits: list[int] = []

    def handler(connection):
        index = len(hits)
        hits.append(index)
        json.loads(connection.recv(timeout=5))
        connection.send(json.dumps({
            "instrument": "EURUSD", "bid": 1.10 + index * 0.01, "ask": 1.11 + index * 0.01, "timestamp": "t",
        }))
        # Returning closes the connection, which should trigger a reconnect.

    server = serve(handler, "127.0.0.1", 0, subprotocols=["exness-ws-protocol"])
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    store = QuoteStore()
    feed = make_feed(port, store, ["EURUSD"])
    feed.start()
    try:
        assert wait_until(lambda: len(hits) >= 2)
        assert wait_until(lambda: store.snapshot()["quotes"].get("EURUSD", {}).get("bid") == 1.11)
        assert store.snapshot()["feed"]["reconnects"] >= 1
    finally:
        feed.stop()
        server.shutdown()
        thread.join(timeout=5)
