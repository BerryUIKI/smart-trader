"""Pre-trade risk gates evaluated before any order or position mutation is submitted.

All new exposure (market opens and pending limit/stop orders) is checked against
configurable limits: kill switch, stop-loss/take-profit requirements, per-trade risk,
position and pending-order counts, notional exposure, estimated margin usage, daily
loss, quote freshness, and account/instrument trading restrictions. Reducing actions
(close position, cancel order, SLTP attachment) are always allowed and still audited;
order modifications stay allowed unless they would remove a required SL/TP.

Every decision is recorded in `RiskAuditLog`. Decimal arithmetic is used throughout.
Conversion of quote/margin currency into the account currency follows the documented
direct/inverse rules for the instrument itself; cross pairs that would need a third
rate are reported as unconvertible instead of guessed.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Callable

from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from .audit import RiskAuditLog
from .config import RiskSettings

RISK_ACTIONS = ("open_position", "place_order")
ALWAYS_ALLOWED = ("close_position", "cancel_order", "sltp_order")


def _dec(value) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def _num(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _pct(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))}%"


def _error_text(error: Exception) -> str:
    if isinstance(error, ApiError):
        return format_api_error(error)
    return str(error)


class RiskRejected(ConfigError):
    """Raised when a risk gate rejects a trading intent; carries the decision dict."""

    def __init__(self, decision: dict):
        self.decision = decision
        reasons = decision.get("reasons") or ["Risk check rejected"]
        super().__init__("Risk check rejected: " + "; ".join(str(reason) for reason in reasons))


class RiskEngine:
    def __init__(self, settings: RiskSettings, *, catalog, quotes_provider: Callable[[], dict],
                 state, account_provider: Callable[[], dict], audit: RiskAuditLog,
                 clock: Callable[[], float] = time.time):
        self.settings = settings
        self.catalog = catalog
        self.quotes_provider = quotes_provider
        self.state = state
        self.account_provider = account_provider
        self.audit = audit
        self.clock = clock

    # -- kill switch -------------------------------------------------------
    def kill_switch_active(self) -> bool:
        try:
            return self.settings.kill_switch_file.exists()
        except OSError:
            return True  # fail closed when the switch file cannot be checked

    def kill_switch_info(self) -> dict:
        path = self.settings.kill_switch_file
        active = self.kill_switch_active()
        reason = None
        if active:
            try:
                text = path.read_text(encoding="utf-8").strip()
            except OSError:
                text = ""
            if text:
                try:
                    parsed = json.loads(text)
                except ValueError:
                    parsed = None
                if isinstance(parsed, dict):
                    reason = parsed.get("reason") or parsed.get("at")
                else:
                    reason = text[:200]
        return {"active": active, "file": str(path), "reason": reason}

    def set_kill_switch(self, active: bool, reason: str | None = None) -> dict:
        path = self.settings.kill_switch_file
        try:
            if active:
                path.parent.mkdir(parents=True, exist_ok=True)
                payload = {
                    "active": True,
                    "at": datetime.fromtimestamp(self.clock(), timezone.utc).isoformat(),
                    "reason": reason or "manual",
                }
                path.write_text(json.dumps(payload), encoding="utf-8")
            else:
                path.unlink(missing_ok=True)
        except OSError as error:
            raise ConfigError(f"Could not update the kill switch file {path}: {error}") from error
        return self.kill_switch_info()

    # -- context -----------------------------------------------------------
    def _quotes(self) -> dict:
        data = self.quotes_provider() or {}
        if isinstance(data, dict) and isinstance(data.get("quotes"), dict):
            data = data["quotes"]
        return data if isinstance(data, dict) else {}

    def _context(self) -> dict:
        summary = self.account_provider() or {}
        account = summary.get("account") if isinstance(summary.get("account"), dict) else {}
        acct = dict(summary.get("account_state") or {}) if isinstance(summary.get("account_state"), dict) else {}
        positions = list(summary.get("positions") or [])
        orders = list(summary.get("orders") or [])
        snap = self.state.snapshot() if self.state is not None else {}
        if (snap.get("feed") or {}).get("snapshot_at"):
            positions = list(snap.get("positions") or [])
            orders = list(snap.get("orders") or [])
            if isinstance(snap.get("account_state"), dict):
                acct = dict(snap["account_state"])
        equity = _dec(acct.get("equity")) or Decimal("0")
        balance = _dec(acct.get("balance"))
        used = _dec(acct.get("used_margin")) or Decimal("0")
        leverage = _dec(account.get("leverage")) or _dec(acct.get("leverage"))
        return {
            "account": account,
            "equity": equity,
            "balance": balance if balance is not None else equity,
            "used_margin": used,
            "leverage": leverage,
            "currency": str(account.get("currency") or ""),
            "account_status": str(account.get("account_status") or "active").lower(),
            "trade_mode": str(account.get("trade_mode") or "enabled").lower(),
            "positions": positions,
            "orders": orders,
        }

    @staticmethod
    def _quote_price(quote, side: str | None) -> Decimal | None:
        if not isinstance(quote, dict):
            return None
        if side == "buy":
            return _dec(quote.get("ask"))
        if side == "sell":
            return _dec(quote.get("bid"))
        bid, ask = _dec(quote.get("bid")), _dec(quote.get("ask"))
        if bid is not None and ask is not None:
            return (bid + ask) / Decimal("2")
        return bid if bid is not None else ask

    def _quote_to_account_rate(self, instrument: str, side: str | None, conditions: dict,
                               quotes: dict, account_currency: str) -> Decimal | None:
        quote_currency = conditions.get("quote_currency")
        if not account_currency or not quote_currency:
            return None
        if quote_currency == account_currency:
            return Decimal("1")
        if conditions.get("base_currency") == account_currency:
            # quote -> base: Buy selection = 1/bid, Sell selection = 1/ask
            quote = quotes.get(instrument)
            price = _dec((quote or {}).get("bid") if side == "buy" else (quote or {}).get("ask"))
            if price is not None and price > 0:
                return Decimal("1") / price
        return None

    def _margin_rate(self, instrument: str, side: str | None, conditions: dict, quotes: dict,
                     account_currency: str) -> Decimal | None:
        margin_currency = conditions.get("margin_currency") or conditions.get("quote_currency")
        if not account_currency or not margin_currency:
            return None
        if margin_currency == account_currency:
            return Decimal("1")
        quote = quotes.get(instrument)
        if margin_currency == conditions.get("base_currency") and conditions.get("quote_currency") == account_currency:
            rate = self._quote_price(quote, side)
            return rate if rate is not None and rate > 0 else None
        if margin_currency == conditions.get("quote_currency") and conditions.get("base_currency") == account_currency:
            price = _dec((quote or {}).get("bid") if side == "buy" else (quote or {}).get("ask"))
            return Decimal("1") / price if price is not None and price > 0 else None
        return None

    def _margin_for(self, instrument: str, volume: Decimal, price: Decimal, side: str | None,
                    conditions: dict, quotes: dict, account_currency: str, leverage: Decimal | None) -> Decimal | None:
        contract_size = _dec(conditions.get("contract_size"))
        if contract_size is None or volume is None or price is None:
            return None
        margin_rate = self._margin_rate(instrument, side, conditions, quotes, account_currency)
        if margin_rate is None:
            return None
        calc_mode = str(conditions.get("calc_mode") or "").lower()
        margin_percent = _dec(conditions.get("margin_percent"))
        if calc_mode in ("forex_no_leverage", "cfd"):
            if margin_percent is None:
                return None
            margin_pct = margin_percent / Decimal("100")
        else:  # forex, cfd_leverage and unknown modes use account leverage
            if leverage is None or leverage <= 0:
                return None
            margin_pct = Decimal("1") / leverage
        if calc_mode in ("cfd", "cfd_leverage"):
            return volume * contract_size * price * margin_rate * margin_pct
        return volume * contract_size * margin_rate * margin_pct

    def _positions_notional(self, positions: list[dict], quotes: dict, account_currency: str) -> tuple[Decimal, bool]:
        total = Decimal("0")
        complete = True
        for position in positions:
            instrument = str(position.get("instrument") or "")
            try:
                conditions = self.catalog.conditions(instrument) if (self.catalog is not None and instrument) else None
            except (ApiError, TransportError):
                conditions = None
            if not isinstance(conditions, dict):
                complete = False
                continue
            volume = _dec(position.get("volume"))
            contract_size = _dec(conditions.get("contract_size"))
            price = self._quote_price(quotes.get(instrument), None)
            rate = self._quote_to_account_rate(instrument, None, conditions, quotes, account_currency)
            if volume is None or contract_size is None or price is None or rate is None:
                complete = False
                continue
            total += volume * contract_size * price * rate
        return total, complete

    def _daily_metrics(self, ctx: dict, now: float) -> tuple[str, Decimal, Decimal]:
        day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
        key = f"daily:{day}"
        equity = ctx["equity"]
        anchor = self.audit.get_state(key)
        anchor_equity = _dec((anchor or {}).get("equity")) or Decimal("0")
        if anchor is None or anchor_equity <= 0:
            anchor_equity = equity
            if equity > 0:
                self.audit.set_state(key, {"day": day, "equity": _num(equity), "balance": _num(ctx["balance"])}, now=now)
        loss_pct = Decimal("0")
        if anchor_equity > 0:
            loss_pct = (anchor_equity - equity) / anchor_equity * Decimal("100")
        return day, anchor_equity, loss_pct

    # -- checks ------------------------------------------------------------
    def _modify_reasons(self, payload: dict) -> list[str]:
        reasons: list[str] = []
        order_id = str(payload.get("order_id") or "")
        existing = None
        if self.state is not None and order_id:
            for order in self.state.snapshot().get("orders", []):
                if str(order.get("order_id")) == order_id:
                    existing = order
                    break
        if existing is not None:
            if self.settings.require_stop_loss:
                sl = payload["stop_loss_price"] if "stop_loss_price" in payload else existing.get("stop_loss_price")
                if not sl:
                    reasons.append("Stop loss is required: it cannot be removed while the risk gate requires one")
            if self.settings.require_take_profit:
                tp = payload["take_profit_price"] if "take_profit_price" in payload else existing.get("take_profit_price")
                if not tp:
                    reasons.append("Take profit is required: it cannot be removed while the risk gate requires one")
        return reasons

    def _check_new_exposure(self, action: str, payload: dict, now: float) -> tuple[list[str], dict]:
        reasons: list[str] = []
        metrics: dict = {}

        def add(message: str) -> None:
            if message not in reasons:
                reasons.append(message)

        if self.kill_switch_active():
            add("Kill switch is active: new orders are blocked")
        try:
            ctx = self._context()
        except (ApiError, TransportError) as error:
            add(f"Risk data unavailable: {_error_text(error)}")
            return reasons, metrics
        quotes = self._quotes()
        instrument = str(payload.get("instrument") or "")
        side = str(payload.get("side") or "").lower()
        volume = _dec(payload.get("volume"))
        requested_price = _dec(payload.get("price"))
        equity = ctx["equity"]
        used = ctx["used_margin"]
        free = equity - used
        metrics.update({
            "equity": _num(equity),
            "balance": _num(ctx["balance"]),
            "used_margin": _num(used),
            "free_margin": _num(free),
        })
        if ctx["trade_mode"] != "enabled":
            add("Account trading is disabled")
        if ctx["account_status"] == "close_only":
            add("Account is close-only: new positions and pending orders are blocked")

        conditions: dict = {}
        if self.catalog is not None and instrument:
            try:
                raw = self.catalog.conditions(instrument)
                conditions = raw if isinstance(raw, dict) else {}
            except (ApiError, TransportError) as error:
                add(f"Instrument conditions unavailable for {instrument}: {_error_text(error)}")
        if not conditions:
            add(f"Instrument conditions unavailable for {instrument or '?'}")
        elif str(conditions.get("trade_mode") or "").lower() == "trading_disabled":
            add(f"Trading is disabled for {instrument}")

        quote = quotes.get(instrument) if isinstance(quotes, dict) else None
        market_price = self._quote_price(quote, side)
        if not isinstance(quote, dict):
            add(f"No quote available for {instrument or '?'}")
            metrics["quote_age_s"] = None
        else:
            received = _dec(quote.get("received_at"))
            if received is not None:
                age = Decimal(str(now)) - received
                metrics["quote_age_s"] = _num(age)
                limit_age = Decimal(str(self.settings.max_quote_age_s))
                if self.settings.max_quote_age_s > 0 and age > limit_age:
                    add(f"Quote for {instrument} is stale ({_num(age)}s old, limit {self.settings.max_quote_age_s:g}s)")
        entry = market_price if action == "open_position" else (requested_price if requested_price is not None else market_price)

        sl = _dec(payload.get("stop_loss_price"))
        tp = _dec(payload.get("take_profit_price"))
        if self.settings.require_stop_loss and sl is None:
            add("Stop loss is required")
        if self.settings.require_take_profit and tp is None:
            add("Take profit is required")
        if entry is not None and side in ("buy", "sell"):
            if sl is not None:
                if side == "buy" and sl >= entry:
                    add("Stop loss must be below the entry price for a buy order")
                if side == "sell" and sl <= entry:
                    add("Stop loss must be above the entry price for a sell order")
            if tp is not None:
                if side == "buy" and tp <= entry:
                    add("Take profit must be above the entry price for a buy order")
                if side == "sell" and tp >= entry:
                    add("Take profit must be below the entry price for a sell order")

        contract_size = _dec(conditions.get("contract_size"))
        quote_rate = self._quote_to_account_rate(instrument, side, conditions, quotes, ctx["currency"])
        if self.settings.max_risk_per_trade_pct > 0 and sl is not None and entry is not None and volume is not None:
            if contract_size is None:
                add(f"Cannot compute trade risk: contract size is unavailable for {instrument}")
            elif quote_rate is None:
                add(f"Cannot convert {instrument} risk into account currency {ctx['currency'] or '?'}")
            else:
                risk_amount = volume * contract_size * abs(entry - sl) * quote_rate
                metrics["risk_amount"] = _num(risk_amount)
                if equity <= 0:
                    add("Account equity is not positive")
                else:
                    risk_pct = risk_amount / equity * Decimal("100")
                    metrics["risk_per_trade_pct"] = _num(risk_pct)
                    if risk_pct > self.settings.max_risk_per_trade_pct:
                        add(f"Risk per trade {_pct(risk_pct)} exceeds the {_pct(self.settings.max_risk_per_trade_pct)} limit")

        positions = [item for item in ctx["positions"] if isinstance(item, dict)]
        pending_orders = [
            item for item in ctx["orders"]
            if isinstance(item, dict) and str(item.get("order_type") or "").lower() != "sltp"
        ]
        instrument_equivalent = len([p for p in positions if str(p.get("instrument")) == instrument]) + len(
            [o for o in pending_orders if str(o.get("instrument")) == instrument]
        )
        metrics.update({
            "open_positions": len(positions),
            "pending_orders": len(pending_orders),
            "instrument_positions_or_orders": instrument_equivalent,
        })
        if self.settings.max_positions_per_instrument > 0:
            if instrument_equivalent + 1 > self.settings.max_positions_per_instrument:
                add(
                    f"{instrument} would exceed the {self.settings.max_positions_per_instrument} "
                    f"position/order limit (currently {instrument_equivalent})"
                )
        if self.settings.max_positions > 0:
            existing_total = len(positions) + len(pending_orders)
            if existing_total + 1 > self.settings.max_positions:
                add(
                    f"Open positions and pending orders would reach {existing_total + 1}, "
                    f"above the {self.settings.max_positions} limit"
                )
        if action == "place_order" and self.settings.max_pending_orders > 0:
            if len(pending_orders) + 1 > self.settings.max_pending_orders:
                add(
                    f"Pending orders would reach {len(pending_orders) + 1}, "
                    f"above the {self.settings.max_pending_orders} limit"
                )

        if volume is not None and entry is not None and contract_size is not None and quote_rate is not None:
            new_notional = volume * contract_size * entry * quote_rate
            existing_notional, complete = self._positions_notional(positions, quotes, ctx["currency"])
            total_notional = existing_notional + new_notional
            metrics.update({
                "new_notional": _num(new_notional),
                "total_notional": _num(total_notional),
                "notional_complete": complete,
            })
            if equity <= 0:
                add("Account equity is not positive")
            else:
                ratio = total_notional / equity
                metrics["notional_ratio"] = _num(ratio)
                if self.settings.max_notional_ratio > 0 and ratio > self.settings.max_notional_ratio:
                    add(
                        f"Projected notional {_num(ratio)}x equity exceeds the "
                        f"{_num(self.settings.max_notional_ratio)}x limit"
                    )

        if volume is not None and entry is not None:
            new_margin = self._margin_for(
                instrument, volume, entry, side, conditions, quotes, ctx["currency"], ctx["leverage"]
            )
            metrics["new_margin"] = _num(new_margin)
            if new_margin is not None:
                projected = used + new_margin
                metrics["projected_used_margin"] = _num(projected)
                if free < 0:
                    add("Free margin is negative")
                if new_margin > free:
                    add(f"Required margin {_num(new_margin)} exceeds free margin {_num(free)}")
                if equity > 0:
                    ratio = projected / equity
                    metrics["projected_margin_ratio"] = _num(ratio)
                    if self.settings.max_margin_ratio > 0 and ratio > self.settings.max_margin_ratio:
                        add(
                            f"Projected margin usage {_pct(ratio * Decimal('100'))} of equity exceeds the "
                            f"{_pct(self.settings.max_margin_ratio * Decimal('100'))} limit"
                        )

        day, anchor_equity, loss_pct = self._daily_metrics(ctx, now)
        metrics.update({
            "day": day,
            "daily_anchor_equity": _num(anchor_equity),
            "daily_loss_pct": _num(loss_pct),
        })
        if self.settings.max_daily_loss_pct > 0 and loss_pct >= self.settings.max_daily_loss_pct:
            add(
                f"Daily loss {_pct(loss_pct)} reached the {_pct(self.settings.max_daily_loss_pct)} limit"
            )
        return reasons, metrics

    # -- public API --------------------------------------------------------
    def _finalize(self, action: str, source: str, payload: dict, reasons: list[str],
                  metrics: dict, now: float) -> dict:
        decision = {
            "approved": not reasons,
            "reasons": list(reasons),
            "action": action,
            "source": source,
            "instrument": payload.get("instrument"),
            "side": payload.get("side"),
            "volume": None if payload.get("volume") is None else str(payload.get("volume")),
            "metrics": metrics,
            "kill_switch": self.kill_switch_active(),
            "checked_at": now,
        }
        self.audit.record(
            action=action, source=source, instrument=decision["instrument"], side=decision["side"],
            volume=decision["volume"], approved=decision["approved"], reasons=decision["reasons"],
            metrics=metrics, request=payload, now=now,
        )
        return decision

    def evaluate(self, action: str, payload: dict | None = None, *, source: str = "manual",
                 now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        payload = payload if isinstance(payload, dict) else {}
        if not self.settings.enabled:
            return {
                "approved": True, "reasons": [], "action": action, "source": source,
                "instrument": payload.get("instrument"), "side": payload.get("side"),
                "volume": None if payload.get("volume") is None else str(payload.get("volume")),
                "metrics": {}, "kill_switch": self.kill_switch_active(), "checked_at": now,
                "enabled": False,
            }
        if action in ALWAYS_ALLOWED:
            return self._finalize(action, source, payload, [], {"kill_switch": self.kill_switch_active()}, now)
        if action == "modify_order":
            return self._finalize(action, source, payload, self._modify_reasons(payload), {}, now)
        if action not in RISK_ACTIONS:
            return self._finalize(action, source, payload, [f"Unknown trading action: {action}"], {}, now)
        reasons, metrics = self._check_new_exposure(action, payload, now)
        return self._finalize(action, source, payload, reasons, metrics, now)

    def status(self, now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        limits = {
            "require_stop_loss": self.settings.require_stop_loss,
            "require_take_profit": self.settings.require_take_profit,
            "max_risk_per_trade_pct": _num(self.settings.max_risk_per_trade_pct) if self.settings.max_risk_per_trade_pct > 0 else None,
            "max_positions": self.settings.max_positions or None,
            "max_positions_per_instrument": self.settings.max_positions_per_instrument or None,
            "max_pending_orders": self.settings.max_pending_orders or None,
            "max_notional_ratio": _num(self.settings.max_notional_ratio) if self.settings.max_notional_ratio > 0 else None,
            "max_margin_ratio": _num(self.settings.max_margin_ratio) if self.settings.max_margin_ratio > 0 else None,
            "max_daily_loss_pct": _num(self.settings.max_daily_loss_pct) if self.settings.max_daily_loss_pct > 0 else None,
            "max_quote_age_s": self.settings.max_quote_age_s or None,
        }
        if not self.settings.enabled:
            return {
                "enabled": False, "kill_switch": self.kill_switch_info(), "limits": limits,
                "metrics": {}, "decisions": self.audit.list(limit=10), "checked_at": now,
            }
        metrics: dict = {}
        try:
            ctx = self._context()
            quotes = self._quotes()
            positions = [item for item in ctx["positions"] if isinstance(item, dict)]
            pending_orders = [
                item for item in ctx["orders"]
                if isinstance(item, dict) and str(item.get("order_type") or "").lower() != "sltp"
            ]
            notional, complete = self._positions_notional(positions, quotes, ctx["currency"])
            day, anchor_equity, loss_pct = self._daily_metrics(ctx, now)
            equity = ctx["equity"]
            used = ctx["used_margin"]
            metrics = {
                "equity": _num(equity),
                "balance": _num(ctx["balance"]),
                "used_margin": _num(used),
                "free_margin": _num(equity - used),
                "margin_level": _num(equity / used * Decimal("100")) if used > 0 else None,
                "open_positions": len(positions),
                "pending_orders": len(pending_orders),
                "notional": _num(notional),
                "notional_complete": complete,
                "notional_ratio": _num(notional / equity) if equity > 0 else None,
                "margin_ratio": _num(used / equity) if equity > 0 else None,
                "day": day,
                "daily_anchor_equity": _num(anchor_equity),
                "daily_loss_pct": _num(loss_pct),
            }
        except (ApiError, TransportError) as error:
            metrics = {"error": _error_text(error)}
        return {
            "enabled": True,
            "kill_switch": self.kill_switch_info(),
            "limits": limits,
            "metrics": metrics,
            "decisions": self.audit.list(limit=10),
            "checked_at": now,
        }
