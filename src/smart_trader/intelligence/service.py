"""Read-only intelligence service: deterministic briefs/reviews plus optional Claude narrative.

This service only reads local audits, runner/paper state, account snapshots, and
cached candles. It has no trading client and can never submit, modify, or cancel
orders. LLM output is advisory text stored next to the deterministic snapshot.
"""
from __future__ import annotations

import copy
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence

from ..exness.errors import ConfigError
from ..exness.market_data import TIMEFRAME_SECONDS
from ..research.data import Bar, format_time, parse_time
from ..research.indicators import (
    average_true_range,
    rolling_max,
    rolling_min,
    rsi,
    sma,
)
from .config import IntelligenceSettings
from .llm import (
    BRIEF_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
    AnthropicLLM,
    LLMError,
    build_brief_prompt,
    build_review_prompt,
    llm_available,
)
from .ml import ModelRegistry
from .render import (
    append_advisory,
    render_daily_brief,
    render_trade_review,
)
from .store import IntelligenceStore

_SENSITIVE_KEYS = {
    "account_id", "position_id", "order_id", "client_request_id", "operation_id",
    "deal_id", "request", "api_key", "private_key", "secret", "token",
}


def _iso(ts: float | int | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _round(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _safe_float(value, default: float | None = None) -> float | None:
    try:
        if value is None:
            return default
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number


def _strip_sensitive(value):
    if isinstance(value, dict):
        return {
            key: _strip_sensitive(item)
            for key, item in value.items()
            if key not in _SENSITIVE_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [_strip_sensitive(item) for item in value]
    return value


def _request_summary(request: dict | None, request_type: str = "") -> str:
    if not isinstance(request, dict):
        return request_type or "—"
    parts: list[str] = []
    if request.get("instrument"):
        parts.append(str(request["instrument"]))
    if request.get("side"):
        parts.append(str(request["side"]))
    if request.get("type"):
        parts.append(str(request["type"]))
    if request.get("order_type"):
        parts.append(str(request["order_type"]))
    if request.get("volume") not in (None, ""):
        parts.append(f"vol {request['volume']}")
    if request.get("price") not in (None, ""):
        parts.append(f"@ {request['price']}")
    if not parts:
        return request_type or "—"
    return " ".join(parts)


class IntelligenceService:
    def __init__(
        self,
        settings: IntelligenceSettings,
        *,
        store: IntelligenceStore | None = None,
        trading_audit=None,
        risk_audit=None,
        runner_store=None,
        history_store=None,
        paper=None,
        trading_state=None,
        account_provider: Callable[[], dict] | None = None,
        quotes_provider: Callable[[], dict] | None = None,
        risk_status_provider: Callable[[], dict] | None = None,
        candles_provider: Callable[[str, str, int], Sequence] | None = None,
        watchlist: Sequence[str] = (),
        watchlist_provider: Callable[[], Sequence[str]] | None = None,
        llm=None,
        clock: Callable[[], float] = time.time,
    ):
        self.settings = settings
        self.store = store or IntelligenceStore(settings.db_path)
        self.trading_audit = trading_audit
        self.risk_audit = risk_audit
        self.runner_store = runner_store
        self.history_store = history_store
        self.paper = paper
        self.trading_state = trading_state
        self.account_provider = account_provider
        self.quotes_provider = quotes_provider
        self.risk_status_provider = risk_status_provider
        self.candles_provider = candles_provider
        self._watchlist = tuple(watchlist)
        self.watchlist_provider = watchlist_provider
        self._llm = llm
        self.clock = clock
        self._model_registry = ModelRegistry(settings.model_dir)

    # -- helpers -----------------------------------------------------------
    def _watchlist_symbols(self) -> list[str]:
        raw = self.watchlist_provider() if self.watchlist_provider is not None else self._watchlist
        seen: list[str] = []
        for symbol in raw or ():
            name = str(symbol).strip().upper()
            if name and name not in seen:
                seen.append(name)
        return seen

    @staticmethod
    def _safe_list(provider, limit: int) -> list[dict]:
        if provider is None:
            return []
        try:
            items = provider(limit)
        except Exception:  # noqa: BLE001 - advisory context must degrade gracefully
            return []
        return [item for item in (items or []) if isinstance(item, dict)]

    def _account_context(self) -> tuple[dict | None, str | None]:
        if self.account_provider is None:
            return None, None
        try:
            summary = self.account_provider()
        except Exception as error:  # noqa: BLE001 - account data may be offline/stale
            return None, f"{type(error).__name__}: {error}"
        if not isinstance(summary, dict):
            return None, None
        account = summary.get("account") or {}
        state = summary.get("account_state") or {}
        derived = summary.get("derived") or {}
        condensed = {
            "account_type": account.get("account_type"),
            "is_demo": account.get("is_demo"),
            "currency": account.get("currency"),
            "leverage": account.get("leverage") or state.get("leverage"),
            "balance": state.get("balance"),
            "equity": state.get("equity"),
            "used_margin": state.get("used_margin"),
            "free_margin": derived.get("free_margin", state.get("free_margin")),
            "margin_level": derived.get("margin_level"),
            "stale": bool(summary.get("stale", False)),
        }
        if summary.get("error"):
            condensed["error"] = str(summary["error"])
        return condensed, None

    def _kill_switch_context(self) -> dict | None:
        if self.risk_status_provider is None:
            return None
        try:
            status = self.risk_status_provider()
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(status, dict):
            return None
        kill = status.get("kill_switch") or {}
        return {"active": bool(kill.get("active")), "reason": kill.get("reason")}

    def _trading_context(self) -> dict:
        if self.trading_state is None:
            return {"positions": [], "orders": [], "feed": None}
        try:
            snapshot = self.trading_state.snapshot()
        except Exception:  # noqa: BLE001
            return {"positions": [], "orders": [], "feed": None}
        positions = []
        for item in snapshot.get("positions") or []:
            positions.append({
                "instrument": item.get("instrument"),
                "side": item.get("direction") or item.get("side"),
                "volume": item.get("volume"),
                "open_price": item.get("open_price") or item.get("price"),
                "stop_loss_price": item.get("stop_loss_price"),
                "take_profit_price": item.get("take_profit_price"),
                "profit": item.get("profit"),
            })
        orders = []
        for item in snapshot.get("orders") or []:
            orders.append({
                "instrument": item.get("instrument"),
                "order_type": item.get("order_type"),
                "side": item.get("direction") or item.get("side"),
                "volume": item.get("volume"),
                "price": item.get("price"),
                "stop_loss_price": item.get("stop_loss_price"),
                "take_profit_price": item.get("take_profit_price"),
                "state": item.get("state"),
            })
        feed = snapshot.get("feed") or {}
        return {
            "positions": positions,
            "orders": orders,
            "feed": {
                "connected": bool(feed.get("connected")),
                "snapshot_at": _iso(feed.get("snapshot_at")),
                "last_error": feed.get("last_error"),
            },
        }

    def _paper_context(self, now_ts: float, *, include_closed: int = 0) -> dict | None:
        if self.paper is None:
            return None
        stats = None
        positions: list[dict] = []
        closed: list[dict] = []
        try:
            raw_stats = self.paper.stats(now=now_ts)
        except Exception:  # noqa: BLE001
            raw_stats = None
        if isinstance(raw_stats, dict):
            keep = (
                "currency", "initial_balance", "balance", "equity", "used_margin",
                "free_margin", "unrealized_pnl", "realized_pnl", "total_return_pct",
                "max_drawdown_pct", "trades", "open_positions", "wins", "losses",
                "win_rate_pct", "profit_factor",
            )
            stats = {key: raw_stats.get(key) for key in keep}
        try:
            raw_positions = self.paper.positions()
        except Exception:  # noqa: BLE001
            raw_positions = []
        for item in raw_positions or []:
            positions.append({
                "instrument": item.get("instrument"),
                "strategy": item.get("strategy"),
                "side": item.get("side"),
                "volume": item.get("volume"),
                "entry_price": item.get("entry_price"),
                "stop_loss_price": item.get("stop_loss_price"),
                "take_profit_price": item.get("take_profit_price"),
                "unrealized_profit": item.get("unrealized_profit"),
            })
        if include_closed > 0:
            try:
                raw_closed = self.paper.closed_positions(include_closed)
            except Exception:  # noqa: BLE001
                raw_closed = []
            for item in raw_closed or []:
                closed.append({
                    "instrument": item.get("instrument"),
                    "strategy": item.get("strategy"),
                    "side": item.get("side"),
                    "volume": item.get("volume"),
                    "entry_price": item.get("entry_price"),
                    "exit_price": item.get("exit_price"),
                    "profit": item.get("profit"),
                    "close_reason": item.get("close_reason"),
                    "opened_at": _iso(item.get("opened_at")),
                    "closed_at": _iso(item.get("closed_at")),
                })
        result: dict = {"stats": stats, "positions": positions}
        if include_closed:
            result["closed_trades"] = closed
        return result

    def _operations_context(
        self, limit: int, *, since_ts: float | None = None,
    ) -> list[dict]:
        items = self._safe_list(
            self.trading_audit.list if self.trading_audit is not None else None, limit,
        )
        result: list[dict] = []
        for item in items:
            created_at = _safe_float(item.get("created_at"))
            if since_ts is not None and (created_at is None or created_at < since_ts):
                continue
            request = item.get("request") if isinstance(item.get("request"), dict) else {}
            result.append({
                "created_at": _iso(created_at),
                "request_type": item.get("request_type"),
                "summary": _request_summary(request, str(item.get("request_type") or "")),
                "status": item.get("status"),
                "error_message": item.get("error_message"),
            })
            if len(result) >= limit:
                break
        return result

    def _risk_context(
        self, limit: int, *, since_ts: float | None = None,
    ) -> list[dict]:
        items = self._safe_list(
            self.risk_audit.list if self.risk_audit is not None else None, limit,
        )
        result: list[dict] = []
        for item in items:
            ts = _safe_float(item.get("ts"))
            if since_ts is not None and (ts is None or ts < since_ts):
                continue
            result.append({
                "ts": _iso(ts),
                "source": item.get("source"),
                "action": item.get("action"),
                "instrument": item.get("instrument"),
                "side": item.get("side"),
                "volume": item.get("volume"),
                "approved": bool(item.get("approved")),
                "reasons": list(item.get("reasons") or []),
            })
            if len(result) >= limit:
                break
        return result

    def _runner_context(
        self, limit: int, *, since_ts: float | None = None,
    ) -> list[dict]:
        if self.runner_store is None:
            return []
        try:
            items = self.runner_store.list_decisions(limit=limit)
        except Exception:  # noqa: BLE001
            return []
        result: list[dict] = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            ts = _safe_float(item.get("ts"))
            if since_ts is not None and (ts is None or ts < since_ts):
                continue
            result.append({
                "ts": _iso(ts),
                "strategy": item.get("strategy"),
                "instrument": item.get("instrument"),
                "timeframe": item.get("timeframe"),
                "signal": item.get("signal"),
                "action": item.get("action"),
                "approved": bool(item.get("approved")),
                "volume": item.get("volume"),
                "price": item.get("price"),
                "stop_loss": item.get("stop_loss"),
                "take_profit": item.get("take_profit"),
                "reasons": list(item.get("reasons") or []),
                "mode": item.get("mode"),
            })
            if len(result) >= limit:
                break
        return result

    def _deals_context(self, limit: int) -> list[dict]:
        if self.history_store is None:
            return []
        try:
            items = self.history_store.list_deals(limit)
        except Exception:  # noqa: BLE001
            return []
        deals: list[dict] = []
        for item in items or []:
            deal = item.get("deal") if isinstance(item, dict) else None
            if not isinstance(deal, dict):
                continue
            profit = deal.get("profit")
            if isinstance(profit, dict):
                profit = profit.get("amount")
            deals.append({
                "event_time": item.get("event_time"),
                "instrument": deal.get("instrument"),
                "type": deal.get("type"),
                "direction": deal.get("direction"),
                "volume": deal.get("volume"),
                "price": deal.get("price"),
                "profit": profit,
                "commission": deal.get("commission"),
                "swap": deal.get("swap"),
            })
        return deals

    def _bars_from_rows(self, rows: Sequence) -> list[Bar]:
        bars: list[Bar] = []
        for row in rows or ():
            if isinstance(row, Bar):
                bars.append(row)
                continue
            if not isinstance(row, dict):
                continue
            raw_time = row.get("t", row.get("ts", row.get("time")))
            try:
                if isinstance(raw_time, datetime):
                    when = parse_time(raw_time)
                elif isinstance(raw_time, (int, float)):
                    when = datetime.fromtimestamp(float(raw_time), timezone.utc)
                elif isinstance(raw_time, str):
                    when = parse_time(raw_time)
                else:
                    continue
                open_price = float(row.get("o", row.get("open", row.get("bid_open"))))
                high = float(row.get("h", row.get("high", open_price)))
                low = float(row.get("l", row.get("low", open_price)))
                close = float(row.get("c", row.get("close", open_price)))
                volume = _safe_float(row.get("v", row.get("volume")), 0.0) or 0.0
            except (TypeError, ValueError):
                continue
            bars.append(Bar(
                time=when, open=open_price, high=high, low=low, close=close,
                volume=volume, bid_open=open_price, ask_open=open_price,
            ))
        bars.sort(key=lambda bar: bar.time)
        return bars

    def _market_context(
        self, now_ts: float, timeframe: str, symbols: Sequence[str],
    ) -> tuple[list[dict], list[str]]:
        if self.candles_provider is None or not symbols:
            return [], []
        step = TIMEFRAME_SECONDS.get(timeframe)
        markets: list[dict] = []
        errors: list[str] = []
        for symbol in symbols:
            try:
                rows = self.candles_provider(symbol, timeframe, self.settings.lookback_bars)
            except Exception as error:  # noqa: BLE001
                errors.append(f"{symbol}: {type(error).__name__}: {error}")
                continue
            bars = self._bars_from_rows(rows or [])
            if step:
                bars = [bar for bar in bars if bar.time.timestamp() + step <= now_ts]
            if len(bars) > self.settings.lookback_bars:
                bars = bars[-self.settings.lookback_bars:]
            if len(bars) < 2:
                errors.append(f"{symbol}: not enough closed {timeframe} candles")
                continue
            closes = [bar.close for bar in bars]
            highs = [bar.high for bar in bars]
            lows = [bar.low for bar in bars]
            last_close = closes[-1]
            change_1 = (
                (closes[-1] / closes[-2] - 1.0) * 100.0 if closes[-2] else None
            )
            change_24 = (
                (closes[-1] / closes[-25] - 1.0) * 100.0 if len(closes) > 24 and closes[-25] else None
            )
            sma20 = sma(closes, 20)[-1]
            sma_gap = (
                (last_close / sma20 - 1.0) * 100.0
                if sma20 is not None and sma20 > 0.0 else None
            )
            rsi_value = rsi(closes, 14)[-1]
            atr_value = average_true_range(highs, lows, closes, 14)[-1]
            atr_pct = (
                atr_value / last_close * 100.0
                if atr_value is not None and last_close > 0.0 else None
            )
            high20 = rolling_max(highs, 20)[-1]
            low20 = rolling_min(lows, 20)[-1]
            range_pos = None
            if high20 is not None and low20 is not None and high20 - low20 > 1e-12:
                range_pos = (last_close - low20) / (high20 - low20) - 0.5
            markets.append({
                "instrument": symbol,
                "timeframe": timeframe,
                "bars": len(bars),
                "last_bar_time": format_time(bars[-1].time),
                "last_close": _round(last_close, 6),
                "change_1_bar_pct": _round(change_1, 3),
                "change_24_bar_pct": _round(change_24, 3),
                "sma_20_gap_pct": _round(sma_gap, 3),
                "rsi_14": _round(rsi_value, 2),
                "atr_14_pct": _round(atr_pct, 3),
                "range_position_20": _round(range_pos, 3),
                "recent_closes": [_round(value, 6) for value in closes[-12:]],
            })
        return markets, errors

    def _quotes_context(self, now_ts: float, symbols: Sequence[str]) -> list[dict]:
        if self.quotes_provider is None:
            return []
        try:
            snapshot = self.quotes_provider()
        except Exception:  # noqa: BLE001
            return []
        if not isinstance(snapshot, dict):
            return []
        quotes = snapshot.get("quotes") if isinstance(snapshot.get("quotes"), dict) else snapshot
        result: list[dict] = []
        for symbol in symbols:
            quote = quotes.get(symbol) if isinstance(quotes, dict) else None
            if not isinstance(quote, dict):
                continue
            received_at = _safe_float(quote.get("received_at"))
            result.append({
                "instrument": symbol,
                "bid": quote.get("bid"),
                "ask": quote.get("ask"),
                "spread": quote.get("spread"),
                "age_s": (
                    _round(now_ts - received_at, 1) if received_at is not None else None
                ),
            })
        return result

    def _symbols_for_context(
        self, positions: Sequence[dict], paper_positions: Sequence[dict],
    ) -> list[str]:
        symbols = self._watchlist_symbols()
        for position in list(positions) + list(paper_positions):
            name = str(position.get("instrument") or "").strip().upper()
            if name and name not in symbols:
                symbols.append(name)
        return symbols[:20]

    def _context_paper_closed_count(self, limit: int) -> int:
        return min(max(int(limit), 0), 50)

    def _push_runner_position_context(self) -> list[dict]:
        if self.runner_store is None:
            return []
        try:
            rows = self.runner_store.list_positions()
        except Exception:  # noqa: BLE001
            return []
        return [
            {
                "strategy": row.get("strategy"),
                "instrument": row.get("instrument"),
                "side": row.get("side"),
                "volume": row.get("volume"),
                "status": row.get("status"),
            }
            for row in rows or []
            if isinstance(row, dict)
        ]

    # -- brief context and suggestions ------------------------------------
    def _build_brief_context(self, now_ts: float, timeframe: str) -> dict:
        day = datetime.fromtimestamp(now_ts, timezone.utc).strftime("%Y-%m-%d")
        day_start = datetime.fromtimestamp(now_ts, timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0,
        ).timestamp()
        account, account_error = self._account_context()
        trading = self._trading_context()
        paper = self._paper_context(now_ts)
        paper_positions = (paper or {}).get("positions") or []
        symbols = self._symbols_for_context(trading.get("positions") or [], paper_positions)
        markets, market_errors = self._market_context(now_ts, timeframe, symbols)
        quotes = self._quotes_context(now_ts, symbols)
        operations = self._operations_context(50, since_ts=day_start)
        risk = self._risk_context(100, since_ts=day_start)
        runner = self._runner_context(100, since_ts=day_start)
        risk_recent = risk[:20]
        runner_recent = runner[:20]
        return {
            "kind": "daily_brief",
            "day": day,
            "generated_at": _iso(now_ts),
            "timeframe": timeframe,
            "account": account,
            "account_error": account_error,
            "kill_switch": self._kill_switch_context(),
            "trading": trading,
            "runner_positions": self._push_runner_position_context(),
            "paper": paper,
            "operations_today": operations,
            "risk_today": {
                "approved": sum(1 for item in risk if item["approved"]),
                "rejected": sum(1 for item in risk if not item["approved"]),
                "recent": risk_recent,
            },
            "runner_today": {
                "approved": sum(1 for item in runner if item["approved"]),
                "rejected": sum(1 for item in runner if not item["approved"]),
                "recent": runner_recent,
            },
            "markets": markets,
            "market_errors": market_errors,
            "quotes": quotes,
        }

    def _brief_suggestions(self, context: dict) -> list[str]:
        suggestions: list[str] = []
        kill = context.get("kill_switch") or {}
        if kill.get("active"):
            suggestions.append(
                "The kill switch is active and blocks new exposure; clear it only after "
                "reviewing the reason recorded in the risk controls."
            )
        account = context.get("account")
        if account is None:
            suggestions.append(
                "Account data is unavailable; treat exposure and margin figures as incomplete."
            )
        elif account.get("stale"):
            suggestions.append(
                "The account snapshot is marked stale; verify equity and margin before sizing orders."
            )
        operations = context.get("operations_today") or []
        pending = sum(1 for item in operations if item.get("status") == "pending")
        if pending:
            suggestions.append(
                f"{pending} operation(s) are still pending; reconcile before submitting more orders."
            )
        risk = context.get("risk_today") or {}
        if risk.get("rejected"):
            reasons = Counter(
                reason
                for item in risk.get("recent") or []
                if not item.get("approved")
                for reason in (item.get("reasons") or [])
            )
            top = f" (most common: {reasons.most_common(1)[0][0]})" if reasons else ""
            suggestions.append(
                f"Review the {risk['rejected']} risk rejection(s) today{top}; adjust order "
                "sizing or stop placement rather than bypassing the gates."
            )
        runner = context.get("runner_today") or {}
        if runner.get("rejected"):
            suggestions.append(
                f"{runner['rejected']} strategy-runner intent(s) were rejected today; inspect "
                "the recorded decision reasons."
            )
        errors = context.get("market_errors") or []
        if errors:
            suggestions.append(
                f"Market context is incomplete for {len(errors)} symbol(s); refresh local "
                "candle history before relying on signals."
            )
        markets = context.get("markets") or []
        if markets:
            hottest = max(
                markets,
                key=lambda item: abs(float(item.get("change_24_bar_pct") or 0.0)),
            )
            change = hottest.get("change_24_bar_pct")
            if change is not None:
                suggestions.append(
                    f"Largest 24-bar move in the watchlist: {hottest['instrument']} "
                    f"{change:+.2f}%; check volatility and position sizing around it."
                )
        positions = (context.get("trading") or {}).get("positions") or []
        if not positions and not ((context.get("paper") or {}).get("positions") or []):
            suggestions.append("No open demo or paper positions are currently recorded locally.")
        return suggestions

    # -- review context and suggestions -----------------------------------
    def _build_review_context(
        self, now_ts: float, timeframe: str, limit: int,
    ) -> dict:
        account, account_error = self._account_context()
        paper = self._paper_context(now_ts, include_closed=self._context_paper_closed_count(limit))
        paper_positions = (paper or {}).get("positions") or []
        trading = self._trading_context()
        symbols = self._symbols_for_context(
            list(trading.get("positions") or []) + list(paper_positions), paper_positions,
        )
        markets, market_errors = self._market_context(now_ts, timeframe, symbols)
        operations = self._operations_context(limit)
        risk = self._risk_context(limit)
        runner = self._runner_context(limit)
        deals = self._deals_context(limit)
        risk_reasons = Counter(
            reason for item in risk if not item.get("approved")
            for reason in (item.get("reasons") or [])
        )
        runner_reasons = Counter(
            reason for item in runner if not item.get("approved")
            for reason in (item.get("reasons") or [])
        )
        operation_status = Counter(str(item.get("status") or "") for item in operations)
        runner_actions = Counter(str(item.get("action") or "") for item in runner)
        closed = (paper or {}).get("closed_trades") or []
        stats = (paper or {}).get("stats") or {}
        context = {
            "kind": "trade_review",
            "generated_at": _iso(now_ts),
            "timeframe": timeframe,
            "limit": limit,
            "account": account,
            "account_error": account_error,
            "kill_switch": self._kill_switch_context(),
            "operations": operations,
            "risk": {
                "approved": sum(1 for item in risk if item["approved"]),
                "rejected": sum(1 for item in risk if not item["approved"]),
                "reasons": dict(risk_reasons),
                "recent": risk[:25],
            },
            "runner": {
                "approved": sum(1 for item in runner if item["approved"]),
                "rejected": sum(1 for item in runner if not item["approved"]),
                "actions": dict(runner_actions),
                "reasons": dict(runner_reasons),
                "recent": runner[:25],
            },
            "paper": paper,
            "deals": deals,
            "markets": markets,
            "market_errors": market_errors,
            "metrics": {
                "operations_total": len(operations),
                "operations_confirmed": operation_status.get("confirmed", 0),
                "operations_pending": operation_status.get("pending", 0),
                "operations_errors": (
                    operation_status.get("rejected", 0)
                    + operation_status.get("failed", 0)
                    + operation_status.get("error", 0)
                ),
                "risk_approved": sum(1 for item in risk if item["approved"]),
                "risk_rejected": sum(1 for item in risk if not item["approved"]),
                "runner_approved": sum(1 for item in runner if item["approved"]),
                "runner_rejected": sum(1 for item in runner if not item["approved"]),
                "paper_closed_trades": stats.get("trades"),
                "paper_realized_pnl": stats.get("realized_pnl"),
                "paper_win_rate_pct": stats.get("win_rate_pct"),
                "demo_deals": len(deals),
            },
        }
        return context

    def _review_suggestions(self, context: dict) -> list[str]:
        suggestions: list[str] = []
        metrics = context.get("metrics") or {}
        if metrics.get("operations_pending"):
            suggestions.append(
                f"{metrics['operations_pending']} operation(s) remain pending; reconcile and "
                "confirm their final status before placing new orders."
            )
        if metrics.get("operations_errors"):
            suggestions.append(
                f"{metrics['operations_errors']} operation(s) ended rejected or failed; inspect "
                "the error messages and audit trail before retrying."
            )
        risk = context.get("risk") or {}
        if risk.get("rejected"):
            reasons = risk.get("reasons") or {}
            if reasons:
                top_reason, count = max(reasons.items(), key=lambda item: (item[1], item[0]))
                suggestions.append(
                    f"Top risk rejection reason ({count} occurrence(s)): {top_reason}. Review "
                    "position sizing or stop distance instead of relaxing risk limits casually."
                )
            else:
                suggestions.append(
                    f"{risk['rejected']} risk decision(s) were rejected; review the recorded reasons."
                )
        runner = context.get("runner") or {}
        if runner.get("rejected"):
            reasons = runner.get("reasons") or {}
            detail = ""
            if reasons:
                top_reason, count = max(reasons.items(), key=lambda item: (item[1], item[0]))
                detail = f" (top: {top_reason}, {count}x)"
            suggestions.append(
                f"{runner['rejected']} strategy-runner intent(s) were rejected{detail}; check "
                "strategy sizing and instrument constraints."
            )
        paper = context.get("paper") or {}
        closed = paper.get("closed_trades") or []
        if closed:
            losses = [trade for trade in closed if _safe_float(trade.get("profit"), 0.0) < 0.0]
            stop_exits = [trade for trade in closed if trade.get("close_reason") == "stop loss"]
            if losses:
                suggestions.append(
                    f"{len(losses)} of {len(closed)} recent closed paper trade(s) were losses"
                    + (f", including {len(stop_exits)} at the stop loss" if stop_exits else "")
                    + "; review stop distance and volatility regime. Paper results omit swap, "
                    "commission, and extra slippage."
                )
        if not closed and not (context.get("deals") or []):
            suggestions.append(
                "Not enough closed paper trades or cached demo deals for a meaningful review; "
                "keep collecting forward-test records."
            )
        if context.get("market_errors"):
            suggestions.append(
                "Some symbols lacked closed candle context; refresh market data before relying "
                "on this review."
            )
        if (context.get("kill_switch") or {}).get("active"):
            suggestions.append(
                "The kill switch was active; confirm whether new exposure should remain blocked."
            )
        return suggestions

    # -- LLM handling ------------------------------------------------------
    def _resolve_use_llm(self, use_llm: bool | None) -> bool:
        if use_llm is None:
            return bool(self.settings.llm_enabled)
        if use_llm and not self.settings.llm_enabled:
            raise ConfigError(
                "LLM reports are disabled. Set INTEL_LLM_ENABLED=1 to enable them."
            )
        return bool(use_llm)

    def _llm_engine(self):
        if self._llm is None:
            self._llm = AnthropicLLM(
                model=self.settings.llm_model,
                max_tokens=self.settings.llm_max_tokens,
                effort=self.settings.llm_effort,
                api_key=self.settings.llm_api_key,
            )
        return self._llm

    def _llm_report(self, kind: str, context: dict) -> dict:
        safe_context = _strip_sensitive(copy.deepcopy(context))
        if kind == "daily_brief":
            system = BRIEF_SYSTEM_PROMPT
            prompt = build_brief_prompt(safe_context)
        else:
            system = REVIEW_SYSTEM_PROMPT
            prompt = build_review_prompt(safe_context)
        result = self._llm_engine().complete(system=system, prompt=prompt)
        return {
            "text": append_advisory(result["text"]),
            "model": result.get("model") or self.settings.llm_model,
            "usage": result.get("usage") or {},
        }

    # -- public API --------------------------------------------------------
    def _check_enabled(self) -> None:
        if not self.settings.enabled:
            raise ConfigError("Intelligence reports are disabled. Set INTEL_ENABLED=1.")

    @staticmethod
    def _timeframe(value: str | None, default: str) -> str:
        timeframe = (value or default).strip().upper()
        if timeframe not in TIMEFRAME_SECONDS:
            raise ConfigError(f"Unsupported timeframe: {timeframe!r}")
        return timeframe

    def daily_brief(
        self, now: float | None = None, *, use_llm: bool | None = None,
        timeframe: str | None = None,
    ) -> dict:
        self._check_enabled()
        now_ts = self.clock() if now is None else float(now)
        tf = self._timeframe(timeframe, self.settings.market_timeframe)
        want_llm = self._resolve_use_llm(use_llm)
        context = self._build_brief_context(now_ts, tf)
        suggestions = self._brief_suggestions(context)
        generated_at = _iso(now_ts) or ""
        content_md = render_daily_brief(context, suggestions, generated_at)
        mode = "deterministic"
        model = None
        llm_error = None
        metrics: dict = {}
        if want_llm:
            try:
                llm_result = self._llm_report("daily_brief", context)
            except LLMError as error:
                llm_error = f"{type(error).__name__}: {error}"
            else:
                content_md = llm_result["text"]
                mode = "llm"
                model = llm_result["model"]
                metrics["llm_usage"] = llm_result["usage"]
        day = context["day"]
        path = self.settings.report_dir / f"{day}_daily_brief.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content_md, encoding="utf-8")
        return self.store.record(
            kind="daily_brief", generated_at=generated_at, mode=mode, model=model,
            path=str(path), content_md=content_md, context=context, metrics=metrics,
            suggestions=suggestions, llm_error=llm_error, now=now_ts,
        )

    def trade_review(
        self, now: float | None = None, *, limit: int = 50,
        use_llm: bool | None = None, timeframe: str | None = None,
    ) -> dict:
        self._check_enabled()
        limit = int(limit)
        if not 1 <= limit <= 500:
            raise ConfigError("limit must be between 1 and 500")
        now_ts = self.clock() if now is None else float(now)
        tf = self._timeframe(timeframe, self.settings.market_timeframe)
        want_llm = self._resolve_use_llm(use_llm)
        context = self._build_review_context(now_ts, tf, limit)
        suggestions = self._review_suggestions(context)
        generated_at = _iso(now_ts) or ""
        content_md = render_trade_review(context, suggestions, generated_at)
        mode = "deterministic"
        model = None
        llm_error = None
        metrics = dict(context.get("metrics") or {})
        if want_llm:
            try:
                llm_result = self._llm_report("trade_review", context)
            except LLMError as error:
                llm_error = f"{type(error).__name__}: {error}"
            else:
                content_md = llm_result["text"]
                mode = "llm"
                model = llm_result["model"]
                metrics["llm_usage"] = llm_result["usage"]
        stamp = datetime.fromtimestamp(now_ts, timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.settings.report_dir / f"{stamp}_trade_review.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content_md, encoding="utf-8")
        return self.store.record(
            kind="trade_review", generated_at=generated_at, mode=mode, model=model,
            path=str(path), content_md=content_md, context=context, metrics=metrics,
            suggestions=suggestions, llm_error=llm_error, now=now_ts,
        )

    def reports(
        self, *, kind: str | None = None, limit: int = 20, include_content: bool = True,
    ) -> dict:
        if kind is not None and kind not in ("daily_brief", "trade_review"):
            raise ConfigError("kind must be 'daily_brief' or 'trade_review'")
        if not 1 <= int(limit) <= 100:
            raise ConfigError("limit must be between 1 and 100")
        items = self.store.list_reports(
            kind=kind, limit=int(limit), include_content=include_content,
        )
        return {"kind": kind, "count": len(items), "reports": items}

    def status(self) -> dict:
        now_ts = self.clock()
        latest_brief = self.store.latest("daily_brief")
        latest_review = self.store.latest("trade_review")
        summary = lambda item: {  # noqa: E731
            key: item.get(key)
            for key in ("id", "created_at", "generated_at", "kind", "mode", "model", "path", "llm_error")
        } if item else None
        return {
            "enabled": self.settings.enabled,
            "advisory_only": True,
            "llm": {
                "enabled": self.settings.llm_enabled,
                "available": True if self._llm is not None else llm_available(),
                "provider": "anthropic",
                "model": self.settings.llm_model,
                "effort": self.settings.llm_effort,
                "max_tokens": self.settings.llm_max_tokens,
            },
            "limits": {
                "lookback_bars": self.settings.lookback_bars,
                "market_timeframe": self.settings.market_timeframe,
            },
            "reports": {
                "total": self.store.count(),
                "daily_brief": self.store.count("daily_brief"),
                "trade_review": self.store.count("trade_review"),
                "latest_brief": summary(latest_brief),
                "latest_review": summary(latest_review),
            },
            "models": self._model_registry.list_models(),
            "report_dir": str(self.settings.report_dir),
            "model_dir": str(self.settings.model_dir),
            "checked_at": now_ts,
        }
