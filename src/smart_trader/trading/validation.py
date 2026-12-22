"""Order request validation and normalization for the Exness trading endpoints.

Monetary, price and volume values are sent as decimal strings. Validation mirrors the
instrument-level rules described in the API reference: volume must satisfy
`volume_min` / `volume_max` / `volume_step` (aligned to the minimum), and price values
must not use more fractional digits than `point_digits`.
"""
from __future__ import annotations

import re
import uuid
from decimal import Decimal, InvalidOperation

from ..exness.errors import ConfigError

IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9._~-]{5,128}$")
NUMERIC_ID_RE = re.compile(r"^[0-9]{1,20}$")
INSTRUMENT_RE = re.compile(r"^[A-Za-z0-9._-]{1,11}$")
SIDES = ("buy", "sell")
PENDING_ORDER_TYPES = ("limit", "stop")
ORDER_TYPES = ("limit", "stop", "sltp")
MAX_COMMENT_LENGTH = 256


def new_idempotency_key(prefix: str = "st") -> str:
    """Return a fresh idempotency key (5-128 chars from A-Za-z0-9._~-)."""
    clean = re.sub(r"[^A-Za-z0-9._~-]", "", prefix or "")[:24] or "st"
    return f"{clean}-{uuid.uuid4().hex}"


def validate_idempotency_key(key) -> str:
    if not isinstance(key, str) or not IDEMPOTENCY_KEY_RE.fullmatch(key):
        raise ConfigError(
            "Idempotency key must be 5-128 characters from A-Z, a-z, 0-9, '.', '_', '~', '-'"
        )
    return key


def validate_numeric_id(value, field: str) -> str:
    """Validate an unsigned 64-bit identifier serialized as a decimal string."""
    text = "" if value is None else str(value).strip()
    if not NUMERIC_ID_RE.fullmatch(text):
        raise ConfigError(f"{field} must be a positive integer identifier (1-20 digits)")
    return text


def validate_instrument(value) -> str:
    if not isinstance(value, str):
        raise ConfigError("instrument must be a string")
    text = value.strip().upper()
    if not INSTRUMENT_RE.fullmatch(text):
        raise ConfigError(f"Invalid instrument: {value!r}")
    return text


def validate_side(value) -> str:
    if not isinstance(value, str) or value.strip().lower() not in SIDES:
        raise ConfigError("side must be 'buy' or 'sell'")
    return value.strip().lower()


def _to_decimal(value, field: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ConfigError(f"{field} is required")
    text = str(value).strip()
    if not text:
        raise ConfigError(f"{field} is required")
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        raise ConfigError(f"{field} must be a decimal number, got {value!r}") from None
    if not number.is_finite():
        raise ConfigError(f"{field} must be a finite decimal number")
    return number


def decimal_string(value, field: str) -> str:
    """Normalize a number/string into a plain decimal string without exponents or trailing zeros."""
    number = _to_decimal(value, field)
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-0"):
        text = "0"
    return text


def _fraction_digits(text: str) -> int:
    return len(text.split(".", 1)[1]) if "." in text else 0


def _condition_decimal(conditions: dict | None, key: str) -> Decimal | None:
    if not conditions:
        return None
    raw = conditions.get(key)
    if raw is None:
        return None
    try:
        number = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def validate_volume(value, conditions: dict | None = None, field: str = "volume") -> str:
    text = decimal_string(value, field)
    number = Decimal(text)
    if number <= 0:
        raise ConfigError(f"{field} must be greater than 0")
    min_volume = _condition_decimal(conditions, "volume_min")
    max_volume = _condition_decimal(conditions, "volume_max")
    step = _condition_decimal(conditions, "volume_step")
    if min_volume is not None and number < min_volume:
        raise ConfigError(
            f"{field} {text} is below the instrument minimum {conditions.get('volume_min')}"
        )
    if max_volume is not None and number > max_volume:
        raise ConfigError(
            f"{field} {text} exceeds the instrument maximum {conditions.get('volume_max')}"
        )
    if min_volume is not None and step is not None and step > 0 and (number - min_volume) % step != 0:
        raise ConfigError(
            f"{field} {text} must align to the volume step {conditions.get('volume_step')} "
            f"from the minimum {conditions.get('volume_min')}"
        )
    return text


def validate_price(value, conditions: dict | None = None, field: str = "price") -> str:
    text = decimal_string(value, field)
    number = Decimal(text)
    if number <= 0:
        raise ConfigError(f"{field} must be greater than 0")
    point_digits = (conditions or {}).get("point_digits")
    if isinstance(point_digits, int) and not isinstance(point_digits, bool):
        if _fraction_digits(text) > point_digits:
            raise ConfigError(
                f"{field} {text} has more than {point_digits} fractional digits for this instrument"
            )
    return text


def validate_deviation(value) -> str:
    if value is None:
        raise ConfigError("deviation is required")
    text = decimal_string(value, "deviation")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text) or len(text) > 10:
        raise ConfigError("deviation must be a non-negative decimal string with at most 10 characters")
    if Decimal(text) > Decimal("4294967295"):
        raise ConfigError("deviation must not exceed 4294967295 points")
    return text


def validate_comment(value) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError("comment must be a string")
    text = value.strip()
    if len(text) > MAX_COMMENT_LENGTH:
        raise ConfigError(f"comment must be at most {MAX_COMMENT_LENGTH} characters")
    return text or None


def _reject_unknown(payload: dict, allowed: set[str]) -> None:
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ConfigError(f"Unknown field(s): {', '.join(unknown)}")


def _add_sltp(body: dict, payload: dict, conditions: dict | None) -> None:
    for key in ("stop_loss_price", "take_profit_price"):
        if payload.get(key) is not None:
            body[key] = validate_price(payload[key], conditions, key)


def build_open_position_body(payload: dict, conditions: dict | None = None) -> dict:
    """Validate an open-position (market execution) request body."""
    if not isinstance(payload, dict):
        raise ConfigError("Request body must be a JSON object")
    _reject_unknown(payload, {
        "instrument", "side", "volume", "price", "deviation",
        "stop_loss_price", "take_profit_price", "comment",
    })
    body = {
        "instrument": validate_instrument(payload.get("instrument")),
        "side": validate_side(payload.get("side")),
        "volume": validate_volume(payload.get("volume"), conditions),
    }
    if payload.get("price") is not None:
        body["price"] = validate_price(payload["price"], conditions, "price")
    if payload.get("deviation") is not None:
        body["deviation"] = validate_deviation(payload["deviation"])
    _add_sltp(body, payload, conditions)
    comment = validate_comment(payload.get("comment"))
    if comment is not None:
        body["comment"] = comment
    return body


def build_pending_order_body(payload: dict, conditions: dict | None = None) -> dict:
    """Validate a pending order request body (`limit`, `stop` or `sltp`)."""
    if not isinstance(payload, dict):
        raise ConfigError("Request body must be a JSON object")
    raw_type = payload.get("type")
    order_type = raw_type.strip().lower() if isinstance(raw_type, str) else ""
    if order_type not in ORDER_TYPES:
        raise ConfigError("type must be 'limit', 'stop', or 'sltp'")
    if order_type == "sltp":
        _reject_unknown(payload, {"type", "position_id", "stop_loss_price", "take_profit_price", "comment"})
        body: dict = {
            "position_id": validate_numeric_id(payload.get("position_id"), "position_id"),
            "type": "sltp",
        }
        if payload.get("stop_loss_price") is None and payload.get("take_profit_price") is None:
            raise ConfigError("An SLTP order needs stop_loss_price and/or take_profit_price")
        _add_sltp(body, payload, conditions)
        comment = validate_comment(payload.get("comment"))
        if comment is not None:
            body["comment"] = comment
        return body

    _reject_unknown(payload, {
        "instrument", "side", "type", "volume", "price",
        "stop_loss_price", "take_profit_price", "comment",
    })
    if payload.get("price") is None:
        raise ConfigError("price is required for a limit or stop order")
    body = {
        "instrument": validate_instrument(payload.get("instrument")),
        "side": validate_side(payload.get("side")),
        "type": order_type,
        "volume": validate_volume(payload.get("volume"), conditions),
        "price": validate_price(payload["price"], conditions, "price"),
    }
    _add_sltp(body, payload, conditions)
    comment = validate_comment(payload.get("comment"))
    if comment is not None:
        body["comment"] = comment
    return body


def build_modify_order_body(payload: dict, conditions: dict | None = None) -> dict:
    """Validate a modify-order body. Omitted fields stay unchanged; `null` removes SL/TP."""
    if not isinstance(payload, dict):
        raise ConfigError("Request body must be a JSON object")
    _reject_unknown(payload, {"price", "stop_loss_price", "take_profit_price", "comment"})
    body: dict = {}
    if "price" in payload:
        if payload["price"] is None:
            raise ConfigError("price cannot be null")
        body["price"] = validate_price(payload["price"], conditions, "price")
    for key in ("stop_loss_price", "take_profit_price"):
        if key in payload:
            body[key] = None if payload[key] is None else validate_price(payload[key], conditions, key)
    comment = validate_comment(payload.get("comment"))
    if comment is not None:
        body["comment"] = comment
    if not any(key in body for key in ("price", "stop_loss_price", "take_profit_price")):
        raise ConfigError("Provide at least one of price, stop_loss_price, or take_profit_price")
    return body


def build_close_position_params(volume=None, price=None, deviation=None, close_by_position_id=None,
                                conditions: dict | None = None) -> dict:
    """Validate close-position query parameters."""
    params: dict[str, str] = {}
    if close_by_position_id is not None:
        params["close_by_position_id"] = validate_numeric_id(close_by_position_id, "close_by_position_id")
    if volume is not None:
        text = decimal_string(volume, "volume")
        number = Decimal(text)
        if number < 0:
            raise ConfigError("volume must not be negative")
        if number == 0 and "close_by_position_id" not in params:
            raise ConfigError("volume must be greater than 0 unless close_by_position_id is provided")
        params["volume"] = text
    if price is not None:
        params["price"] = validate_price(price, conditions, "price")
    if deviation is not None:
        params["deviation"] = validate_deviation(deviation)
    return params
