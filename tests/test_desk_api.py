from fastapi.testclient import TestClient

from smart_trader.desk.app import create_app
from smart_trader.exness.errors import ApiError, ConfigError


class FakeConfig:
    account_id = "123456"


class FakeService:
    def __init__(self):
        self.config = FakeConfig()
        self.started = 0
        self.stopped = 0
        self.error = None
        self.account_payload = {
            "account": {
                "account_id": "123456", "account_type": "Standard", "is_demo": True,
                "currency": "USD", "leverage": "2000",
            },
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0", "leverage": "2000"},
            "derived": {"free_margin": "3000", "margin_level": None},
            "orders": [],
            "positions": [],
            "fetched_at": 1.0,
            "stale": False,
        }

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def quotes_snapshot(self):
        return {
            "quotes": {"EURUSD": {"instrument": "EURUSD", "bid": 1.1, "ask": 1.1002, "spread": 0.0002}},
            "feed": {"connected": True, "last_error": None, "reconnects": 0, "instruments": ["EURUSD"]},
            "watchlist": ["EURUSD"],
        }

    def account_summary(self):
        if self.error is not None:
            raise self.error
        return self.account_payload

    def instruments_payload(self):
        return {
            "instruments": ["EURUSD", "XAUUSD"],
            "watchlist": ["EURUSD"],
            "conditions": {"EURUSD": {"point_digits": 5}},
        }

    def candles_payload(self, instrument, timeframe="H1", bars=None):
        if timeframe not in ("H1", "H4", "D1"):
            raise ConfigError(f"Unsupported timeframe: {timeframe!r}")
        return {
            "instrument": instrument.upper(),
            "timeframe": timeframe,
            "candles": [{"t": 1, "o": 1.0, "h": 1.1, "l": 0.9, "c": 1.05, "v": None}],
        }


def test_index_and_static_assets_served():
    app = create_app(FakeService())
    with TestClient(app) as client:
        index = client.get("/")
        assert index.status_code == 200
        assert "SmartTrader" in index.text
        assert "Insights" in index.text
        script = client.get("/static/app.js")
        assert script.status_code == 200 and "connectQuotes" in script.text
        assert "renderIntel" in script.text and "refreshIntel" in script.text
        styles = client.get("/static/styles.css")
        assert styles.status_code == 200 and ".topbar" in styles.text
        vendor = client.get("/static/vendor/lightweight-charts.standalone.production.js")
        assert vendor.status_code == 200 and len(vendor.content) > 100_000


def test_health_and_quotes_and_lifecycle():
    service = FakeService()
    app = create_app(service)
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["account_id"] == "123456"
        assert health["watchlist"] == ["EURUSD"]
        assert health["feed"]["connected"] is True
        quotes = client.get("/api/quotes").json()
        assert quotes["quotes"]["EURUSD"]["bid"] == 1.1
    assert service.started == 1
    assert service.stopped == 1


def test_account_endpoint_returns_summary_and_handles_errors():
    service = FakeService()
    app = create_app(service)
    with TestClient(app) as client:
        ok = client.get("/api/account")
        assert ok.status_code == 200
        assert ok.json()["account"]["account_id"] == "123456"
        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        bad = client.get("/api/account")
        assert bad.status_code == 502
        assert "HTTP 503" in bad.json()["error"]


def test_instruments_endpoint():
    app = create_app(FakeService())
    with TestClient(app) as client:
        body = client.get("/api/instruments").json()
        assert body["instruments"] == ["EURUSD", "XAUUSD"]
        assert body["conditions"]["EURUSD"]["point_digits"] == 5


def test_candles_endpoint_validates_and_returns_data():
    app = create_app(FakeService())
    with TestClient(app) as client:
        response = client.get("/api/candles", params={"instrument": "eurusd", "timeframe": "H1", "bars": 5})
        assert response.status_code == 200
        body = response.json()
        assert body["instrument"] == "EURUSD"
        assert body["timeframe"] == "H1"
        assert body["candles"][0]["c"] == 1.05
        invalid = client.get("/api/candles", params={"instrument": "EURUSD", "timeframe": "M7"})
        assert invalid.status_code == 400
        assert "Unsupported timeframe" in invalid.json()["error"]
        missing = client.get("/api/candles")
        assert missing.status_code == 422


def test_quotes_websocket_pushes_snapshot():
    app = create_app(FakeService())
    with TestClient(app) as client:
        with client.websocket_connect("/ws/quotes") as websocket:
            message = websocket.receive_json()
            assert message["type"] == "quotes"
            assert message["quotes"]["EURUSD"]["bid"] == 1.1
            assert message["feed"]["connected"] is True
