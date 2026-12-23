from fastapi.testclient import TestClient

from smart_trader.desk.app import create_app
from smart_trader.exness.errors import ApiError, ConfigError
from smart_trader.risk.engine import RiskRejected


class FakeConfig:
    account_id = "123456"


class FakeTradingService:
    def __init__(self):
        self.config = FakeConfig()
        self.calls = []
        self.error = None
        self.state_payload = {
            "enabled": True,
            "positions": [{"position_id": "77", "instrument": "EURUSD", "state": "open"}],
            "orders": [],
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0"},
            "feed": {"connected": True, "snapshot_at": 1.0, "last_error": None},
            "operations": [],
            "version": 3,
            "updated_at": 2.0,
        }
        self.submission = {
            "client_request_id": "key-1", "operation_id": "9001", "status": "pending",
            "request_type": "open_position", "request": {}, "error_code": None,
            "error_message": None, "error_description": None,
            "created_at": 1.0, "updated_at": 1.0, "duplicate": False,
        }
        self.risk_payload = {
            "enabled": True,
            "kill_switch": {"active": False, "file": "data/KILL_SWITCH", "reason": None},
            "limits": {"require_stop_loss": True, "require_take_profit": True},
            "metrics": {"equity": "3000", "open_positions": 1},
            "decisions": [],
            "checked_at": 1.0,
        }
        self.history_payload = {
            "kind": "deals", "count": 1,
            "items": [{"event_time": "2026-12-22T10:00:00Z", "deal": {"deal_id": "501"}}],
        }
        self.reconcile_payload = {
            "reconciled_at": 1.0,
            "operations": {"checked": 0, "errors": []},
            "snapshot": {"ok": True, "positions": 1, "orders": 0},
            "history": {"ok": True, "deals": {"fetched": 1}, "orders": {"fetched": 0}},
        }
        self.runner_payload = {
            "enabled": False, "mode": "paper", "running": False, "interval_s": 15.0,
            "limits": {"risk_per_trade_pct": "0.5"},
            "strategies": [{"key": "EURUSD:H1:test/custom", "label": "test/custom"}],
            "paper": {"stats": {"equity": "3000"}}, "positions": [], "decisions": [],
            "decision_counts": {"total": 0, "approved": 0, "rejected": 0},
            "last_run_at": None, "last_error": None,
            "report_path": "data/runner_report.md", "checked_at": 1.0,
        }
        self.runner_run_payload = {
            "ran_at": 1.0, "mode": "paper", "evaluated": 0, "actions": [], "closed": [], "errors": [],
        }
        self.runner_report_payload = {
            "path": "data/runner_report.md",
            "markdown": "# SmartTrader Strategy Runner Report",
            "generated_at": 1.0,
        }
        self.intel_status_payload = {
            "enabled": True,
            "advisory_only": True,
            "llm": {"enabled": False, "available": False, "provider": "anthropic"},
            "reports": {"total": 0, "daily_brief": 0, "trade_review": 0},
            "models": [],
            "checked_at": 1.0,
        }
        self.intel_reports_payload = {
            "kind": None, "count": 1,
            "reports": [{"id": 1, "kind": "daily_brief", "mode": "deterministic",
                         "content_md": "# SmartTrader Daily Brief"}],
        }
        self.intel_brief_payload = {
            "id": 1, "kind": "daily_brief", "mode": "deterministic", "model": None,
            "llm_error": None, "content_md": "# SmartTrader Daily Brief",
            "suggestions": [], "context": {"day": "2026-12-23"}, "metrics": {},
        }
        self.intel_review_payload = {
            "id": 2, "kind": "trade_review", "mode": "deterministic", "model": None,
            "llm_error": None, "content_md": "# SmartTrader Trade Review",
            "suggestions": [], "context": {"kind": "trade_review"}, "metrics": {},
        }

    def start(self):
        pass

    def stop(self):
        pass

    def trading_state_payload(self):
        return dict(self.state_payload)

    def _result(self, name, args):
        self.calls.append((name, args))
        if self.error is not None:
            raise self.error
        return dict(self.submission)

    def trading_open_position(self, payload, idempotency_key=None):
        return self._result("open_position", (payload, idempotency_key))

    def trading_place_order(self, payload, idempotency_key=None):
        return self._result("place_order", (payload, idempotency_key))

    def trading_modify_order(self, order_id, payload, idempotency_key=None):
        return self._result("modify_order", (order_id, payload, idempotency_key))

    def trading_cancel_order(self, order_id, idempotency_key=None):
        return self._result("cancel_order", (order_id, idempotency_key))

    def trading_close_position(self, position_id, volume=None, price=None, deviation=None,
                               close_by_position_id=None, idempotency_key=None):
        return self._result("close_position", (
            position_id, volume, price, deviation, close_by_position_id, idempotency_key,
        ))

    def trading_operation_status(self, operation_id):
        return self._result("operation_status", (operation_id,))

    def _data_result(self, name, args, payload):
        self.calls.append((name, args))
        if self.error is not None:
            raise self.error
        return dict(payload)

    def trading_history(self, kind="deals", limit=100):
        return self._data_result("trading_history", (kind, limit), self.history_payload)

    def trading_reconcile(self, days=None):
        return self._data_result("trading_reconcile", (days,), self.reconcile_payload)

    def risk_status(self):
        return self._data_result("risk_status", (), self.risk_payload)

    def set_kill_switch(self, active, reason=None):
        return self._data_result("set_kill_switch", (active, reason), self.risk_payload)

    def runner_status(self):
        return self._data_result("runner_status", (), self.runner_payload)

    def runner_run(self):
        return self._data_result("runner_run", (), self.runner_run_payload)

    def runner_report(self):
        return self._data_result("runner_report", (), self.runner_report_payload)

    def intelligence_status(self):
        return self._data_result("intelligence_status", (), self.intel_status_payload)

    def intelligence_reports(self, kind=None, limit=20, include_content=True):
        return self._data_result(
            "intelligence_reports", (kind, limit, include_content), self.intel_reports_payload,
        )

    def intelligence_brief(self, use_llm=None, timeframe=None):
        return self._data_result(
            "intelligence_brief", (use_llm, timeframe), self.intel_brief_payload,
        )

    def intelligence_review(self, limit=50, use_llm=None, timeframe=None):
        return self._data_result(
            "intelligence_review", (limit, use_llm, timeframe), self.intel_review_payload,
        )


def test_trading_state_endpoint():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        response = client.get("/api/trading/state")
        assert response.status_code == 200
        body = response.json()
        assert body["enabled"] is True
        assert body["positions"][0]["position_id"] == "77"
        assert body["feed"]["connected"] is True


def test_open_position_and_pending_order_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        opened = client.post(
            "/api/trading/positions",
            json={"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
            headers={"Idempotency-Key": "client-key-1"},
        )
        assert opened.status_code == 202
        assert opened.json()["operation_id"] == "9001"
        assert service.calls[0] == (
            "open_position",
            ({"instrument": "EURUSD", "side": "buy", "volume": "0.01"}, "client-key-1"),
        )

        pending = client.post(
            "/api/trading/orders",
            json={"type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.01", "price": "1.05"},
        )
        assert pending.status_code == 202
        assert service.calls[1][0] == "place_order"
        assert service.calls[1][1][1] is None


def test_modify_cancel_close_and_operation_status_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        modified = client.patch(
            "/api/trading/orders/55",
            json={"stop_loss_price": None},
            headers={"Idempotency-Key": "modify-key-1"},
        )
        assert modified.status_code == 202
        assert service.calls[-1] == ("modify_order", ("55", {"stop_loss_price": None}, "modify-key-1"))

        cancelled = client.delete("/api/trading/orders/55")
        assert cancelled.status_code == 202
        assert service.calls[-1] == ("cancel_order", ("55", None))

        closed = client.delete(
            "/api/trading/positions/77",
            params={"volume": "0.05", "price": "1.1", "deviation": "2", "close_by_position_id": "88"},
            headers={"Idempotency-Key": "close-key-1"},
        )
        assert closed.status_code == 202
        assert service.calls[-1] == (
            "close_position", ("77", "0.05", "1.1", "2", "88", "close-key-1")
        )

        status = client.get("/api/trading/operations/9001")
        assert status.status_code == 200
        assert service.calls[-1] == ("operation_status", ("9001",))


def test_trading_error_mapping():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        service.error = ConfigError("Trading is disabled on this desk.")
        disabled = client.post(
            "/api/trading/positions",
            json={"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
        )
        assert disabled.status_code == 400
        assert "Trading is disabled" in disabled.json()["error"]

        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        upstream = client.delete("/api/trading/orders/55")
        assert upstream.status_code == 502
        assert "HTTP 503" in upstream.json()["error"]

        missing = client.post("/api/trading/orders", json={})
        assert missing.status_code == 502


def test_trading_websocket_pushes_state():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        with client.websocket_connect("/ws/trading") as websocket:
            message = websocket.receive_json()
            assert message["type"] == "trading_state"
            assert message["enabled"] is True
            assert message["positions"][0]["position_id"] == "77"


def test_history_and_reconcile_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        history = client.get("/api/trading/history", params={"kind": "orders", "limit": 25})
        assert history.status_code == 200
        assert history.json()["items"][0]["deal"]["deal_id"] == "501"
        assert service.calls[-1] == ("trading_history", ("orders", 25))

        default_history = client.get("/api/trading/history")
        assert default_history.status_code == 200
        assert service.calls[-1] == ("trading_history", ("deals", 100))

        reconciled = client.post("/api/trading/reconcile", params={"days": 14})
        assert reconciled.status_code == 200
        assert reconciled.json()["snapshot"]["ok"] is True
        assert service.calls[-1] == ("trading_reconcile", (14,))

        default_reconcile = client.post("/api/trading/reconcile")
        assert default_reconcile.status_code == 200
        assert service.calls[-1] == ("trading_reconcile", (None,))

        assert client.get("/api/trading/history", params={"limit": 0}).status_code == 422
        assert client.get("/api/trading/history", params={"limit": 501}).status_code == 422
        assert client.post("/api/trading/reconcile", params={"days": 0}).status_code == 422
        assert client.post("/api/trading/reconcile", params={"days": 31}).status_code == 422

        service.error = ConfigError("kind must be 'deals' or 'orders'")
        bad_kind = client.get("/api/trading/history", params={"kind": "bogus"})
        assert bad_kind.status_code == 400
        assert "kind must be" in bad_kind.json()["error"]

        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        failed = client.post("/api/trading/reconcile")
        assert failed.status_code == 502
        assert "HTTP 503" in failed.json()["error"]


def test_risk_status_and_kill_switch_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        status = client.get("/api/risk")
        assert status.status_code == 200
        assert status.json()["enabled"] is True
        assert status.json()["kill_switch"]["active"] is False
        assert service.calls[-1] == ("risk_status", ())

        enabled = client.post("/api/risk/kill-switch", json={"active": True, "reason": "news release"})
        assert enabled.status_code == 200
        assert service.calls[-1] == ("set_kill_switch", (True, "news release"))

        disabled = client.post("/api/risk/kill-switch", json={"active": False})
        assert disabled.status_code == 200
        assert service.calls[-1] == ("set_kill_switch", (False, None))

        long_reason = "x" * 250
        client.post("/api/risk/kill-switch", json={"active": True, "reason": long_reason})
        assert service.calls[-1] == ("set_kill_switch", (True, "x" * 200))

        missing = client.post("/api/risk/kill-switch", json={"reason": "no flag"})
        assert missing.status_code == 400
        assert "active" in missing.json()["error"]

        wrong_type = client.post("/api/risk/kill-switch", json={"active": "yes"})
        assert wrong_type.status_code == 400
        assert "active must be true or false" in wrong_type.json()["error"]

        bad_reason = client.post("/api/risk/kill-switch", json={"active": True, "reason": 5})
        assert bad_reason.status_code == 400
        assert "reason must be a string" in bad_reason.json()["error"]

        service.error = ConfigError("Could not update the kill switch file")
        failed = client.post("/api/risk/kill-switch", json={"active": True})
        assert failed.status_code == 400
        assert "kill switch file" in failed.json()["error"]

        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        unavailable = client.get("/api/risk")
        assert unavailable.status_code == 502


def test_risk_rejected_maps_to_400_with_reasons():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        service.error = RiskRejected({
            "approved": False,
            "reasons": ["Stop loss is required", "Kill switch is active: new orders are blocked"],
            "metrics": {},
        })
        response = client.post(
            "/api/trading/positions",
            json={"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
        )
        assert response.status_code == 400
        body = response.json()
        assert body["reasons"] == ["Stop loss is required", "Kill switch is active: new orders are blocked"]
        assert "Stop loss is required" in body["error"]
        assert "Risk check rejected" in body["error"]


def test_runner_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        status = client.get("/api/runner/status")
        assert status.status_code == 200
        assert status.json()["mode"] == "paper"
        assert status.json()["strategies"][0]["label"] == "test/custom"
        assert service.calls[-1] == ("runner_status", ())

        run = client.post("/api/runner/run")
        assert run.status_code == 200
        assert run.json()["evaluated"] == 0
        assert service.calls[-1] == ("runner_run", ())

        report = client.post("/api/runner/report")
        assert report.status_code == 200
        assert report.json()["path"] == "data/runner_report.md"
        assert "Strategy Runner Report" in report.json()["markdown"]
        assert service.calls[-1] == ("runner_report", ())

        service.error = ConfigError("Runner demo mode requires RUNNER_ENABLED=1")
        blocked = client.post("/api/runner/run")
        assert blocked.status_code == 400
        assert "RUNNER_ENABLED=1" in blocked.json()["error"]

        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        unavailable = client.get("/api/runner/status")
        assert unavailable.status_code == 502
        assert "HTTP 503" in unavailable.json()["error"]


def test_intelligence_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        status = client.get("/api/intel/status")
        assert status.status_code == 200
        assert status.json()["advisory_only"] is True
        assert service.calls[-1] == ("intelligence_status", ())

        reports = client.get(
            "/api/intel/reports",
            params={"kind": "daily_brief", "limit": 5, "include_content": "false"},
        )
        assert reports.status_code == 200
        assert reports.json()["reports"][0]["content_md"] == "# SmartTrader Daily Brief"
        assert service.calls[-1] == ("intelligence_reports", ("daily_brief", 5, False))

        default_reports = client.get("/api/intel/reports")
        assert default_reports.status_code == 200
        assert service.calls[-1] == ("intelligence_reports", (None, 20, True))

        brief = client.post("/api/intel/brief", json={"use_llm": True, "timeframe": "H4"})
        assert brief.status_code == 200
        assert brief.json()["kind"] == "daily_brief"
        assert service.calls[-1] == ("intelligence_brief", (True, "H4"))

        default_brief = client.post("/api/intel/brief")
        assert default_brief.status_code == 200
        assert service.calls[-1] == ("intelligence_brief", (None, None))

        review = client.post(
            "/api/intel/review",
            params={"limit": 25},
            json={"use_llm": False, "timeframe": "D1"},
        )
        assert review.status_code == 200
        assert review.json()["kind"] == "trade_review"
        assert service.calls[-1] == ("intelligence_review", (25, False, "D1"))

        bad_use_llm = client.post("/api/intel/brief", json={"use_llm": "yes"})
        assert bad_use_llm.status_code == 400
        assert "use_llm must be true or false" in bad_use_llm.json()["error"]
        bad_timeframe = client.post("/api/intel/brief", json={"timeframe": 5})
        assert bad_timeframe.status_code == 400
        assert "timeframe must be a string" in bad_timeframe.json()["error"]

        assert client.get("/api/intel/reports", params={"limit": 0}).status_code == 422
        assert client.get("/api/intel/reports", params={"limit": 101}).status_code == 422
        assert client.post("/api/intel/review", params={"limit": 0}).status_code == 422
        assert client.post("/api/intel/review", params={"limit": 501}).status_code == 422

        service.error = ConfigError("LLM reports are disabled. Set INTEL_LLM_ENABLED=1 to enable them.")
        blocked = client.post("/api/intel/brief", json={"use_llm": True})
        assert blocked.status_code == 400
        assert "INTEL_LLM_ENABLED=1" in blocked.json()["error"]

        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        unavailable = client.get("/api/intel/status")
        assert unavailable.status_code == 502
        assert "HTTP 503" in unavailable.json()["error"]
