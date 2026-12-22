import copy
import time
from decimal import Decimal

import pytest

from smart_trader.exness.errors import ApiError, ConfigError
from smart_trader.risk.audit import RiskAuditLog
from smart_trader.risk.config import RiskSettings
from smart_trader.risk.engine import RiskEngine
from smart_trader.runner.config import RunnerSettings
from smart_trader.runner.paper import PaperBroker
from smart_trader.runner.runner import RunnerThread, StrategyRunner
from smart_trader.runner.store import RunnerStore
from smart_trader.runner.strategies import StrategySpec, load_strategy_specs

NOW = 1_800_000_000.0  # exact H1 boundary: 500000 * 3600
H1 = 3600

CONDITIONS = {
    "EURUSD": {
        "instrument": "EURUSD", "base_currency": "EUR", "quote_currency": "USD",
        "margin_currency": "EUR", "calc_mode": "forex", "contract_size": "100000",
        "margin_percent": "1", "point_digits": 5, "volume_min": "0.01", "volume_step": "0.01",
        "volume_max": "100", "trade_mode": "enabled",
    },
}


class FakeCatalog:
    def __init__(self, fail=False):
        self.fail = fail

    def conditions(self, instrument, refresh=False):
        if self.fail:
            raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        if instrument not in CONDITIONS:
            raise ApiError(404, 4000, "INSTRUMENT_NOT_FOUND")
        return dict(CONDITIONS[instrument])


class FakeCandles:
    def __init__(self, candles):
        self.candles = candles
        self.calls = []

    def fetch(self, instrument, timeframe, bars=None, refresh=True):
        self.calls.append((instrument, timeframe, bars, refresh))
        return [dict(bar) for bar in self.candles]


class FakeDemoTrading:
    def __init__(self):
        self.calls = []
        self.state = {
            "positions": [],
            "orders": [],
            "account_state": {"balance": "10000", "equity": "10000", "used_margin": "0"},
            "operations": [],
            "feed": {"snapshot_at": 1.0},
        }

    def state_snapshot(self):
        return copy.deepcopy(self.state)

    def _record_operation(self, key, operation_id, request_type):
        self.state["operations"].insert(0, {
            "client_request_id": key, "operation_id": operation_id, "status": "pending",
            "request_type": request_type, "error_message": None,
        })
        return {
            "client_request_id": key, "operation_id": operation_id, "status": "pending",
            "request_type": request_type, "duplicate": False,
        }

    def open_position(self, payload, *, idempotency_key=None, source="manual"):
        self.calls.append(("open", copy.deepcopy(payload), idempotency_key, source))
        return self._record_operation(idempotency_key, "8001", "open_position")

    def close_position(self, position_id, *, idempotency_key=None, source="manual"):
        self.calls.append(("close", str(position_id), idempotency_key, source))
        return self._record_operation(idempotency_key, "8002", "close_position")

    def confirm_open(self, position_id="501", instrument="EURUSD", direction="buy", volume="0.04"):
        self.state["operations"][0]["status"] = "confirmed"
        self.state["positions"] = [{
            "position_id": str(position_id), "instrument": instrument, "direction": direction,
            "volume": volume, "state": "open",
        }]

    def confirm_close(self):
        self.state["operations"][0]["status"] = "confirmed"
        self.state["positions"] = []


def demo_account():
    return {
        "account": {"account_id": "123456", "currency": "USD", "leverage": "2000",
                    "trade_mode": "enabled", "account_status": "active"},
        "account_state": {"balance": "10000", "equity": "10000", "used_margin": "0"},
        "positions": [], "orders": [],
    }


def custom_spec(holder, name="custom"):
    def signal_fn(bars):
        return [float(holder["value"])] * len(bars)

    return StrategySpec("EURUSD", "H1", "test", name, {}, signal_fn)


def make_candles(count=70, end_ts=NOW - H1, start=1.05, end=1.10):
    step = (end - start) / (count - 1)
    candles = []
    for index in range(count):
        close = start + step * index
        open_price = close - step
        candles.append({
            "t": int(end_ts - (count - 1 - index) * H1),
            "o": open_price,
            "h": max(open_price, close) + 0.0005,
            "l": min(open_price, close) - 0.0005,
            "c": close,
            "v": 100.0,
        })
    return candles


def add_bar(candles, ts, close, half_range=0.0005):
    candles.append({
        "t": int(ts), "o": close, "h": close + half_range, "l": close - half_range,
        "c": close, "v": 100.0,
    })


def quote(bid=1.1000, ask=1.1002, received_at=NOW - 1):
    return {"EURUSD": {"bid": bid, "ask": ask, "spread": ask - bid, "received_at": received_at}}


def build_runner(tmp_path, quotes, candles, *, specs, mode="paper", enabled=False,
                 initial="3000", trading=None, account_provider=None):
    catalog = FakeCatalog()
    db_path = tmp_path / "runner.sqlite"
    store = RunnerStore(db_path)
    paper = PaperBroker(
        db_path, initial_balance=Decimal(initial), currency="USD", leverage=Decimal("2000"),
        catalog=catalog, quotes_provider=lambda: quotes, clock=lambda: NOW,
    )
    risk_audit = RiskAuditLog(tmp_path / "risk.sqlite")
    risk = RiskEngine(
        RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH"), catalog=catalog,
        quotes_provider=lambda: quotes, state=None, account_provider=paper.account_summary,
        audit=risk_audit, clock=lambda: NOW,
    )
    settings = RunnerSettings(
        enabled=enabled, mode=mode, strategies=tuple(specs), db_path=db_path,
        report_path=tmp_path / "runner_report.md", lookback_bars=200,
        risk_per_trade_pct=Decimal("0.5"), atr_period=14,
        atr_stop_multiplier=Decimal("2.0"), take_profit_rr=Decimal("2.0"),
    )
    runner = StrategyRunner(
        settings, catalog=catalog, candles=FakeCandles(candles), quotes_provider=lambda: quotes,
        store=store, paper=paper, risk=risk, trading=trading, account_provider=account_provider,
        clock=lambda: NOW,
    )
    return runner, paper, risk_audit, store


def test_paper_open_hold_and_close_on_signal(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = quote()
    runner, paper, risk_audit, store = build_runner(tmp_path, quotes, candles, specs=[custom_spec(holder)])

    summary = runner.run_once(now=NOW)
    assert summary["evaluated"] == 1
    assert summary["errors"] == []
    open_decision = summary["actions"][0]
    assert open_decision["action"] == "open"
    assert open_decision["approved"] is True
    assert open_decision["reasons"] == []
    assert open_decision["volume"] == "0.04"
    assert open_decision["price"] == "1.1002"  # filled at the ask
    assert Decimal(open_decision["stop_loss"]) < Decimal("1.1002") < Decimal(open_decision["take_profit"])
    assert open_decision["signal"] == "1"
    assert open_decision["reference"] == open_decision["details"]["position_id"]

    positions = paper.positions()
    assert len(positions) == 1
    position = positions[0]
    assert position["side"] == "buy"
    assert position["volume"] == "0.04"
    assert position["strategy"] == "EURUSD:H1:test/custom"
    assert position["entry_price"] == "1.1002"
    assert position["unrealized_profit"] == "-0.8"  # (1.1000 - 1.1002) * 100000 * 0.04

    decisions = risk_audit.list()
    assert len(decisions) == 1
    assert decisions[0]["approved"] is True
    assert decisions[0]["source"] == "strategy:EURUSD:H1:test/custom"
    assert decisions[0]["action"] == "open_position"

    state = store.state_for("EURUSD:H1:test/custom")
    assert state["last_bar_ts"] == NOW - H1
    assert state["last_signal"] == "1"
    assert state["last_action"] == "open"
    assert state["last_error"] is None
    assert (tmp_path / "runner_report.md").exists()
    assert "# SmartTrader Strategy Runner Report" in (tmp_path / "runner_report.md").read_text(encoding="utf-8")

    # A second pass on the same closed bar does nothing.
    again = runner.run_once(now=NOW + 30)
    assert again["evaluated"] == 0 and again["actions"] == []
    assert len(paper.positions()) == 1
    assert len(store.list_decisions()) == 1

    # Next closed bar: signal turns flat -> the long is closed at the bid.
    add_bar(candles, NOW, 1.1050)
    quotes.clear()
    quotes.update(quote(bid=1.1050, ask=1.1052, received_at=NOW + H1 - 1))
    holder["value"] = 0.0
    summary = runner.run_once(now=NOW + H1)
    assert summary["evaluated"] == 1
    close_decision = summary["actions"][0]
    assert close_decision["action"] == "close"
    assert close_decision["approved"] is True
    assert close_decision["price"] == "1.105"  # long exits at the bid
    assert close_decision["reference"] is not None
    assert paper.positions() == []
    stats = paper.stats(now=NOW + H1)
    assert stats["trades"] == 1 and stats["wins"] == 1
    assert Decimal(stats["realized_pnl"]) > 0
    assert store.state_for("EURUSD:H1:test/custom")["last_action"] == "close"
    assert risk_audit.list()[0]["action"] == "close_position"

    status = runner.status(now=NOW + H1)
    assert status["enabled"] is False and status["mode"] == "paper"
    assert status["strategies"][0]["last_bar_ts"] == NOW
    assert status["paper"]["stats"]["trades"] == 1
    assert status["positions"] == []
    assert len(status["decisions"]) == 2
    assert status["decision_counts"] == {"total": 2, "approved": 2, "rejected": 0}


def test_paper_flip_on_opposite_signal(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = quote()
    runner, paper, risk_audit, store = build_runner(tmp_path, quotes, candles, specs=[custom_spec(holder)])

    summary = runner.run_once(now=NOW)
    assert summary["actions"][0]["action"] == "open"
    assert summary["actions"][0]["approved"] is True
    assert paper.positions()[0]["side"] == "buy"

    # The next bar closes higher (no SL/TP hit) and the signal turns short.
    add_bar(candles, NOW, 1.1050)
    quotes.clear()
    quotes.update(quote(bid=1.1050, ask=1.1052, received_at=NOW + H1 - 1))
    holder["value"] = -1.0
    summary = runner.run_once(now=NOW + H1)
    assert summary["evaluated"] == 1
    assert summary["closed"] == []
    assert [item["action"] for item in summary["actions"]] == ["close", "open"]
    assert all(item["approved"] for item in summary["actions"])
    assert summary["actions"][1]["signal"] == "-1"
    positions = paper.positions()
    assert len(positions) == 1
    assert positions[0]["side"] == "sell"
    assert positions[0]["entry_price"] == "1.105"  # short fills at the bid
    assert store.state_for("EURUSD:H1:test/custom")["last_action"] == "flip"
    sources = [row["source"] for row in risk_audit.list()]
    assert sources[0] == "strategy:EURUSD:H1:test/custom"
    assert {row["action"] for row in risk_audit.list()} == {"open_position", "close_position"}


def test_real_research_candidate_opens_position(tmp_path):
    real_spec = load_strategy_specs(["EURUSD:H1:momentum_ts/momentum_24_0"])[0]
    candles = make_candles()
    quotes = quote()
    runner, paper, risk_audit, store = build_runner(tmp_path, quotes, candles, specs=[real_spec])

    summary = runner.run_once(now=NOW)
    assert summary["evaluated"] == 1
    decision = summary["actions"][0]
    assert decision["action"] == "open"
    assert decision["approved"] is True
    assert decision["signal"] == "1"
    assert paper.positions()[0]["side"] == "buy"
    assert store.state_for(real_spec.key)["last_bar_ts"] == NOW - H1
    assert risk_audit.list()[0]["source"] == f"strategy:{real_spec.key}"


def test_missing_quote_is_transient_and_retried(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = {}
    runner, paper, _, store = build_runner(tmp_path, quotes, candles, specs=[custom_spec(holder)])

    summary = runner.run_once(now=NOW)
    assert summary["evaluated"] == 0
    assert summary["errors"][0]["transient"] is True
    assert "No quote available" in summary["errors"][0]["error"]
    assert paper.positions() == []
    assert store.list_decisions() == []
    state = store.state_for("EURUSD:H1:test/custom")
    assert state["last_bar_ts"] is None
    assert state["last_action"] == "error"

    quotes.update(quote())
    summary = runner.run_once(now=NOW)
    assert summary["evaluated"] == 1
    assert summary["actions"][0]["action"] == "open"
    assert store.state_for("EURUSD:H1:test/custom")["last_bar_ts"] == NOW - H1


def test_kill_switch_rejects_open_then_allows_after_clear(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = quote()
    runner, paper, risk_audit, store = build_runner(tmp_path, quotes, candles, specs=[custom_spec(holder)])
    kill_switch = tmp_path / "KILL_SWITCH"
    kill_switch.write_text("{}", encoding="utf-8")

    summary = runner.run_once(now=NOW)
    assert summary["evaluated"] == 1
    decision = summary["actions"][0]
    assert decision["action"] == "open"
    assert decision["approved"] is False
    assert any("Kill switch is active" in reason for reason in decision["reasons"])
    assert paper.positions() == []
    state = store.state_for("EURUSD:H1:test/custom")
    assert state["last_bar_ts"] == NOW - H1
    assert state["last_action"] == "rejected"
    assert risk_audit.list()[0]["approved"] is False

    kill_switch.unlink()
    add_bar(candles, NOW, 1.1010)
    quotes.clear()
    quotes.update(quote(bid=1.1010, ask=1.1012, received_at=NOW + H1 - 1))
    summary = runner.run_once(now=NOW + H1)
    assert summary["actions"][0]["approved"] is True
    assert len(paper.positions()) == 1


def test_stale_quote_and_sizing_below_minimum(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    stale_quotes = quote(received_at=NOW - 1000)
    runner, paper, _, _ = build_runner(tmp_path, stale_quotes, candles, specs=[custom_spec(holder)])
    summary = runner.run_once(now=NOW)
    decision = summary["actions"][0]
    assert decision["approved"] is False
    assert any("stale" in reason for reason in decision["reasons"])
    assert paper.positions() == []

    small_quotes = quote()
    runner_small, paper_small, risk_small, _ = build_runner(
        tmp_path / "small", small_quotes, make_candles(), specs=[custom_spec(holder)], initial="1",
    )
    summary = runner_small.run_once(now=NOW)
    decision = summary["actions"][0]
    assert decision["approved"] is False
    assert any("below the minimum" in reason for reason in decision["reasons"])
    assert paper_small.positions() == []
    assert risk_small.list() == []  # rejected before the risk engine


def test_mark_to_market_exit_is_audited(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = quote()
    runner, paper, _, store = build_runner(tmp_path, quotes, candles, specs=[custom_spec(holder)])
    runner.run_once(now=NOW)
    position = paper.positions()[0]
    stop_loss = Decimal(position["stop_loss_price"])
    hit_price = stop_loss - Decimal("0.0010")
    quotes["EURUSD"] = {"bid": float(hit_price), "ask": float(hit_price) + 0.0002, "received_at": NOW + 10}

    summary = runner.run_once(now=NOW + 10)
    assert summary["evaluated"] == 0
    assert len(summary["closed"]) == 1
    closed = summary["closed"][0]
    assert closed["action"] == "close"
    assert closed["approved"] is True
    assert closed["reasons"] == ["stop loss triggered"]
    assert Decimal(closed["details"]["profit"]) < 0
    assert paper.positions() == []
    assert store.list_decisions()[0]["reasons"] == ["stop loss triggered"]
    assert store.state_for("EURUSD:H1:test/custom")["last_action"] == "open"  # bar state untouched


def test_signal_mode_records_without_execution(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = quote()
    runner, paper, risk_audit, store = build_runner(
        tmp_path, quotes, candles, specs=[custom_spec(holder)], mode="signal",
    )
    summary = runner.run_once(now=NOW)
    decision = summary["actions"][0]
    assert decision["action"] == "open"
    assert decision["approved"] is True
    assert decision["details"]["dry_run"] is True
    assert decision["reference"] is None
    assert paper.positions() == []
    assert risk_audit.list()[0]["approved"] is True
    assert store.state_for("EURUSD:H1:test/custom")["last_action"] == "signal"
    assert runner.status(now=NOW)["positions"] == []


def test_demo_mode_requires_enabled_and_tracks_operations(tmp_path):
    holder = {"value": 1.0}
    candles = make_candles()
    quotes = quote()
    fake_trading = FakeDemoTrading()
    disabled_runner, _, _, _ = build_runner(
        tmp_path / "disabled", quotes, candles, specs=[custom_spec(holder)], mode="demo",
        enabled=False, trading=fake_trading, account_provider=demo_account,
    )
    with pytest.raises(ConfigError, match="RUNNER_ENABLED=1"):
        disabled_runner.run_once(now=NOW)

    runner, paper, _, store = build_runner(
        tmp_path, quotes, candles, specs=[custom_spec(holder)], mode="demo",
        enabled=True, trading=fake_trading, account_provider=demo_account,
    )
    summary = runner.run_once(now=NOW)
    assert summary["evaluated"] == 1
    open_decision = summary["actions"][0]
    assert open_decision["approved"] is True
    assert open_decision["reference"] == "8001"
    assert len(fake_trading.calls) == 1
    action, payload, key, source = fake_trading.calls[0]
    assert action == "open"
    assert payload["instrument"] == "EURUSD" and payload["side"] == "buy"
    assert source == "strategy:EURUSD:H1:test/custom"
    assert key.startswith("run-")
    row = store.get_position("EURUSD:H1:test/custom")
    assert row["status"] == "pending_open"
    assert row["operation_id"] == "8001"
    assert row["client_request_id"] == key
    assert paper.positions() == []
    status = runner.status(now=NOW)
    assert status["positions"][0]["status"] == "pending_open"
    assert status["positions"][0]["strategy"] == "EURUSD:H1:test/custom"

    # Next pass before confirmation: nothing new, still pending.
    assert runner.run_once(now=NOW + 30)["evaluated"] == 0
    assert store.get_position("EURUSD:H1:test/custom")["status"] == "pending_open"

    fake_trading.confirm_open(position_id="501", direction="buy", volume="0.04")
    runner.run_once(now=NOW + 60)
    row = store.get_position("EURUSD:H1:test/custom")
    assert row["status"] == "open"
    assert row["position_id"] == "501"
    assert row["side"] == "buy"

    add_bar(candles, NOW, 1.1050)
    quotes.clear()
    quotes.update(quote(bid=1.1050, ask=1.1052, received_at=NOW + H1 - 1))
    holder["value"] = 0.0
    summary = runner.run_once(now=NOW + H1)
    assert [item["action"] for item in summary["actions"]] == ["close"]
    assert summary["actions"][0]["approved"] is True
    close_call = fake_trading.calls[-1]
    assert close_call[0] == "close" and close_call[1] == "501"
    assert close_call[3] == "strategy:EURUSD:H1:test/custom"
    assert store.get_position("EURUSD:H1:test/custom")["status"] == "closing"

    fake_trading.confirm_close()
    runner.run_once(now=NOW + H1 + 60)
    assert store.get_position("EURUSD:H1:test/custom")["status"] == "closed"
    assert runner.status(now=NOW + H1 + 60)["positions"] == []


def test_report_and_reset(tmp_path):
    holder = {"value": 1.0}
    runner, paper, _, store = build_runner(tmp_path, quote(), make_candles(), specs=[custom_spec(holder)])
    runner.run_once(now=NOW)
    result = runner.write_report(now=NOW + 5)
    assert result["path"] == str(tmp_path / "runner_report.md")
    markdown = result["markdown"]
    assert "# SmartTrader Strategy Runner Report" in markdown
    assert "## Paper account (simulated)" in markdown
    assert "## Strategies" in markdown
    assert "## Recent decisions" in markdown
    assert "test/custom" in markdown
    assert "not investment advice" in markdown

    status = runner.reset()
    assert paper.positions() == []
    assert paper.stats(now=NOW)["trades"] == 0
    assert store.list_decisions() == []
    assert status["strategies"][0]["last_bar_ts"] is None
    assert status["positions"] == []


def test_runner_thread_survives_errors_and_stops():
    class FlakyRunner:
        def __init__(self):
            self.calls = 0

        def run_once(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("boom")
            return {}

    runner = FlakyRunner()
    thread = RunnerThread(runner, 0.01)
    thread.start()
    deadline = time.monotonic() + 2.0
    while runner.calls < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    thread.stop()
    assert runner.calls >= 2
    assert not thread.is_alive()
