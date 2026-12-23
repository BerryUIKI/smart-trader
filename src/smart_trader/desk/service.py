"""Desk service: wires the Exness session, data layer, quote feed and account summary."""
from __future__ import annotations

import re
import threading
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..data.candles import CandleService
from ..data.catalog import Catalog
from ..data.quotes import QuoteStore, TicksFeed
from ..data.store import Store
from ..exness.config import Config
from ..exness.discovery import AccessPointCache
from ..exness.errors import ApiError, ConfigError, TransportError
from ..exness.market_data import TIMEFRAME_SECONDS
from ..exness.session import ExnessSession
from ..exness.transport import ExnessClient
from ..intelligence.config import IntelligenceSettings, load_intelligence_settings
from ..intelligence.service import IntelligenceService
from ..intelligence.store import IntelligenceStore
from ..risk.audit import RiskAuditLog
from ..risk.config import RiskSettings, load_risk_settings
from ..risk.engine import RiskEngine
from ..runner.config import RunnerSettings, load_runner_settings
from ..runner.paper import PaperBroker
from ..runner.runner import RunnerThread, StrategyRunner
from ..runner.store import RunnerStore
from ..trading.audit import TradingAuditLog
from ..trading.client import TradingClient
from ..trading.events import EventsFeed
from ..trading.history import HistoryService, TradingHistoryStore
from ..trading.service import TradingService
from ..trading.state import TradingState
from .config import DeskSettings

INSTRUMENT_RE = re.compile(r"^[A-Z0-9._-]{1,11}$")
STARTUP_RECONCILE_DAYS = 7


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class DeskService:
    def __init__(self, config: Config, settings: DeskSettings, *, store: Store | None = None,
                 session: ExnessSession | None = None, client: ExnessClient | None = None,
                 cache: AccessPointCache | None = None,
                 risk_settings: RiskSettings | None = None,
                 runner_settings: RunnerSettings | None = None,
                 intelligence_settings: IntelligenceSettings | None = None):
        self.config = config
        self.settings = settings
        self.store = store or Store(settings.db_path)
        self.client = client or ExnessClient(config)
        self.cache = cache if cache is not None else AccessPointCache(
            Path(config.env_file).parent / ".cache" / "access_point.json"
        )
        self.session = session or ExnessSession(self.client, config, self.cache)
        self.catalog = Catalog(self.session, self.store, conditions_ttl=settings.conditions_ttl)
        self.candles = CandleService(self.session, self.store)
        self.quotes = QuoteStore()
        self.trading_audit = TradingAuditLog(self.store.path)
        self.trading_state = TradingState(self.trading_audit)
        self.trading_client = TradingClient(self.session, self.config.account_id)
        self.history_store = TradingHistoryStore(self.store.path)
        self.history = HistoryService(self.session, self.config.account_id, self.history_store)
        env_file = Path(config.env_file)
        self.risk_settings = risk_settings or load_risk_settings(env_file, base_dir=env_file.parent)
        self.risk_audit = RiskAuditLog(self.store.path)
        self.risk = RiskEngine(
            self.risk_settings,
            catalog=self.catalog,
            quotes_provider=lambda: self.quotes.snapshot().get("quotes", {}),
            state=self.trading_state,
            account_provider=self.account_summary,
            audit=self.risk_audit,
        )
        self.trading = TradingService(
            self.session, self.config.account_id, self.catalog, self.trading_state,
            enabled=settings.trading_enabled, client=self.trading_client,
            risk=self.risk, history=self.history,
        )
        self.runner_settings = runner_settings or load_runner_settings(
            env_file, base_dir=env_file.parent
        )
        self.runner_store = RunnerStore(self.runner_settings.db_path)
        quotes_provider = lambda: self.quotes.snapshot().get("quotes", {})  # noqa: E731
        self.paper = PaperBroker(
            self.runner_settings.db_path,
            initial_balance=self.runner_settings.initial_balance,
            currency=self.runner_settings.paper_currency,
            leverage=self.runner_settings.paper_leverage,
            catalog=self.catalog,
            quotes_provider=quotes_provider,
        )
        self.paper_risk = RiskEngine(
            self.risk_settings,
            catalog=self.catalog,
            quotes_provider=quotes_provider,
            state=None,
            account_provider=self.paper.account_summary,
            audit=self.risk_audit,
        )
        self.runner = StrategyRunner(
            self.runner_settings,
            catalog=self.catalog,
            candles=self.candles,
            quotes_provider=quotes_provider,
            store=self.runner_store,
            paper=self.paper,
            risk=self.paper_risk,
            trading=self.trading,
            account_provider=self.account_summary,
        )
        self.intel_settings = intelligence_settings or load_intelligence_settings(
            env_file, base_dir=env_file.parent
        )
        self.intel_store = IntelligenceStore(self.intel_settings.db_path)
        self.intel = IntelligenceService(
            self.intel_settings,
            store=self.intel_store,
            trading_audit=self.trading_audit,
            risk_audit=self.risk_audit,
            runner_store=self.runner_store,
            history_store=self.history_store,
            paper=self.paper,
            trading_state=self.trading_state,
            account_provider=self.account_summary,
            quotes_provider=quotes_provider,
            risk_status_provider=self.risk.status,
            candles_provider=lambda instrument, timeframe, limit: self.store.get_candles(
                instrument, timeframe, limit=limit
            ),
            watchlist_provider=self.active_watchlist,
        )
        self.watchlist: list[str] = []
        self._feed: TicksFeed | None = None
        self._events_feed: EventsFeed | None = None
        self._reconcile_thread: threading.Thread | None = None
        self._runner_thread: RunnerThread | None = None
        self._reconcile_error: str | None = None
        self._started = False
        self._account_lock = threading.Lock()
        self._account_cache: dict | None = None
        self._account_cached_at = 0.0
        self._account_details: dict | None = None

    # -- lifecycle --------------------------------------------------------
    def start(self, *, auto_runner: bool = True) -> None:
        if self._started:
            return
        self.session.connect()
        available = set(self.catalog.instruments())
        self.watchlist = [s for s in self.settings.watchlist if not available or s in available]
        if self.watchlist:
            path = f"/v1/server-events/accounts/{self.config.account_id}/ws/ticks"
            self._feed = TicksFeed(
                self.session.access_point, path,
                api_key=self.config.api_key, private_key=self.config.private_key,
                instruments=self.watchlist, store=self.quotes,
            )
            self._feed.start()
        events_path = f"/v1/server-events/accounts/{self.config.account_id}/ws/events"
        self._events_feed = EventsFeed(
            self.session.access_point, events_path,
            api_key=self.config.api_key, private_key=self.config.private_key,
            state=self.trading_state,
        )
        self._events_feed.start()
        self._reconcile_thread = threading.Thread(
            target=self._startup_reconcile, name="startup-reconcile", daemon=True
        )
        self._reconcile_thread.start()
        if auto_runner and self.runner_settings.enabled:
            self._runner_thread = RunnerThread(self.runner, self.runner_settings.interval_s)
            self._runner_thread.start()
        self._started = True

    def _startup_reconcile(self) -> None:
        try:
            self.trading.reconcile(days=STARTUP_RECONCILE_DAYS)
            self._reconcile_error = None
        except Exception as error:  # noqa: BLE001 - startup reconciliation must never crash the desk
            self._reconcile_error = f"{type(error).__name__}: {error}"

    def stop(self) -> None:
        if self._runner_thread is not None:
            self._runner_thread.stop()
            self._runner_thread = None
        if self._events_feed is not None:
            self._events_feed.stop()
            self._events_feed = None
        if self._feed is not None:
            self._feed.stop()
            self._feed = None
        self._started = False

    # -- reads ------------------------------------------------------------
    def instruments_payload(self) -> dict:
        names = self.catalog.instruments()
        conditions: dict[str, dict] = {}
        for symbol in self.active_watchlist():
            try:
                data = self.catalog.conditions(symbol)
                conditions[symbol] = {
                    "point_digits": data.get("point_digits"),
                    "volume_min": data.get("volume_min"),
                    "volume_max": data.get("volume_max"),
                    "volume_step": data.get("volume_step"),
                    "exec_mode": data.get("exec_mode"),
                    "trade_mode": data.get("trade_mode"),
                    "description": data.get("description"),
                    "category": data.get("category"),
                }
            except (ApiError, TransportError) as error:
                conditions[symbol] = {"error": str(error)}
        return {"instruments": names, "watchlist": self.active_watchlist(), "conditions": conditions}

    def active_watchlist(self) -> list[str]:
        return list(self.watchlist or self.settings.watchlist)

    def candles_payload(self, instrument: str, timeframe: str = "H1", bars: int | None = None) -> dict:
        instrument = (instrument or "").strip().upper()
        timeframe = (timeframe or "H1").strip().upper()
        if not INSTRUMENT_RE.fullmatch(instrument):
            raise ConfigError(f"Invalid instrument: {instrument!r}")
        if timeframe not in TIMEFRAME_SECONDS:
            raise ConfigError(f"Unsupported timeframe: {timeframe!r}. Available: {' '.join(TIMEFRAME_SECONDS)}")
        if bars is not None and not (1 <= bars <= 5000):
            raise ConfigError("bars must be between 1 and 5000")
        rows = self.candles.fetch(instrument, timeframe, bars)
        return {"instrument": instrument, "timeframe": timeframe, "candles": rows}

    def quotes_snapshot(self) -> dict:
        snap = self.quotes.snapshot()
        snap["watchlist"] = self.active_watchlist()
        return snap

    # -- trading ----------------------------------------------------------
    def trading_state_payload(self) -> dict:
        return self.trading.state_snapshot()

    def trading_open_position(self, payload: dict, idempotency_key: str | None = None) -> dict:
        return self.trading.open_position(payload, idempotency_key=idempotency_key)

    def trading_place_order(self, payload: dict, idempotency_key: str | None = None) -> dict:
        return self.trading.place_pending_order(payload, idempotency_key=idempotency_key)

    def trading_modify_order(self, order_id: str, payload: dict,
                             idempotency_key: str | None = None) -> dict:
        return self.trading.modify_order(order_id, payload, idempotency_key=idempotency_key)

    def trading_cancel_order(self, order_id: str, idempotency_key: str | None = None) -> dict:
        return self.trading.cancel_order(order_id, idempotency_key=idempotency_key)

    def trading_close_position(self, position_id: str, *, volume=None, price=None, deviation=None,
                               close_by_position_id=None, idempotency_key: str | None = None) -> dict:
        return self.trading.close_position(
            position_id, volume=volume, price=price, deviation=deviation,
            close_by_position_id=close_by_position_id, idempotency_key=idempotency_key,
        )

    def trading_operation_status(self, operation_id: str) -> dict:
        return self.trading.operation_status(operation_id)

    def trading_history(self, kind: str = "deals", limit: int = 100) -> dict:
        kind = (kind or "deals").strip().lower()
        if kind not in ("deals", "orders"):
            raise ConfigError("kind must be 'deals' or 'orders'")
        if not (1 <= limit <= 500):
            raise ConfigError("limit must be between 1 and 500")
        items = self.history.list_deals(limit) if kind == "deals" else self.history.list_orders(limit)
        return {"kind": kind, "items": items, "count": len(items)}

    def trading_reconcile(self, days: int | None = None) -> dict:
        return self.trading.reconcile(days=days)

    # -- risk -------------------------------------------------------------
    def risk_status(self) -> dict:
        return self.risk.status()

    def set_kill_switch(self, active: bool, reason: str | None = None) -> dict:
        self.risk.set_kill_switch(bool(active), reason)
        return self.risk.status()

    # -- strategy runner --------------------------------------------------
    def runner_status(self) -> dict:
        return self.runner.status()

    def runner_run(self) -> dict:
        return self.runner.run_once()

    def runner_report(self) -> dict:
        return self.runner.write_report()

    def runner_reset(self) -> dict:
        return self.runner.reset()

    # -- read-only intelligence -------------------------------------------
    def intelligence_status(self) -> dict:
        return self.intel.status()

    def intelligence_reports(self, kind: str | None = None, limit: int = 20,
                             include_content: bool = True) -> dict:
        return self.intel.reports(kind=kind, limit=limit, include_content=include_content)

    def intelligence_brief(self, use_llm: bool | None = None,
                           timeframe: str | None = None) -> dict:
        return self.intel.daily_brief(use_llm=use_llm, timeframe=timeframe)

    def intelligence_review(self, limit: int = 50, use_llm: bool | None = None,
                            timeframe: str | None = None) -> dict:
        return self.intel.trade_review(limit=limit, use_llm=use_llm, timeframe=timeframe)

    def _details(self) -> dict:
        with self._account_lock:
            if self._account_details is not None:
                return self._account_details
        data = self.session.get_json(f"/v1/configuration/accounts/{self.config.account_id}/account")
        with self._account_lock:
            self._account_details = data
        return data

    def account_summary(self) -> dict:
        ttl = self.settings.account_cache_ttl
        now = time.time()
        with self._account_lock:
            if self._account_cache is not None and (now - self._account_cached_at) <= ttl:
                return self._account_cache
        try:
            details = self._details()
            snapshot = self.session.get_json(f"/v1/trading/accounts/{self.config.account_id}/snapshot")
        except (ApiError, TransportError) as error:
            with self._account_lock:
                if self._account_cache is not None:
                    cached = dict(self._account_cache)
                    cached["stale"] = True
                    cached["error"] = str(error)
                    return cached
            raise

        state = snapshot.get("account_state") or {}
        equity = _to_decimal(state.get("equity"))
        used = _to_decimal(state.get("used_margin"))
        derived: dict[str, str | None] = {"free_margin": None, "margin_level": None}
        if equity is not None and used is not None:
            derived["free_margin"] = str(equity - used)
            if used > 0:
                derived["margin_level"] = str((equity / used * 100).quantize(Decimal("0.01")))
        acct_settings = details.get("settings") or {}
        summary = {
            "account": {
                "account_id": details.get("account_id", self.config.account_id),
                "account_type": details.get("account_type"),
                "is_demo": details.get("is_demo"),
                "currency": acct_settings.get("currency"),
                "leverage": acct_settings.get("leverage") or state.get("leverage"),
                "margin_call_level": acct_settings.get("margin_call_level"),
                "stopout_level": acct_settings.get("stopout_level"),
                "trade_mode": acct_settings.get("trade_mode"),
                "account_status": acct_settings.get("account_status"),
            },
            "account_state": state,
            "derived": derived,
            "orders": snapshot.get("orders") or [],
            "positions": snapshot.get("positions") or [],
            "fetched_at": now,
            "stale": False,
        }
        with self._account_lock:
            self._account_cache = summary
            self._account_cached_at = now
        return summary
