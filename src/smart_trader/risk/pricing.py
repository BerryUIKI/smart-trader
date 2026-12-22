"""Decimal price, currency-conversion, margin and position-PnL helpers.

Shared by the pre-trade risk engine and the paper broker so both value positions with
the same documented direct/inverse instrument rules. Cross pairs that would require a
third currency rate return None instead of guessing.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation


def dec(value) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def num(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def quote_price(quote, side: str | None) -> Decimal | None:
    """Ask for buys, bid for sells, midpoint otherwise."""
    if not isinstance(quote, dict):
        return None
    if side == "buy":
        return dec(quote.get("ask"))
    if side == "sell":
        return dec(quote.get("bid"))
    bid, ask = dec(quote.get("bid")), dec(quote.get("ask"))
    if bid is not None and ask is not None:
        return (bid + ask) / Decimal("2")
    return bid if bid is not None else ask


def quote_to_account_rate(instrument: str, side: str | None, conditions: dict, quotes: dict,
                          account_currency: str) -> Decimal | None:
    """Rate converting an instrument's quote currency into the account currency."""
    quote_currency = conditions.get("quote_currency")
    if not account_currency or not quote_currency:
        return None
    if quote_currency == account_currency:
        return Decimal("1")
    if conditions.get("base_currency") == account_currency:
        # quote -> base: Buy selection = 1/bid, Sell selection = 1/ask
        quote = quotes.get(instrument)
        price = dec((quote or {}).get("bid") if side == "buy" else (quote or {}).get("ask"))
        if price is not None and price > 0:
            return Decimal("1") / price
    return None


def margin_rate(instrument: str, side: str | None, conditions: dict, quotes: dict,
                account_currency: str) -> Decimal | None:
    """Rate converting an instrument's margin currency into the account currency."""
    margin_currency = conditions.get("margin_currency") or conditions.get("quote_currency")
    if not account_currency or not margin_currency:
        return None
    if margin_currency == account_currency:
        return Decimal("1")
    quote = quotes.get(instrument)
    if margin_currency == conditions.get("base_currency") and conditions.get("quote_currency") == account_currency:
        rate = quote_price(quote, side)
        return rate if rate is not None and rate > 0 else None
    if margin_currency == conditions.get("quote_currency") and conditions.get("base_currency") == account_currency:
        price = dec((quote or {}).get("bid") if side == "buy" else (quote or {}).get("ask"))
        return Decimal("1") / price if price is not None and price > 0 else None
    return None


def margin_for(instrument: str, volume: Decimal | None, price: Decimal | None, side: str | None,
               conditions: dict, quotes: dict, account_currency: str,
               leverage: Decimal | None) -> Decimal | None:
    """Estimated initial margin: volume * contract_size * margin_rate * margin_percentage."""
    contract_size = dec(conditions.get("contract_size"))
    if contract_size is None or volume is None or price is None:
        return None
    rate = margin_rate(instrument, side, conditions, quotes, account_currency)
    if rate is None:
        return None
    calc_mode = str(conditions.get("calc_mode") or "").lower()
    margin_percent = dec(conditions.get("margin_percent"))
    if calc_mode in ("forex_no_leverage", "cfd"):
        if margin_percent is None:
            return None
        margin_pct = margin_percent / Decimal("100")
    else:  # forex, cfd_leverage and unknown modes use account leverage
        if leverage is None or leverage <= 0:
            return None
        margin_pct = Decimal("1") / leverage
    if calc_mode in ("cfd", "cfd_leverage"):
        return volume * contract_size * price * rate * margin_pct
    return volume * contract_size * rate * margin_pct


def position_profit(instrument: str, side: str, volume, entry_price, exit_price, conditions: dict,
                    quotes: dict, account_currency: str) -> Decimal | None:
    """Gross position profit in the account currency for a buy/sell from entry to exit."""
    contract_size = dec(conditions.get("contract_size"))
    volume_d = dec(volume)
    entry = dec(entry_price)
    exit_d = dec(exit_price)
    if contract_size is None or volume_d is None or entry is None or exit_d is None:
        return None
    if side not in ("buy", "sell"):
        return None
    rate = quote_to_account_rate(instrument, side, conditions, quotes, account_currency)
    if rate is None:
        return None
    move = (exit_d - entry) if side == "buy" else (entry - exit_d)
    return move * contract_size * volume_d * rate
