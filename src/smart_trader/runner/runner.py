"""Strategy runner: closed-bar signals -> sizing -> risk gates -> paper or demo execution.

Each configured strategy is evaluated once per newly closed bar. The runner records one
audit decision per intent (hold/open/close) with the signal, risk outcome, reasons,
volume, prices, and fill/operation reference. In `paper` mode fills go to the local
paper broker; in `demo` mode orders are submitted through `TradingService` (requiring
RUNNER_ENABLED=1); `signal` mode performs sizing and risk checks without any execution.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from decimal import Decimal

from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from ..risk.engine import RiskRejected
from ..risk.pricing import dec, num, quote_price, quote_to_account_rate
from ..trading.validation import build_open_position_body
from .config import RunnerSettings
from .report import render_report
from .strategies import (
    StrategySpec,
    average_true_range,
    closed_bars,
    compute_volume,
    deterministic_key,
    latest_signal,
    signal_direction,
    stop_prices,
)

EQUITY_SNAPSHOT_INTERVAL_S = 60.0


def _error_text(error: Exception) -> str:
    if isinstance(error, ApiError):
        return format_api_error(error)
    return str(error)


class StrategyRunner:
    def __init__(self, settings: RunnerSettings, *, catalog, candles, quotes_provider, store,
                 paper=None, risk=None, trading=None, account_provider=None, clock=time.time):
        self.settings = settings
        self.catalog = catalog
        self.candles = candles
        self.quotes_provider = quotes_provider
        self.store = store
        self.paper = paper
        self.risk = risk
        self.trading = trading
        self.account_provider = account_provider
        self.clock = clock
        if settings.mode in ("paper", "signal") and (paper is None or risk is None):
            raise ConfigError(f"Runner mode {settings.mode!r} requires a paper broker and risk engine")
        if settings.mode == "demo" and (trading is None or account_provider is None):
            raise ConfigError("Runner mode 'demo' requires a trading service and account provider")
        self._lock = threading.RLock()
        self._specs: dict[str, StrategySpec] = {spec.key: spec for spec in settings.strategies}
        self._last_run_at: float | None = None
        self._last_error: str | None = None

    # -- helpers -----------------------------------------------------------
    def _quotes(self) -> dict:
        data = self.quotes_provider() or {}
        if isinstance(data, dict) and isinstance(data.get("quotes"), dict):
            data = data["quotes"]
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _source(spec: StrategySpec) -> str:
        return f"strategy:{spec.key}"

    def _record_spec(self, spec: StrategySpec, *, bar_ts, signal, action: str, approved: bool,
                     reasons: list[str], now: float, volume=None, price=None, stop_loss=None,
                     take_profit=None, reference=None, details=None) -> dict:
        signal_value = dec(signal)
        signal_text = None if signal_value is None else num(signal_value)
        return self.store.record_decision(
            strategy=spec.key, instrument=spec.symbol, timeframe=spec.timeframe, bar_ts=bar_ts,
            signal=signal_text, action=action, approved=approved, reasons=reasons,
            mode=self.settings.mode, volume=volume, price=price, stop_loss=stop_loss,
            take_profit=take_profit, reference=reference, details=details, now=now,
        )

    def _save_state(self, spec: StrategySpec, *, last_bar_ts, last_signal, last_action,
                    last_error, now: float) -> None:
        self.store.save_strategy_state(
            spec.key, instrument=spec.symbol, timeframe=spec.timeframe, family=spec.family,
            name=spec.name, last_bar_ts=last_bar_ts, last_signal=last_signal,
            last_action=last_action, last_error=last_error, now=now,
        )

    def _equity_and_currency(self, now: float) -> tuple[Decimal | None, str]:
        if self.settings.mode in ("paper", "signal"):
            state = self.paper.account_state(now)
            return dec(state.get("equity")), self.paper.account_currency()
        summary = self.account_provider() or {}
        account = summary.get("account") if isinstance(summary.get("account"), dict) else {}
        state = summary.get("account_state") if isinstance(summary.get("account_state"), dict) else {}
        return dec(state.get("equity")), str(account.get("currency") or "")

    # -- demo position tracking ---------------------------------------------
    def _sync_demo_positions(self, now: float) -> None:
        snapshot = self.trading.state_snapshot()
        feed = snapshot.get("feed") if isinstance(snapshot.get("feed"), dict) else {}
        if not feed.get("snapshot_at"):
            return  # wait for the first Server Events snapshot before reconciling
        positions = {
            str(item.get("position_id")): item
            for item in snapshot.get("positions") or []
            if isinstance(item, dict) and item.get("position_id") is not None
        }
        operations = {}
        for operation in snapshot.get("operations") or []:
            if isinstance(operation, dict) and operation.get("client_request_id"):
                operations[operation["client_request_id"]] = operation
        rows = {row["strategy"]: row for row in self.store.list_positions()}
        mapped = {str(row["position_id"]) for row in rows.values() if row.get("position_id")}
        for strategy, row in rows.items():
            status = row.get("status")
            operation = operations.get(row.get("client_request_id")) if row.get("client_request_id") else None
            op_status = operation.get("status") if operation else None
            if status in ("pending_open", "closing"):
                if op_status in ("rejected", "failed", "error"):
                    detail = (operation or {}).get("error_message") or (operation or {}).get("error_description") or op_status
                    if status == "closing":
                        self.store.set_position(
                            strategy, status="open", detail=f"close failed: {detail}", now=now
                        )
                    else:
                        self.store.set_position(
                            strategy, status="failed", closed_at=now, detail=str(detail), now=now
                        )
                    continue
                if status == "closing":
                    if row.get("position_id") and str(row["position_id"]) not in positions:
                        self.store.set_position(strategy, status="closed", closed_at=now, now=now)
                    continue
                if op_status == "confirmed":
                    candidates = [
                        (position_id, position)
                        for position_id, position in positions.items()
                        if position_id not in mapped and position.get("instrument") == row.get("instrument")
                    ]
                    if candidates:
                        position_id, position = candidates[0]
                        mapped.add(position_id)
                        self.store.set_position(
                            strategy, position_id=position_id,
                            side=position.get("direction") or position.get("side"),
                            volume=position.get("volume"), status="open", opened_at=now, now=now,
                        )
            elif status == "open":
                if not row.get("position_id") or str(row["position_id"]) not in positions:
                    self.store.set_position(
                        strategy, status="closed", closed_at=now,
                        detail="position no longer open", now=now,
                    )

    def _demo_position(self, spec: StrategySpec) -> tuple[dict | None, str | None]:
        row = self.store.get_position(spec.key)
        if not row:
            return None, None
        status = row.get("status")
        if status == "pending_open":
            return None, "open order pending"
        if status == "closing":
            return {
                "position_id": row.get("position_id"), "instrument": row.get("instrument"),
                "side": row.get("side"), "volume": row.get("volume"),
            }, "close order pending"
        if status == "open":
            return {
                "position_id": row.get("position_id"), "instrument": row.get("instrument"),
                "side": row.get("side"), "volume": row.get("volume"),
            }, None
        return None, None

    # -- evaluation --------------------------------------------------------
    def _reject_open(self, spec: StrategySpec, *, side: str, signal, bar_ts: int, reason: str,
                     now: float, price=None, volume=None) -> tuple[dict, str]:
        decision = self._record_spec(
            spec, bar_ts=bar_ts, signal=signal, action="open", approved=False, reasons=[reason],
            now=now, price=price, volume=volume, details={"target": 1 if side == "buy" else -1},
        )
        return decision, reason

    def _transient(self, spec: StrategySpec, state: dict, message: str, now: float) -> dict:
        self._save_state(
            spec, last_bar_ts=state.get("last_bar_ts"), last_signal=state.get("last_signal"),
            last_action="error", last_error=message, now=now,
        )
        return {"strategy": spec.key, "new_bar": False, "error": message, "transient": True}

    def _execute_open(self, spec: StrategySpec, *, side: str, bars, signal, bar_ts: int,
                      now: float) -> tuple[dict | None, dict | None, str | None]:
        """Return (decision, transient_result, error_message)."""
        quotes = self._quotes()
        quote = quotes.get(spec.symbol)
        if not isinstance(quote, dict):
            return None, self._transient(spec, self.store.state_for(spec.key) or {},
                                         f"No quote available for {spec.symbol}", now), None
        try:
            conditions = self.catalog.conditions(spec.symbol)
        except (ApiError, TransportError, ConfigError) as error:
            return None, self._transient(
                spec, self.store.state_for(spec.key) or {},
                f"Instrument conditions unavailable for {spec.symbol}: {_error_text(error)}", now,
            ), None
        if not isinstance(conditions, dict) or not conditions:
            return None, self._transient(
                spec, self.store.state_for(spec.key) or {},
                f"Instrument conditions unavailable for {spec.symbol}", now,
            ), None
        entry = quote_price(quote, side)
        if entry is None or entry <= 0:
            return None, self._transient(
                spec, self.store.state_for(spec.key) or {}, f"Invalid quote for {spec.symbol}", now,
            ), None
        try:
            equity, currency = self._equity_and_currency(now)
        except (ApiError, TransportError, ConfigError) as error:
            return None, self._transient(
                spec, self.store.state_for(spec.key) or {},
                f"Account equity unavailable: {_error_text(error)}", now,
            ), None
        if equity is None or equity <= 0:
            return None, self._transient(
                spec, self.store.state_for(spec.key) or {},
                "Account equity is unavailable or not positive", now,
            ), None
        atr_value = average_true_range(bars, self.settings.atr_period)
        if atr_value is None:
            decision, message = self._reject_open(
                spec, side=side, signal=signal, bar_ts=bar_ts, now=now, price=num(entry),
                reason=(
                    f"ATR({self.settings.atr_period}) unavailable: need at least "
                    f"{self.settings.atr_period + 1} closed bars"
                ),
            )
            return decision, None, message
        stops = stop_prices(
            side, entry, Decimal(str(atr_value)),
            stop_multiplier=self.settings.atr_stop_multiplier,
            reward_ratio=self.settings.take_profit_rr,
            point_digits=conditions.get("point_digits"),
        )
        if stops is None:
            decision, message = self._reject_open(
                spec, side=side, signal=signal, bar_ts=bar_ts, now=now, price=num(entry),
                reason=f"Stop distance too small or invalid for {spec.symbol} precision",
            )
            return decision, None, message
        stop_loss_price, take_profit_price = stops
        stop_distance = abs(entry - Decimal(stop_loss_price))
        contract_size = dec(conditions.get("contract_size"))
        if contract_size is None or contract_size <= 0:
            decision, message = self._reject_open(
                spec, side=side, signal=signal, bar_ts=bar_ts, now=now, price=num(entry),
                reason=f"Contract size unavailable for {spec.symbol}",
            )
            return decision, None, message
        quote_rate = quote_to_account_rate(spec.symbol, side, conditions, quotes, currency)
        if quote_rate is None:
            decision, message = self._reject_open(
                spec, side=side, signal=signal, bar_ts=bar_ts, now=now, price=num(entry),
                reason=f"Cannot convert {spec.symbol} risk into account currency {currency}",
            )
            return decision, None, message
        volume = compute_volume(
            equity=equity, risk_pct=self.settings.risk_per_trade_pct, stop_distance=stop_distance,
            contract_size=contract_size, quote_rate=quote_rate, conditions=conditions,
        )
        if volume is None:
            decision, message = self._reject_open(
                spec, side=side, signal=signal, bar_ts=bar_ts, now=now, price=num(entry),
                reason=(
                    f"Computed volume is below the minimum {conditions.get('volume_min')} "
                    f"for {spec.symbol}"
                ),
            )
            return decision, None, message
        try:
            body = build_open_position_body({
                "instrument": spec.symbol,
                "side": side,
                "volume": num(volume),
                "stop_loss_price": stop_loss_price,
                "take_profit_price": take_profit_price,
                "comment": f"runner:{spec.label}"[:256],
            }, conditions)
        except ConfigError as error:
            decision, message = self._reject_open(
                spec, side=side, signal=signal, bar_ts=bar_ts, now=now, price=num(entry),
                volume=num(volume), reason=str(error),
            )
            return decision, None, message
        key = deterministic_key(spec.key, bar_ts, f"open:{side}")
        base_details = {
            "entry_price": num(entry),
            "atr": num(dec(str(atr_value))),
            "target": 1 if side == "buy" else -1,
        }
        if self.settings.mode in ("paper", "signal"):
            risk_decision = self.risk.evaluate("open_position", body, source=self._source(spec), now=now)
            approved = bool(risk_decision.get("approved"))
            reasons = list(risk_decision.get("reasons") or [])
            details = {
                **base_details,
                "risk_metrics": risk_decision.get("metrics") or {},
                "dry_run": self.settings.mode == "signal",
            }
            reference = None
            price = num(entry)
            error_message = None
            if approved and self.settings.mode == "paper":
                try:
                    fill = self.paper.place_market(
                        strategy=spec.key, body=body, quote=quote, conditions=conditions,
                        client_request_id=key, now=now,
                    )
                except (ConfigError, ApiError, TransportError) as error:
                    error_message = _error_text(error)
                    details["execution_error"] = error_message
                else:
                    reference = str(fill["position_id"])
                    price = fill.get("fill_price") or price
                    details.update({
                        "position_id": fill["position_id"],
                        "fill_price": fill.get("fill_price"),
                        "duplicate": bool(fill.get("duplicate")),
                    })
            decision = self._record_spec(
                spec, bar_ts=bar_ts, signal=signal, action="open", approved=approved,
                reasons=reasons, volume=body["volume"], price=price,
                stop_loss=body.get("stop_loss_price"), take_profit=body.get("take_profit_price"),
                reference=reference, details=details, now=now,
            )
            if error_message:
                return decision, None, error_message
            if not approved:
                return decision, None, "; ".join(reasons)
            return decision, None, None

        # demo mode: TradingService enforces the live-desk risk gates and idempotency.
        try:
            result = self.trading.open_position(body, idempotency_key=key, source=self._source(spec))
        except RiskRejected as error:
            reasons = list(error.decision.get("reasons") or [])
            decision = self._record_spec(
                spec, bar_ts=bar_ts, signal=signal, action="open", approved=False, reasons=reasons,
                volume=body["volume"], price=num(entry), stop_loss=body.get("stop_loss_price"),
                take_profit=body.get("take_profit_price"),
                details={**base_details, "risk_metrics": error.decision.get("metrics") or {}}, now=now,
            )
            return decision, None, "; ".join(reasons)
        except (ConfigError, ApiError, TransportError) as error:
            message = _error_text(error)
            decision = self._record_spec(
                spec, bar_ts=bar_ts, signal=signal, action="open", approved=False, reasons=[message],
                volume=body["volume"], price=num(entry), stop_loss=body.get("stop_loss_price"),
                take_profit=body.get("take_profit_price"), details=base_details, now=now,
            )
            return decision, None, message
        existing_row = self.store.get_position(spec.key)
        if not (
            result.get("duplicate")
            and existing_row
            and existing_row.get("status") in ("open", "pending_open")
        ):
            self.store.set_position(
                spec.key, instrument=spec.symbol, side=side, volume=body["volume"],
                client_request_id=result.get("client_request_id"),
                operation_id=result.get("operation_id"), status="pending_open",
                opened_bar_ts=bar_ts, opened_at=now, now=now,
            )
        decision = self._record_spec(
            spec, bar_ts=bar_ts, signal=signal, action="open", approved=True, reasons=[],
            volume=body["volume"], price=num(entry), stop_loss=body.get("stop_loss_price"),
            take_profit=body.get("take_profit_price"), reference=result.get("operation_id"),
            details={
                **base_details,
                "operation_id": result.get("operation_id"),
                "client_request_id": result.get("client_request_id"),
                "status": result.get("status"),
                "duplicate": bool(result.get("duplicate")),
            },
            now=now,
        )
        return decision, None, None

    def _execute_close(self, spec: StrategySpec, position: dict, *, signal, bar_ts: int,
                       now: float) -> tuple[dict, str | None]:
        position_id = str(position.get("position_id"))
        volume = position.get("volume")
        key = deterministic_key(spec.key, bar_ts, "close")
        if self.settings.mode in ("paper", "signal"):
            risk_decision = self.risk.evaluate(
                "close_position", {"position_id": position_id, "volume": volume},
                source=self._source(spec), now=now,
            )
            approved = bool(risk_decision.get("approved"))
            reasons = list(risk_decision.get("reasons") or [])
            details: dict = {"position_id": position_id}
            reference = None
            price = None
            error_message = None
            if approved and self.settings.mode == "paper":
                quotes = self._quotes()
                quote = quotes.get(spec.symbol)
                if not isinstance(quote, dict):
                    return self._record_spec(
                        spec, bar_ts=bar_ts, signal=signal, action="close", approved=False,
                        reasons=[f"No quote available for {spec.symbol} to close position {position_id}"],
                        volume=volume, details=details, now=now,
                    ), f"No quote available for {spec.symbol} to close position {position_id}"
                try:
                    conditions = self.catalog.conditions(spec.symbol)
                except (ApiError, TransportError, ConfigError) as error:
                    message = f"Instrument conditions unavailable for {spec.symbol}: {_error_text(error)}"
                    return self._record_spec(
                        spec, bar_ts=bar_ts, signal=signal, action="close", approved=False,
                        reasons=[message], volume=volume, details=details, now=now,
                    ), message
                try:
                    closed = self.paper.close_position(
                        position_id, quote=quote, conditions=conditions,
                        client_request_id=key, reason="signal", now=now,
                    )
                except (ConfigError, ApiError, TransportError) as error:
                    error_message = _error_text(error)
                    details["execution_error"] = error_message
                else:
                    reference = str(closed.get("deal_id")) if closed.get("deal_id") is not None else None
                    price = closed.get("exit_price")
                    details.update({
                        "exit_price": closed.get("exit_price"),
                        "profit": closed.get("profit"),
                        "deal_id": closed.get("deal_id"),
                        "duplicate": bool(closed.get("duplicate")),
                    })
            decision = self._record_spec(
                spec, bar_ts=bar_ts, signal=signal, action="close", approved=approved,
                reasons=reasons, volume=volume, price=price, reference=reference,
                details=details, now=now,
            )
            if error_message:
                return decision, error_message
            if not approved:
                return decision, "; ".join(reasons)
            return decision, None

        # demo mode
        try:
            result = self.trading.close_position(
                position_id, idempotency_key=key, source=self._source(spec)
            )
        except RiskRejected as error:
            reasons = list(error.decision.get("reasons") or [])
            decision = self._record_spec(
                spec, bar_ts=bar_ts, signal=signal, action="close", approved=False, reasons=reasons,
                volume=volume, details={"position_id": position_id}, now=now,
            )
            return decision, "; ".join(reasons)
        except (ConfigError, ApiError, TransportError) as error:
            message = _error_text(error)
            decision = self._record_spec(
                spec, bar_ts=bar_ts, signal=signal, action="close", approved=False, reasons=[message],
                volume=volume, details={"position_id": position_id}, now=now,
            )
            return decision, message
        self.store.set_position(
            spec.key, status="closing", client_request_id=result.get("client_request_id"),
            operation_id=result.get("operation_id"), detail="close submitted", now=now,
        )
        decision = self._record_spec(
            spec, bar_ts=bar_ts, signal=signal, action="close", approved=True, reasons=[],
            volume=volume, reference=result.get("operation_id"),
            details={
                "position_id": position_id,
                "operation_id": result.get("operation_id"),
                "client_request_id": result.get("client_request_id"),
                "status": result.get("status"),
                "duplicate": bool(result.get("duplicate")),
            },
            now=now,
        )
        return decision, None

    def _evaluate_spec(self, spec: StrategySpec, now: float, *, refresh: bool) -> dict | None:
        state = self.store.state_for(spec.key) or {}
        try:
            raw = self.candles.fetch(
                spec.symbol, spec.timeframe, bars=self.settings.lookback_bars, refresh=refresh
            )
        except (ApiError, TransportError, ConfigError) as error:
            return self._transient(spec, state, _error_text(error), now)
        bars = closed_bars(raw, spec.timeframe, now)
        if not bars:
            return self._transient(spec, state, "No closed candles available", now)
        last_bar_ts = int(bars[-1].time.timestamp())
        if state.get("last_bar_ts") == last_bar_ts:
            self._save_state(
                spec, last_bar_ts=last_bar_ts, last_signal=state.get("last_signal"),
                last_action=state.get("last_action"), last_error=state.get("last_error"), now=now,
            )
            return None
        signal = latest_signal(spec, bars)
        target = signal_direction(signal)
        actions: list[dict] = []
        last_error: str | None = None
        transient_result: dict | None = None

        busy_reason = None
        position = None
        if self.settings.mode == "demo":
            position, busy_reason = self._demo_position(spec)
        else:
            position = self.paper.open_position_for(spec.key, spec.symbol)
        current_side = None
        if position and position.get("side"):
            current_side = "buy" if str(position.get("side")).lower() == "buy" else "sell"
        desired_side = "buy" if target > 0 else ("sell" if target < 0 else None)

        if busy_reason:
            actions.append(self._record_spec(
                spec, bar_ts=last_bar_ts, signal=signal, action="hold", approved=True,
                reasons=[busy_reason], details={"target": target}, now=now,
            ))
        elif desired_side == current_side:
            reason = "flat: no signal" if desired_side is None else "position already matches signal"
            actions.append(self._record_spec(
                spec, bar_ts=last_bar_ts, signal=signal, action="hold", approved=True,
                reasons=[reason], details={"target": target}, now=now,
            ))
        else:
            closed_flat = True
            if current_side is not None:
                close_decision, close_error = self._execute_close(
                    spec, position, signal=signal, bar_ts=last_bar_ts, now=now
                )
                actions.append(close_decision)
                if close_error:
                    last_error = close_error
                if not close_decision["approved"] or close_decision["details"].get("execution_error"):
                    closed_flat = False
                if self.settings.mode == "demo" and close_decision["approved"]:
                    closed_flat = False
                    if desired_side is not None:
                        actions.append(self._record_spec(
                            spec, bar_ts=last_bar_ts, signal=signal, action="open", approved=False,
                            reasons=["close order pending; opposite entry deferred to the next bar"],
                            details={"target": target}, now=now,
                        ))
            if desired_side is not None and closed_flat:
                open_decision, transient_result, open_error = self._execute_open(
                    spec, side=desired_side, bars=bars, signal=signal, bar_ts=last_bar_ts, now=now,
                )
                if transient_result is not None:
                    return transient_result
                if open_decision is not None:
                    actions.append(open_decision)
                if open_error:
                    last_error = open_error

        approved_exec = [
            item["action"] for item in actions
            if item["approved"] and item["action"] in ("open", "close")
        ]
        rejected = [item for item in actions if not item["approved"]]
        if rejected:
            last_action = "rejected"
        elif "open" in approved_exec and "close" in approved_exec:
            last_action = "signal" if self.settings.mode == "signal" else "flip"
        elif "open" in approved_exec:
            last_action = "signal" if self.settings.mode == "signal" else "open"
        elif "close" in approved_exec:
            last_action = "close"
        else:
            last_action = "hold"
        if last_error and last_action not in ("rejected", "error"):
            last_action = "error"
        signal_text = num(dec(signal)) or "0"
        self._save_state(
            spec, last_bar_ts=last_bar_ts, last_signal=signal_text, last_action=last_action,
            last_error=last_error, now=now,
        )
        return {
            "strategy": spec.key, "new_bar": True, "bar_ts": last_bar_ts, "signal": signal_text,
            "target": target, "last_action": last_action, "decisions": actions, "error": last_error,
        }

    # -- public API --------------------------------------------------------
    def run_once(self, now: float | None = None, *, refresh: bool = True) -> dict:
        with self._lock:
            now = self.clock() if now is None else now
            if self.settings.mode == "demo" and not self.settings.enabled:
                raise ConfigError("Runner demo mode requires RUNNER_ENABLED=1")
            summary: dict = {
                "ran_at": now, "mode": self.settings.mode, "evaluated": 0,
                "actions": [], "closed": [], "errors": [],
            }
            errors: list[str] = []
            if self.settings.mode == "paper" and self.paper is not None:
                for event in self.paper.mark_to_market(now=now):
                    spec = self._specs.get(event["strategy"])
                    reason_text = str(event.get("close_reason") or "exit").replace("_", " ")
                    decision = self.store.record_decision(
                        strategy=event["strategy"], instrument=event["instrument"],
                        timeframe=spec.timeframe if spec else None, bar_ts=None, signal=None,
                        action="close", approved=True,
                        reasons=[f"{reason_text} triggered"], mode=self.settings.mode,
                        volume=event.get("volume"), price=event.get("exit_price"),
                        stop_loss=event.get("stop_loss_price"), take_profit=event.get("take_profit_price"),
                        reference=None if event.get("deal_id") is None else str(event.get("deal_id")),
                        details={
                            "position_id": event.get("position_id"),
                            "entry_price": event.get("entry_price"),
                            "exit_price": event.get("exit_price"),
                            "profit": event.get("profit"),
                            "close_reason": event.get("close_reason"),
                        },
                        now=now,
                    )
                    summary["closed"].append(decision)
            if self.settings.mode == "demo":
                self._sync_demo_positions(now)
            for spec in self.settings.strategies:
                try:
                    result = self._evaluate_spec(spec, now, refresh=refresh)
                except Exception as error:  # noqa: BLE001 - one strategy must not stop the others
                    message = f"{type(error).__name__}: {error}"
                    errors.append(f"{spec.key}: {message}")
                    state = self.store.state_for(spec.key) or {}
                    self._save_state(
                        spec, last_bar_ts=state.get("last_bar_ts"), last_signal=state.get("last_signal"),
                        last_action="error", last_error=message, now=now,
                    )
                    summary["errors"].append({"strategy": spec.key, "error": message})
                    continue
                if result is None:
                    continue
                if result.get("transient") or not result.get("new_bar"):
                    message = result.get("error") or "Strategy evaluation failed"
                    errors.append(f"{spec.key}: {message}")
                    summary["errors"].append({
                        "strategy": spec.key, "error": message,
                        "transient": bool(result.get("transient")),
                    })
                    continue
                summary["evaluated"] += 1
                for decision in result.get("decisions") or []:
                    summary["actions"].append(decision)
            if self.settings.mode in ("paper", "signal") and self.paper is not None:
                self.paper.record_equity(now=now, min_interval=EQUITY_SNAPSHOT_INTERVAL_S)
            self._last_error = "; ".join(errors) or None
            self._last_run_at = now
            self.store.set_meta("last_run_at", str(now))
            self.store.set_meta("last_error", self._last_error or "")
            self._maybe_daily_report(now)
            return summary

    def _maybe_daily_report(self, now: float) -> None:
        day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
        if self.store.get_meta("last_report_day") == day:
            return
        try:
            self.write_report(now=now)
        except OSError as error:
            errors = [item for item in (self._last_error, f"report failed: {error}") if item]
            self._last_error = "; ".join(errors)
        else:
            self.store.set_meta("last_report_day", day)

    def status(self, now: float | None = None) -> dict:
        with self._lock:
            now = self.clock() if now is None else now
            states = {row["strategy"]: row for row in self.store.list_strategy_states()}
            strategies = []
            for spec in self.settings.strategies:
                row = states.get(spec.key) or {}
                strategies.append({
                    "key": spec.key,
                    "label": spec.label,
                    "symbol": spec.symbol,
                    "timeframe": spec.timeframe,
                    "family": spec.family,
                    "name": spec.name,
                    "params": dict(spec.params),
                    "last_bar_ts": row.get("last_bar_ts"),
                    "last_signal": row.get("last_signal"),
                    "last_action": row.get("last_action"),
                    "last_error": row.get("last_error"),
                    "last_run_at": row.get("last_run_at"),
                })
            paper_payload = None
            positions: list[dict] = []
            if self.paper is not None and self.settings.mode in ("paper", "signal"):
                paper_payload = {"stats": self.paper.stats(now=now)}
                positions = self.paper.positions() if self.settings.mode == "paper" else []
            elif self.settings.mode == "demo":
                positions = [
                    row for row in self.store.list_positions()
                    if row.get("status") in ("pending_open", "open", "closing")
                ]
            last_run_at = self._last_run_at
            if last_run_at is None:
                raw_run = self.store.get_meta("last_run_at")
                try:
                    last_run_at = float(raw_run) if raw_run else None
                except ValueError:
                    last_run_at = None
            last_error = self._last_error
            if last_error is None:
                last_error = self.store.get_meta("last_error") or None
            return {
                "enabled": self.settings.enabled,
                "mode": self.settings.mode,
                "running": bool(self.settings.enabled),
                "interval_s": self.settings.interval_s,
                "limits": {
                    "risk_per_trade_pct": num(self.settings.risk_per_trade_pct),
                    "atr_period": self.settings.atr_period,
                    "atr_stop_multiplier": num(self.settings.atr_stop_multiplier),
                    "take_profit_rr": num(self.settings.take_profit_rr),
                    "lookback_bars": self.settings.lookback_bars,
                },
                "strategies": strategies,
                "paper": paper_payload,
                "positions": positions,
                "decisions": self.store.list_decisions(limit=50),
                "decision_counts": self.store.decision_counts(),
                "last_run_at": last_run_at,
                "last_error": last_error,
                "report_path": str(self.settings.report_path),
                "checked_at": now,
            }

    def write_report(self, now: float | None = None) -> dict:
        with self._lock:
            now = self.clock() if now is None else now
            payload = self.status(now=now)
            closed = self.paper.closed_positions(limit=100) if self.paper is not None else []
            markdown = render_report(payload, closed_trades=closed, generated_at=now)
            path = self.settings.report_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(markdown, encoding="utf-8")
            return {"path": str(path), "markdown": markdown, "generated_at": now}

    def reset(self) -> dict:
        with self._lock:
            if self.paper is not None:
                self.paper.reset()
            self.store.reset()
            self._last_run_at = None
            self._last_error = None
            return self.status()


class RunnerThread(threading.Thread):
    """Background loop calling `StrategyRunner.run_once` every `interval_s` seconds."""

    def __init__(self, runner: StrategyRunner, interval_s: float):
        super().__init__(name="strategy-runner", daemon=True)
        self.runner = runner
        self.interval_s = max(0.01, float(interval_s))
        self._stop_event = threading.Event()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=timeout)

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.runner.run_once()
            except Exception:  # noqa: BLE001 - the runner thread must survive API/config failures
                pass
            if self._stop_event.wait(self.interval_s):
                break
