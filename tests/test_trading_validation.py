import re

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.trading.validation import (
    build_close_position_params,
    build_modify_order_body,
    build_open_position_body,
    build_pending_order_body,
    new_idempotency_key,
    validate_deviation,
    validate_idempotency_key,
    validate_instrument,
    validate_numeric_id,
    validate_price,
    validate_volume,
)

CONDITIONS = {
    "point_digits": 5,
    "volume_min": "0.01",
    "volume_max": "200",
    "volume_step": "0.01",
}


def test_new_idempotency_key_matches_api_pattern():
    key = new_idempotency_key("st-open")
    assert key.startswith("st-open-")
    assert re.fullmatch(r"[A-Za-z0-9._~-]{5,128}", key)
    cleaned = new_idempotency_key("bad prefix!")
    assert re.fullmatch(r"[A-Za-z0-9._~-]{5,128}", cleaned)
    assert new_idempotency_key("").startswith("st-")


def test_validate_idempotency_key():
    assert validate_idempotency_key("abcde") == "abcde"
    assert validate_idempotency_key("A1._~-z") == "A1._~-z"
    for bad in ("abcd", "abc def", "key/slash", "k" * 129, None, 12345):
        with pytest.raises(ConfigError):
            validate_idempotency_key(bad)


def test_validate_ids_and_instrument():
    assert validate_numeric_id("1234567890", "order_id") == "1234567890"
    assert validate_numeric_id(42, "position_id") == "42"
    for bad in ("", "abc", "-1", "1" * 21, None):
        with pytest.raises(ConfigError):
            validate_numeric_id(bad, "order_id")
    assert validate_instrument(" eurusd ") == "EURUSD"
    assert validate_instrument("XAUUSD") == "XAUUSD"
    for bad in ("", "EUR USD", "TOO-LONG-SYMBOL", None):
        with pytest.raises(ConfigError):
            validate_instrument(bad)


def test_validate_volume_rules():
    assert validate_volume("0.01", CONDITIONS) == "0.01"
    assert validate_volume(0.02, CONDITIONS) == "0.02"
    assert validate_volume("1.000", CONDITIONS) == "1"
    assert validate_volume("200", CONDITIONS) == "200"
    with pytest.raises(ConfigError, match="below the instrument minimum"):
        validate_volume("0.001", CONDITIONS)
    with pytest.raises(ConfigError, match="exceeds the instrument maximum"):
        validate_volume("200.01", CONDITIONS)
    with pytest.raises(ConfigError, match="volume step"):
        validate_volume("0.015", CONDITIONS)
    for bad in ("0", "-0.01", "abc", None, True):
        with pytest.raises(ConfigError):
            validate_volume(bad, CONDITIONS)
    # Without conditions only positivity is enforced.
    assert validate_volume("0.0001", None) == "0.0001"


def test_validate_price_and_deviation():
    assert validate_price("1.08340", CONDITIONS) == "1.0834"
    assert validate_price(1.5, CONDITIONS) == "1.5"
    assert validate_price("1", CONDITIONS) == "1"
    with pytest.raises(ConfigError, match="fractional digits"):
        validate_price("1.083405", CONDITIONS)
    with pytest.raises(ConfigError, match="fractional digits"):
        validate_price("1.2345", {"point_digits": 3})
    for bad in ("0", "-1", "abc", None):
        with pytest.raises(ConfigError):
            validate_price(bad, CONDITIONS)

    assert validate_deviation("2.0") == "2"
    assert validate_deviation(2) == "2"
    assert validate_deviation("4294967295") == "4294967295"
    for bad in ("4294967296", "12345678901", "-1", "1.2.3", "abc", None):
        with pytest.raises(ConfigError):
            validate_deviation(bad)


def test_build_open_position_body():
    body = build_open_position_body({
        "instrument": " eurusd ",
        "side": "BUY",
        "volume": 0.01,
        "stop_loss_price": "1.0700",
        "take_profit_price": "1.2000",
        "comment": "  entry  ",
    }, CONDITIONS)
    assert body == {
        "instrument": "EURUSD",
        "side": "buy",
        "volume": "0.01",
        "stop_loss_price": "1.07",
        "take_profit_price": "1.2",
        "comment": "entry",
    }
    minimal = build_open_position_body({"instrument": "XAUUSD", "side": "sell", "volume": "0.01"}, None)
    assert minimal == {"instrument": "XAUUSD", "side": "sell", "volume": "0.01"}
    with pytest.raises(ConfigError, match="Unknown field"):
        build_open_position_body({"instrument": "EURUSD", "side": "buy", "volume": "0.01", "type": "limit"})
    with pytest.raises(ConfigError, match="side"):
        build_open_position_body({"instrument": "EURUSD", "side": "long", "volume": "0.01"})
    with pytest.raises(ConfigError, match="comment"):
        build_open_position_body({"instrument": "EURUSD", "side": "buy", "volume": "0.01", "comment": "x" * 300})


def test_build_pending_order_body():
    limit = build_pending_order_body({
        "type": "limit", "instrument": "EURUSD", "side": "sell", "volume": "0.02",
        "price": "1.20000", "take_profit_price": "1.1000",
    }, CONDITIONS)
    assert limit == {
        "instrument": "EURUSD", "side": "sell", "type": "limit", "volume": "0.02",
        "price": "1.2", "take_profit_price": "1.1",
    }
    stop = build_pending_order_body({
        "type": "stop", "instrument": "EURUSD", "side": "buy", "volume": "0.01", "price": "1.2",
    }, CONDITIONS)
    assert stop["type"] == "stop"
    with pytest.raises(ConfigError, match="price is required"):
        build_pending_order_body({"type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.01"}, CONDITIONS)
    with pytest.raises(ConfigError, match="type"):
        build_pending_order_body({"type": "market", "instrument": "EURUSD", "side": "buy", "volume": "0.01", "price": "1.2"}, CONDITIONS)
    with pytest.raises(ConfigError, match="Unknown field"):
        build_pending_order_body({"type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.01", "price": "1.2", "position_id": "1"}, CONDITIONS)

    sltp = build_pending_order_body({"type": "sltp", "position_id": "77", "stop_loss_price": "1.05"}, CONDITIONS)
    assert sltp == {"position_id": "77", "type": "sltp", "stop_loss_price": "1.05"}
    with pytest.raises(ConfigError, match="stop_loss_price"):
        build_pending_order_body({"type": "sltp", "position_id": "77"}, CONDITIONS)
    with pytest.raises(ConfigError, match="position_id"):
        build_pending_order_body({"type": "sltp", "stop_loss_price": "1.05"}, CONDITIONS)


def test_build_modify_order_body():
    assert build_modify_order_body({"price": 1.1}, CONDITIONS) == {"price": "1.1"}
    assert build_modify_order_body({"stop_loss_price": None}, CONDITIONS) == {"stop_loss_price": None}
    body = build_modify_order_body(
        {"price": "1.0834", "stop_loss_price": "1.05", "take_profit_price": None}, CONDITIONS
    )
    assert body == {"price": "1.0834", "stop_loss_price": "1.05", "take_profit_price": None}
    with pytest.raises(ConfigError, match="at least one"):
        build_modify_order_body({}, CONDITIONS)
    with pytest.raises(ConfigError, match="at least one"):
        build_modify_order_body({"comment": "only a comment"}, CONDITIONS)
    with pytest.raises(ConfigError, match="price cannot be null"):
        build_modify_order_body({"price": None}, CONDITIONS)
    with pytest.raises(ConfigError, match="Unknown field"):
        build_modify_order_body({"volume": "0.01"}, CONDITIONS)


def test_build_close_position_params():
    params = build_close_position_params(
        volume="0.5", price="1.08340", deviation=2, conditions=CONDITIONS,
    )
    assert params == {"volume": "0.5", "price": "1.0834", "deviation": "2"}
    close_by = build_close_position_params(volume="0", close_by_position_id="88")
    assert close_by == {"close_by_position_id": "88", "volume": "0"}
    with pytest.raises(ConfigError, match="greater than 0"):
        build_close_position_params(volume="0")
    with pytest.raises(ConfigError, match="negative"):
        build_close_position_params(volume="-0.1")
    with pytest.raises(ConfigError, match="close_by_position_id"):
        build_close_position_params(close_by_position_id="abc")
    with pytest.raises(ConfigError, match="fractional digits"):
        build_close_position_params(price="1.083405", conditions=CONDITIONS)
