import urllib.parse
from datetime import datetime, timezone

from smart_trader.trading.history import HistoryService, TradingHistoryStore

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc).timestamp()

LIMITS_RESPONSE = {
    "limits": {
        "rest": {
            "methods": [
                {"api_operation_id": "getDealsHistory", "limits": {"history_range_days": 30, "history_age_days": 30}},
                {"api_operation_id": "getOrdersHistory", "limits": {"history_range_days": 30, "history_age_days": 30}},
            ]
        }
    }
}


def deal_item(deal_id: str, event_time: str, **deal) -> dict:
    payload = {"deal_id": deal_id, "type": "open", "instrument": "EURUSD", "volume": "0.01",
               "price": "1.1", "direction": "buy", "create_time": event_time}
    payload.update(deal)
    return {"event_time": event_time, "deal": payload}


def order_item(order_id: str, event_time: str, **order) -> dict:
    payload = {"order_id": order_id, "order_type": "limit", "state": "filled", "instrument": "EURUSD",
               "create_time": event_time}
    payload.update(order)
    return {"event_time": event_time, "order": payload}


def test_store_saves_lists_orders_and_dedupes(tmp_path):
    store = TradingHistoryStore(tmp_path / "history.sqlite")
    items = [
        deal_item("1", "2026-12-20T10:00:00Z"),
        deal_item("2", "2026-12-21T10:00:00Z", type="close", profit={"amount": "5.5", "currency": "USD"}),
    ]
    assert store.save_deals(items, now=NOW) == 2
    deals = store.list_deals(10)
    assert [item["deal"]["deal_id"] for item in deals] == ["2", "1"]
    assert deals[0]["deal"]["profit"] == {"amount": "5.5", "currency": "USD"}
    assert store.max_event_ts("deals") == datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc).timestamp()

    # Upsert keeps a single row per id and updates its payload.
    assert store.save_deals([deal_item("1", "2026-12-20T10:00:00Z", volume="0.02")]) == 1
    assert len(store.list_deals(10)) == 2
    assert store.list_deals(10)[1]["deal"]["volume"] == "0.02"
    assert store.list_deals(1)[0]["deal"]["deal_id"] == "2"

    assert store.save_orders([order_item("10", "2026-12-19T09:00:00Z"), {"event_time": "x"}]) == 1
    orders = store.list_orders(10)
    assert orders[0]["order"]["order_id"] == "10"
    assert store.max_event_ts("orders") == datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc).timestamp()

    assert store.save_deals([{"event_time": "x"}, {"deal": {}}]) == 0
    assert store.save_orders([{"event_time": "x"}]) == 0


class FakeHistorySession:
    def __init__(self, responder, limits=None):
        self.calls = []
        self.responder = responder
        self.limits = LIMITS_RESPONSE if limits is None else limits

    def get_json(self, path_with_query):
        self.calls.append(path_with_query)
        if "/limits" in path_with_query:
            return self.limits
        return self.responder(path_with_query)


def parse_query(path: str) -> dict:
    return {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).items()}


def test_history_pagination_uses_cursor_for_next_page(tmp_path):
    calls = []

    def responder(path):
        calls.append(path)
        if "cursor=" in path:
            return {"items": [deal_item("2", "2026-12-21T10:00:00Z")], "has_more": False}
        return {
            "items": [deal_item("1", "2026-12-20T10:00:00Z")],
            "has_more": True, "next_cursor": "opaque-token",
        }

    session = FakeHistorySession(responder)
    store = TradingHistoryStore(tmp_path / "history.sqlite")
    service = HistoryService(session, "123456", store, request_interval=0.0)
    result = service.refresh_deals(days=7, incremental=False, now=NOW)
    assert result == {
        "fetched": 2, "saved": 2, "pages": 2, "windows": 1,
        "from": "2026-12-15T12:00:00Z", "to": "2026-12-22T12:00:00Z",
    }
    assert len(calls) == 2
    first = parse_query(calls[0])
    assert urllib.parse.urlsplit(calls[0]).path == "/v1/history/accounts/123456/deals"
    assert first == {"from": "2026-12-15T12:00:00Z", "to": "2026-12-22T12:00:00Z", "limit": "200"}
    second = parse_query(calls[1])
    assert second == {"cursor": "opaque-token", "limit": "200"}
    assert [item["deal"]["deal_id"] for item in service.list_deals(10)] == ["2", "1"]
    # /limits is fetched once and reused by later refreshes.
    limits_calls = [path for path in session.calls if "/limits" in path]
    assert len(limits_calls) == 1


def test_refresh_orders_and_window_chunking(tmp_path):
    def responder(path):
        return {"items": [], "has_more": False}

    limits = {
        "limits": {
            "rest": {
                "methods": [
                    {"api_operation_id": "getDealsHistory", "limits": {"history_range_days": 10, "history_age_days": 30}},
                    {"api_operation_id": "getOrdersHistory", "limits": {"history_range_days": 10, "history_age_days": 30}},
                ]
            }
        }
    }
    session = FakeHistorySession(responder, limits=limits)
    store = TradingHistoryStore(tmp_path / "history.sqlite")
    service = HistoryService(session, "123456", store, request_interval=0.0)
    result = service.refresh_deals(days=25, incremental=False, now=NOW)
    assert result["windows"] == 3
    deal_calls = [path for path in session.calls if "/deals?" in path]
    assert len(deal_calls) == 3
    windows = [(parse_query(path)["from"], parse_query(path)["to"]) for path in deal_calls]
    assert windows == [
        ("2026-11-27T12:00:00Z", "2026-12-07T12:00:00Z"),
        ("2026-12-07T12:00:00Z", "2026-12-17T12:00:00Z"),
        ("2026-12-17T12:00:00Z", "2026-12-22T12:00:00Z"),
    ]

    session.responder = lambda path: {
        "items": [order_item("10", "2026-12-21T09:00:00Z")], "has_more": False,
    }
    orders = service.refresh_orders(days=7, incremental=False, now=NOW)
    assert orders["fetched"] == 1 and orders["saved"] == 1
    assert service.list_orders(10)[0]["order"]["order_id"] == "10"


def test_incremental_refresh_starts_near_last_event(tmp_path):
    store = TradingHistoryStore(tmp_path / "history.sqlite")
    last_event = NOW - 3600
    store.save_deals([deal_item("1", "2026-12-22T11:00:00Z")])
    session = FakeHistorySession(lambda path: {"items": [], "has_more": False})
    service = HistoryService(session, "123456", store, request_interval=0.0)
    service.refresh_deals(days=7, incremental=True, now=NOW)
    deal_call = next(path for path in session.calls if "/deals?" in path)
    query = parse_query(deal_call)
    assert query["from"] == datetime.fromtimestamp(last_event - 300, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert query["to"] == "2026-12-22T12:00:00Z"


def test_refresh_limits_age_clamps_requested_days(tmp_path):
    store = TradingHistoryStore(tmp_path / "history.sqlite")
    session = FakeHistorySession(lambda path: {"items": [], "has_more": False})
    service = HistoryService(session, "123456", store, request_interval=0.0)
    # Asking for 90 days is clamped to the 30-day history age from /limits.
    result = service.refresh_deals(days=90, incremental=False, now=NOW)
    deal_call = next(path for path in session.calls if "/deals?" in path)
    assert parse_query(deal_call)["from"] == "2026-11-22T12:00:00Z"
    assert result["windows"] == 1
