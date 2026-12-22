from decimal import Decimal

import pytest

from smart_trader.exness.errors import ApiError
from smart_trader.risk.audit import RiskAuditLog
from smart_trader.risk.config import RiskSettings
from smart_trader.risk.engine import RiskEngine, RiskRejected
from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.state import TradingState

NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z

CONDITIONS = {
    "EURUSD": {
        "instrument": "EURUSD", "base_currency": "EUR", "quote_currency": "USD", "margin_currency": "EUR",
        "calc_mode": "forex", "contract_size": "100000", "margin_percent": "1", "point_digits": 5,
        "trade_mode": "enabled",
    },
    "USDJPY": {
        "instrument": "USDJPY", "base_currency": "USD", "quote_currency": "JPY", "margin_currency": "USD",
        "calc_mode": "forex", "contract_size": "100000", "margin_percent": "1", "point_digits": 3,
        "trade_mode": "enabled",
    },
    "XAUUSD": {
        "instrument": "XAUUSD", "base_currency": "XAU", "quote_currency": "USD", "margin_currency": "XAU",
        "calc_mode": "forex", "contract_size": "100", "margin_percent": "1", "point_digits": 3,
        "trade_mode": "enabled",
    },
    "US30": {
        "instrument": "US30", "base_currency": "USD", "quote_currency": "USD", "margin_currency": "USD",
        "calc_mode": "cfd_leverage", "contract_size": "1", "margin_percent": "1", "point_digits": 1,
        "trade_mode": "enabled",
    },
}


def default_quotes() -> dict:
    return {
        "EURUSD": {"bid": 1.1000, "ask": 1.1002, "spread": 0.0002, "received_at": NOW - 1},
        "USDJPY": {"bid": 150.00, "ask": 150.02, "spread": 0.02, "received_at": NOW - 1},
        "XAUUSD": {"bid": 2650.0, "ask": 2650.3, "spread": 0.3, "received_at": NOW - 1},
        "US30": {"bid": 35000.0, "ask": 35002.0, "spread": 2.0, "received_at": NOW - 1},
    }


class FakeCatalog:
    def __init__(self, conditions=None, fail=False):
        self.conditions_by_symbol = dict(CONDITIONS if conditions is None else conditions)
        self.fail = fail
        self.calls = []

    def conditions(self, instrument, refresh=False):
        self.calls.append(instrument)
        if self.fail:
            raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        if instrument not in self.conditions_by_symbol:
            raise ApiError(404, 4000, "INSTRUMENT_NOT_FOUND")
        return dict(self.conditions_by_symbol[instrument])


def make_account(*, equity="10000", balance="10000", used="0", leverage="2000",
                 account_status="active", trade_mode="enabled", currency="USD",
                 positions=None, orders=None):
    def provider():
        return {
            "account": {
                "account_id": "123456", "account_type": "Standard", "is_demo": True,
                "currency": currency, "leverage": leverage, "trade_mode": trade_mode,
                "account_status": account_status,
            },
            "account_state": {
                "balance": balance, "equity": equity, "used_margin": used, "leverage": leverage,
            },
            "derived": {"free_margin": str(Decimal(equity) - Decimal(used)), "margin_level": None},
            "positions": list(positions or []),
            "orders": list(orders or []),
            "stale": False,
        }
    return provider


def open_payload(**overrides):
    payload = {
        "instrument": "EURUSD", "side": "buy", "volume": "0.01",
        "stop_loss_price": "1.0900", "take_profit_price": "1.1200",
    }
    payload.update(overrides)
    return payload


def pending_payload(**overrides):
    payload = {
        "type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.01",
        "price": "1.0900", "stop_loss_price": "1.0800", "take_profit_price": "1.1500",
    }
    payload.update(overrides)
    return payload


def make_engine(tmp_path, *, settings=None, account=None, quotes=None, catalog=None, clock=None):
    settings = settings or RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH")
    audit = RiskAuditLog(tmp_path / "risk.sqlite")
    state = TradingState(TradingAuditLog(tmp_path / "trading.sqlite"))
    catalog = catalog or FakeCatalog()
    engine = RiskEngine(
        settings, catalog=catalog,
        quotes_provider=lambda: default_quotes() if quotes is None else quotes,
        state=state, account_provider=account or make_account(), audit=audit,
        clock=clock or (lambda: NOW),
    )
    return engine, audit, state, catalog


def test_approved_market_open_records_decision(tmp_path):
    engine, audit, state, catalog = make_engine(tmp_path)
    decision = engine.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is True, decision["reasons"]
    assert decision["reasons"] == []
    assert decision["action"] == "open_position"
    assert decision["source"] == "manual"
    assert decision["metrics"]["risk_amount"] == "10.2"
    assert decision["metrics"]["risk_per_trade_pct"] == "0.102"
    assert decision["metrics"]["new_notional"] == "1100.2"
    assert decision["metrics"]["new_margin"] == "0.5501"
    assert decision["metrics"]["open_positions"] == 0
    assert decision["metrics"]["daily_loss_pct"] == "0"
    entries = audit.list()
    assert len(entries) == 1
    assert entries[0]["approved"] is True
    assert entries[0]["action"] == "open_position"
    assert entries[0]["instrument"] == "EURUSD"
    assert entries[0]["metrics"]["risk_per_trade_pct"] == "0.102"
    assert catalog.calls == ["EURUSD"]
    assert state.has_snapshot() is False


def test_stop_loss_and_take_profit_are_required(tmp_path):
    engine, _, _, _ = make_engine(tmp_path)
    missing_sl = engine.evaluate(
        "open_position", {"instrument": "EURUSD", "side": "buy", "volume": "0.01", "take_profit_price": "1.12"}, now=NOW
    )
    assert missing_sl["approved"] is False
    assert "Stop loss is required" in missing_sl["reasons"]
    missing_tp = engine.evaluate(
        "open_position", {"instrument": "EURUSD", "side": "buy", "volume": "0.01", "stop_loss_price": "1.09"}, now=NOW
    )
    assert missing_tp["approved"] is False
    assert "Take profit is required" in missing_tp["reasons"]
    neither = engine.evaluate(
        "open_position", {"instrument": "EURUSD", "side": "buy", "volume": "0.01"}, now=NOW
    )
    assert "Stop loss is required" in neither["reasons"]
    assert "Take profit is required" in neither["reasons"]


def test_optional_stop_loss_and_take_profit_when_disabled(tmp_path):
    settings = RiskSettings(
        kill_switch_file=tmp_path / "KILL_SWITCH",
        require_stop_loss=False, require_take_profit=False,
    )
    engine, _, _, _ = make_engine(tmp_path, settings=settings)
    decision = engine.evaluate(
        "open_position", {"instrument": "EURUSD", "side": "buy", "volume": "0.01"}, now=NOW
    )
    assert decision["approved"] is True, decision["reasons"]


def test_stop_levels_must_be_on_the_correct_side(tmp_path):
    engine, _, _, _ = make_engine(tmp_path)
    buy = engine.evaluate("open_position", open_payload(
        stop_loss_price="1.1100", take_profit_price="1.0500"
    ), now=NOW)
    assert buy["approved"] is False
    assert any("Stop loss must be below the entry price" in reason for reason in buy["reasons"])
    assert any("Take profit must be above the entry price" in reason for reason in buy["reasons"])
    sell = engine.evaluate("open_position", open_payload(
        side="sell", stop_loss_price="1.0900", take_profit_price="1.1200"
    ), now=NOW)
    assert sell["approved"] is False
    assert any("Stop loss must be above the entry price" in reason for reason in sell["reasons"])
    assert any("Take profit must be below the entry price" in reason for reason in sell["reasons"])


def test_risk_per_trade_limit(tmp_path):
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_risk_per_trade_pct=Decimal("0.05"))
    engine, audit, _, _ = make_engine(tmp_path, settings=settings)
    decision = engine.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is False
    assert any("Risk per trade 0.10% exceeds the 0.05% limit" in reason for reason in decision["reasons"])
    assert decision["metrics"]["risk_per_trade_pct"] == "0.102"
    assert audit.list()[0]["approved"] is False

    larger = engine.evaluate("open_position", open_payload(volume="0.10"), now=NOW)
    assert larger["metrics"]["risk_per_trade_pct"] == "1.02"
    assert any("Risk per trade 1.02% exceeds the 0.05% limit" in reason for reason in larger["reasons"])


def test_kill_switch_blocks_new_orders_and_allows_reducing_actions(tmp_path):
    engine, _, _, _ = make_engine(tmp_path)
    info = engine.set_kill_switch(True, "test stop")
    assert info["active"] is True
    assert info["reason"] == "test stop"
    assert (tmp_path / "KILL_SWITCH").exists()

    opened = engine.evaluate("open_position", open_payload(), now=NOW)
    assert opened["approved"] is False
    assert "Kill switch is active: new orders are blocked" in opened["reasons"]
    pending = engine.evaluate("place_order", pending_payload(), now=NOW)
    assert pending["approved"] is False
    assert "Kill switch is active: new orders are blocked" in pending["reasons"]

    for action, payload in (
        ("close_position", {"position_id": "77"}),
        ("cancel_order", {"order_id": "55"}),
        ("sltp_order", {"position_id": "77", "stop_loss_price": "1.09"}),
    ):
        decision = engine.evaluate(action, payload, now=NOW)
        assert decision["approved"] is True, (action, decision["reasons"])

    info = engine.set_kill_switch(False)
    assert info["active"] is False
    assert not (tmp_path / "KILL_SWITCH").exists()
    assert engine.evaluate("open_position", open_payload(), now=NOW)["approved"] is True
    assert engine.status(now=NOW)["kill_switch"]["active"] is False


def test_position_count_limits(tmp_path):
    existing = [{"position_id": "1", "instrument": "EURUSD", "direction": "buy", "volume": "0.01", "state": "open"}]
    engine, _, _, _ = make_engine(tmp_path, account=make_account(positions=existing))
    same = engine.evaluate("open_position", open_payload(), now=NOW)
    assert same["approved"] is False
    assert any("EURUSD would exceed the 1 position/order limit" in reason for reason in same["reasons"])

    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_positions=1, max_positions_per_instrument=1)
    engine_one, _, _, _ = make_engine(tmp_path, settings=settings, account=make_account(positions=existing))
    other = engine_one.evaluate("open_position", open_payload(
        instrument="XAUUSD", stop_loss_price="2600", take_profit_price="2700"
    ), now=NOW)
    assert other["approved"] is False
    assert any("Open positions and pending orders would reach 2, above the 1 limit" in reason for reason in other["reasons"])


def test_pending_order_limit_and_instrument_equivalent(tmp_path):
    orders = [{"order_id": "11", "order_type": "limit", "instrument": "EURUSD", "state": "placed"}]
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_pending_orders=1)
    engine, _, _, _ = make_engine(tmp_path, settings=settings, account=make_account(orders=orders))
    blocked = engine.evaluate("place_order", pending_payload(), now=NOW)
    assert blocked["approved"] is False
    assert any("Pending orders would reach 2, above the 1 limit" in reason for reason in blocked["reasons"])
    assert any("EURUSD would exceed the 1 position/order limit" in reason for reason in blocked["reasons"])

    # An sltp order is not counted as new exposure and is always allowed.
    sltp = engine.evaluate("sltp_order", {"position_id": "77", "stop_loss_price": "1.05"}, now=NOW)
    assert sltp["approved"] is True


def test_notional_ratio_limit(tmp_path):
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_notional_ratio=Decimal("0.1"))
    engine, _, _, _ = make_engine(tmp_path, settings=settings)
    decision = engine.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is False
    assert any("Projected notional 0.11002x equity exceeds the 0.1x limit" in reason for reason in decision["reasons"])


def test_margin_ratio_and_free_margin_limits(tmp_path):
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_margin_ratio=Decimal("0.01"))
    engine, _, _, _ = make_engine(tmp_path, settings=settings, account=make_account(used="100"))
    decision = engine.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is False
    assert any("Projected margin usage 1.01% of equity exceeds the 1.00% limit" in reason for reason in decision["reasons"])

    settings_free = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_margin_ratio=Decimal("0"))
    engine_free, _, _, _ = make_engine(tmp_path, settings=settings_free, account=make_account(used="9999.8"))
    blocked = engine_free.evaluate("open_position", open_payload(), now=NOW)
    assert blocked["approved"] is False
    assert any("Required margin 0.5501 exceeds free margin 0.2" in reason for reason in blocked["reasons"])


def test_daily_loss_limit(tmp_path):
    state = {"equity": "10000"}
    base_provider = make_account(equity="10000")

    def provider():
        data = base_provider()
        data["account_state"]["equity"] = state["equity"]
        return data

    engine, audit, _, _ = make_engine(
        tmp_path, account=provider,
        settings=RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", max_quote_age_s=0),
    )
    assert engine.evaluate("open_position", open_payload(), now=NOW)["approved"] is True
    state["equity"] = "9600"
    decision = engine.evaluate("open_position", open_payload(), now=NOW + 60)
    assert decision["approved"] is False
    assert any("Daily loss 4.00% reached the 3.00% limit" in reason for reason in decision["reasons"])
    assert decision["metrics"]["daily_loss_pct"] == "4"
    assert decision["metrics"]["daily_anchor_equity"] == "10000"
    status = engine.status(now=NOW + 60)
    assert status["metrics"]["daily_loss_pct"] == "4"
    assert status["metrics"]["daily_anchor_equity"] == "10000"
    # A new UTC day gets a fresh anchor.
    state["equity"] = "9600"
    assert engine.evaluate("open_position", open_payload(), now=NOW + 86400)["approved"] is True
    assert len(audit.list()) == 3


def test_stale_and_missing_quotes(tmp_path):
    quotes = default_quotes()
    quotes["EURUSD"] = {"bid": 1.1, "ask": 1.1002, "spread": 0.0002, "received_at": NOW - 60}
    quotes.pop("US30")
    engine, _, _, _ = make_engine(tmp_path, quotes=quotes)
    stale = engine.evaluate("open_position", open_payload(), now=NOW)
    assert stale["approved"] is False
    assert any("Quote for EURUSD is stale (60s old, limit 15s)" in reason for reason in stale["reasons"])

    no_quote = engine.evaluate("open_position", open_payload(instrument="US30", stop_loss_price="34000", take_profit_price="36000"), now=NOW)
    assert no_quote["approved"] is False
    assert any("No quote available for US30" in reason for reason in no_quote["reasons"])


def test_account_and_instrument_restrictions(tmp_path):
    engine_close, _, _, _ = make_engine(tmp_path, account=make_account(account_status="close_only"))
    decision = engine_close.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is False
    assert any("close-only" in reason for reason in decision["reasons"])

    engine_disabled, _, _, _ = make_engine(tmp_path, account=make_account(trade_mode="trading_disabled"))
    decision = engine_disabled.evaluate("open_position", open_payload(), now=NOW)
    assert any("Account trading is disabled" in reason for reason in decision["reasons"])

    conditions = dict(CONDITIONS)
    conditions["EURUSD"] = dict(CONDITIONS["EURUSD"], trade_mode="trading_disabled")
    engine_instrument, _, _, _ = make_engine(tmp_path, catalog=FakeCatalog(conditions))
    decision = engine_instrument.evaluate("open_position", open_payload(), now=NOW)
    assert any("Trading is disabled for EURUSD" in reason for reason in decision["reasons"])


def test_risk_data_unavailable_fails_closed(tmp_path):
    def failing_account():
        raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")

    engine, audit, _, _ = make_engine(tmp_path, account=failing_account)
    decision = engine.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is False
    assert any("Risk data unavailable" in reason for reason in decision["reasons"])
    assert audit.list()[0]["approved"] is False

    engine_catalog, _, _, _ = make_engine(tmp_path, catalog=FakeCatalog(fail=True))
    decision = engine_catalog.evaluate("open_position", open_payload(), now=NOW)
    assert decision["approved"] is False
    assert any("Instrument conditions unavailable" in reason for reason in decision["reasons"])


def test_currency_conversion_for_usdjpy_and_gold(tmp_path):
    engine, _, _, _ = make_engine(tmp_path)
    jpy = engine.evaluate("open_position", open_payload(
        instrument="USDJPY", stop_loss_price="149.00", take_profit_price="152.00"
    ), now=NOW)
    assert jpy["approved"] is True, jpy["reasons"]
    assert jpy["metrics"]["risk_amount"] == "6.8"
    assert jpy["metrics"]["new_margin"] == "0.5"

    gold = engine.evaluate("open_position", open_payload(
        instrument="XAUUSD", stop_loss_price="2600", take_profit_price="2700"
    ), now=NOW)
    assert gold["approved"] is True, gold["reasons"]
    assert gold["metrics"]["risk_amount"] == "50.3"
    assert gold["metrics"]["new_margin"] == "1.32515"


def test_disabled_engine_approves_without_logging(tmp_path):
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH", enabled=False)
    engine, audit, _, _ = make_engine(tmp_path, settings=settings)
    decision = engine.evaluate("open_position", {}, now=NOW)
    assert decision["approved"] is True
    assert decision["enabled"] is False
    assert audit.list() == []
    status = engine.status(now=NOW)
    assert status["enabled"] is False
    assert status["limits"]["require_stop_loss"] is True


def test_modify_order_cannot_remove_required_levels(tmp_path):
    engine, _, state, _ = make_engine(tmp_path)
    state.apply_snapshot({
        "positions": [],
        "orders": [{
            "order_id": "55", "order_type": "limit", "state": "placed", "instrument": "EURUSD",
            "direction": "buy", "volume": "0.01", "price": "1.05",
            "stop_loss_price": "1.04", "take_profit_price": "1.10",
        }],
    }, now=NOW)
    removed_sl = engine.evaluate("modify_order", {"order_id": "55", "stop_loss_price": None}, now=NOW)
    assert removed_sl["approved"] is False
    assert any("Stop loss is required: it cannot be removed" in reason for reason in removed_sl["reasons"])
    removed_tp = engine.evaluate("modify_order", {"order_id": "55", "take_profit_price": None}, now=NOW)
    assert removed_tp["approved"] is False
    assert any("Take profit is required: it cannot be removed" in reason for reason in removed_tp["reasons"])

    changed = engine.evaluate("modify_order", {"order_id": "55", "price": "1.06"}, now=NOW)
    assert changed["approved"] is True
    changed_tp = engine.evaluate("modify_order", {"order_id": "55", "take_profit_price": "1.15"}, now=NOW)
    assert changed_tp["approved"] is True
    unknown = engine.evaluate("modify_order", {"order_id": "999", "stop_loss_price": None}, now=NOW)
    assert unknown["approved"] is True


def test_status_reports_limits_metrics_and_decisions(tmp_path):
    engine, _, _, _ = make_engine(tmp_path)
    engine.evaluate("open_position", open_payload(), now=NOW)
    status = engine.status(now=NOW)
    assert status["enabled"] is True
    assert status["kill_switch"]["active"] is False
    assert status["limits"]["max_risk_per_trade_pct"] == "1"
    assert status["limits"]["max_positions"] == 5
    assert status["limits"]["max_daily_loss_pct"] == "3"
    assert status["limits"]["require_stop_loss"] is True
    metrics = status["metrics"]
    assert metrics["equity"] == "10000"
    assert metrics["open_positions"] == 0
    assert metrics["pending_orders"] == 0
    assert metrics["daily_loss_pct"] == "0"
    assert metrics["notional_ratio"] == "0"
    assert len(status["decisions"]) == 1
    assert status["decisions"][0]["approved"] is True


def test_status_reports_metric_error_when_account_unavailable(tmp_path):
    def failing_account():
        raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")

    engine, _, _, _ = make_engine(tmp_path, account=failing_account)
    status = engine.status(now=NOW)
    assert status["enabled"] is True
    assert "error" in status["metrics"]
    assert "503" in status["metrics"]["error"]


def test_risk_rejected_carries_decision():
    decision = {"approved": False, "reasons": ["Stop loss is required"], "metrics": {}}
    error = RiskRejected(decision)
    assert error.decision is decision
    assert "Stop loss is required" in str(error)
