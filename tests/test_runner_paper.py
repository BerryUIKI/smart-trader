from decimal import Decimal

from smart_trader.runner.paper import PaperBroker
from smart_trader.trading.validation import build_open_position_body

NOW = 1_800_000_000.0

CONDITIONS = {
    "EURUSD": {
        "instrument": "EURUSD", "base_currency": "EUR", "quote_currency": "USD",
        "margin_currency": "EUR", "calc_mode": "forex", "contract_size": "100000",
        "margin_percent": "1", "point_digits": 5, "volume_min": "0.01", "volume_step": "0.01",
        "volume_max": "100", "trade_mode": "enabled",
    },
    "USDJPY": {
        "instrument": "USDJPY", "base_currency": "USD", "quote_currency": "JPY",
        "margin_currency": "USD", "calc_mode": "forex", "contract_size": "100000",
        "margin_percent": "1", "point_digits": 3, "volume_min": "0.01", "volume_step": "0.01",
        "volume_max": "100", "trade_mode": "enabled",
    },
}


class FakeCatalog:
    def conditions(self, instrument, refresh=False):
        return dict(CONDITIONS[instrument])


def make_broker(tmp_path, quotes, *, initial="10000"):
    return PaperBroker(
        tmp_path / "runner.sqlite",
        initial_balance=Decimal(initial), currency="USD", leverage=Decimal("2000"),
        catalog=FakeCatalog(), quotes_provider=lambda: quotes, clock=lambda: NOW,
    )


def eurusd_body(**overrides):
    payload = {
        "instrument": "EURUSD", "side": "buy", "volume": "0.1",
        "stop_loss_price": "1.0900", "take_profit_price": "1.1200",
    }
    payload.update(overrides)
    return build_open_position_body(payload, CONDITIONS["EURUSD"])


def test_place_market_idempotency_and_close(tmp_path):
    quotes = {"EURUSD": {"bid": 1.1000, "ask": 1.1002, "received_at": NOW}}
    broker = make_broker(tmp_path, quotes)
    body = eurusd_body()
    opened = broker.place_market(
        strategy="EURUSD:H1:test", body=body, quote=quotes["EURUSD"],
        conditions=CONDITIONS["EURUSD"], client_request_id="run-key-1", now=NOW,
    )
    assert opened["duplicate"] is False
    assert opened["fill_price"] == "1.1002"
    assert opened["side"] == "buy"
    assert opened["stop_loss_price"] == "1.09"
    assert broker.open_position_for("EURUSD:H1:test", "EURUSD")["position_id"] == opened["position_id"]

    # Same idempotency key returns the existing position without opening another.
    duplicate = broker.place_market(
        strategy="EURUSD:H1:test", body=body, quote=quotes["EURUSD"],
        conditions=CONDITIONS["EURUSD"], client_request_id="run-key-1", now=NOW + 1,
    )
    assert duplicate["duplicate"] is True
    assert duplicate["position_id"] == opened["position_id"]
    assert len(broker.positions()) == 1

    summary = broker.account_summary()
    assert summary["account"]["currency"] == "USD"
    assert summary["account"]["account_id"] == "PAPER"
    assert summary["account_state"]["balance"] == "10000"
    # Unrealized at bid 1.1000: (1.1000 - 1.1002) * 100000 * 0.1 = -2
    assert summary["account_state"]["equity"] == "9998"
    assert Decimal(summary["account_state"]["used_margin"]) == Decimal("5.501")
    position = summary["positions"][0]
    assert position["unrealized_profit"] == "-2"
    assert position["direction"] == "buy"

    quotes["EURUSD"] = {"bid": 1.1100, "ask": 1.1102, "received_at": NOW + 2}
    closed = broker.close_position(
        opened["position_id"], quote=quotes["EURUSD"], conditions=CONDITIONS["EURUSD"],
        client_request_id="run-close-1", reason="signal", now=NOW + 2,
    )
    assert closed["duplicate"] is False
    assert closed["exit_price"] == "1.11"
    assert closed["profit"] == "98"
    assert closed["close_reason"] == "signal"
    assert broker.positions() == []
    assert broker.account_state()["balance"] == "10098"
    assert broker.account_state()["equity"] == "10098"

    # Closing again is idempotent and does not create a second close deal.
    again = broker.close_position(opened["position_id"], now=NOW + 3)
    assert again["duplicate"] is True
    deals = broker.deals(10)
    assert [deal["kind"] for deal in deals] == ["close", "open"]
    assert deals[0]["profit"] == "98"

    stats = broker.stats(now=NOW + 3)
    assert stats["trades"] == 1
    assert stats["wins"] == 1 and stats["losses"] == 0
    assert stats["realized_pnl"] == "98"
    assert stats["total_return_pct"] == "0.98"
    assert stats["win_rate_pct"] == "100"
    assert stats["max_drawdown_pct"] == "0"
    assert stats["open_positions"] == 0


def test_mark_to_market_stop_loss_and_take_profit(tmp_path):
    quotes = {"EURUSD": {"bid": 1.1000, "ask": 1.1002, "received_at": NOW}}
    broker = make_broker(tmp_path, quotes)
    long_pos = broker.place_market(
        strategy="long", body=eurusd_body(), quote=quotes["EURUSD"],
        conditions=CONDITIONS["EURUSD"], client_request_id="key-long", now=NOW,
    )
    assert broker.mark_to_market(now=NOW + 1) == []  # quote still inside SL/TP

    quotes["EURUSD"] = {"bid": 1.0899, "ask": 1.0900, "received_at": NOW + 2}
    events = broker.mark_to_market(now=NOW + 2)
    assert len(events) == 1
    event = events[0]
    assert event["position_id"] == long_pos["position_id"]
    assert event["close_reason"] == "stop_loss"
    assert event["exit_price"] == "1.0899"  # long exits at the bid
    assert event["profit"] == "-103"  # (1.0899 - 1.1002) * 100000 * 0.1
    assert broker.positions() == []
    assert broker.account_state()["balance"] == "9897"
    assert broker.record_equity(now=NOW + 2) is True
    assert broker.stats(now=NOW + 2)["losses"] == 1
    assert broker.stats(now=NOW + 2)["max_drawdown_pct"] == "-1.03"

    short_body = eurusd_body(side="sell", stop_loss_price="1.1100", take_profit_price="1.0800")
    quotes["EURUSD"] = {"bid": 1.1000, "ask": 1.1002, "received_at": NOW + 3}
    short_pos = broker.place_market(
        strategy="short", body=short_body, quote=quotes["EURUSD"],
        conditions=CONDITIONS["EURUSD"], client_request_id="key-short", now=NOW + 3,
    )
    assert short_pos["fill_price"] == "1.1"  # short fills at the bid
    quotes["EURUSD"] = {"bid": 1.0798, "ask": 1.0799, "received_at": NOW + 4}
    events = broker.mark_to_market(now=NOW + 4)
    assert len(events) == 1
    assert events[0]["close_reason"] == "take_profit"
    assert events[0]["exit_price"] == "1.0799"  # short exits at the ask
    assert events[0]["profit"] == "201"  # (1.1000 - 1.0799) * 100000 * 0.1
    assert broker.account_state()["balance"] == "10098"


def test_profit_conversion_for_usdjpy(tmp_path):
    quotes = {"USDJPY": {"bid": 150.00, "ask": 150.02, "received_at": NOW}}
    broker = make_broker(tmp_path, quotes)
    body = build_open_position_body({
        "instrument": "USDJPY", "side": "buy", "volume": "0.1",
        "stop_loss_price": "149.00", "take_profit_price": "153.00",
    }, CONDITIONS["USDJPY"])
    opened = broker.place_market(
        strategy="jpy", body=body, quote=quotes["USDJPY"],
        conditions=CONDITIONS["USDJPY"], client_request_id="key-jpy", now=NOW,
    )
    assert opened["fill_price"] == "150.02"
    quotes["USDJPY"] = {"bid": 151.00, "ask": 151.02, "received_at": NOW + 1}
    closed = broker.close_position(
        opened["position_id"], quote=quotes["USDJPY"], conditions=CONDITIONS["USDJPY"],
        client_request_id="key-jpy-close", now=NOW + 1,
    )
    # (151.00 - 150.02) * 100000 * 0.1 = 9800 JPY; converted at 1/151.00 = ~64.90 USD.
    profit = Decimal(closed["profit"])
    assert Decimal("64.89") < profit < Decimal("64.91")
    stats = broker.stats(now=NOW + 1)
    assert stats["currency"] == "USD"
    assert stats["trades"] == 1 and stats["wins"] == 1


def test_equity_snapshots_cadence_reset_and_errors(tmp_path):
    quotes = {"EURUSD": {"bid": 1.1000, "ask": 1.1002, "received_at": NOW}}
    broker = make_broker(tmp_path, quotes)
    assert broker.record_equity(now=1000.0) is True
    assert broker.record_equity(now=1030.0, min_interval=60.0) is False
    assert broker.record_equity(now=1060.0, min_interval=60.0) is True
    curve = broker.equity_curve()
    assert [item["ts"] for item in curve] == [1000.0, 1060.0]

    broker.place_market(
        strategy="x", body=eurusd_body(), quote=quotes["EURUSD"],
        conditions=CONDITIONS["EURUSD"], client_request_id="key-x", now=NOW + 5,
    )
    try:
        broker.close_position("999", now=NOW + 6)
        assert False, "expected ConfigError"
    except Exception as error:
        assert "Unknown paper position" in str(error)
    try:
        broker.close_position("1", quote={"bid": 0, "ask": 0}, conditions=CONDITIONS["EURUSD"], now=NOW + 6)
        assert False, "expected ConfigError"
    except Exception as error:
        assert "No quote available" in str(error)

    broker.reset()
    assert broker.positions() == []
    assert broker.deals() == []
    assert broker.equity_curve() == []
    assert broker.account_state()["balance"] == "10000"
    assert broker.stats(now=NOW)["trades"] == 0
    assert broker.stats(now=NOW)["total_return_pct"] == "0"
