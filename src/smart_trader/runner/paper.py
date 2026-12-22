"""Paper broker: local simulated account, positions, deals and equity snapshots in SQLite.

Market orders fill at the current quote (ask for buys, bid for sells). Stop-loss and
take-profit levels are monitored on quote updates in `mark_to_market`, closing at the
current bid (long) or ask (short). Swap, commission and extra slippage are not modeled.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from ..exness.errors import ApiError, ConfigError, TransportError
from ..risk.pricing import (
    dec,
    margin_for,
    num,
    position_profit,
    quote_price,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_account (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    currency TEXT NOT NULL,
    balance TEXT NOT NULL,
    initial_balance TEXT NOT NULL,
    leverage TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_positions (
    position_id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy TEXT NOT NULL,
    instrument TEXT NOT NULL,
    side TEXT NOT NULL,
    volume TEXT NOT NULL,
    entry_price TEXT NOT NULL,
    stop_loss TEXT,
    take_profit TEXT,
    opened_at REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    closed_at REAL,
    exit_price TEXT,
    profit TEXT,
    close_reason TEXT,
    client_request_id TEXT NOT NULL UNIQUE,
    comment TEXT
);
CREATE INDEX IF NOT EXISTS idx_paper_positions_status ON paper_positions(status);
CREATE TABLE IF NOT EXISTS paper_deals (
    deal_id INTEGER PRIMARY KEY AUTOINCREMENT,
    position_id INTEGER NOT NULL,
    strategy TEXT NOT NULL,
    instrument TEXT NOT NULL,
    side TEXT NOT NULL,
    volume TEXT NOT NULL,
    price TEXT NOT NULL,
    profit TEXT NOT NULL,
    kind TEXT NOT NULL,
    reason TEXT,
    ts REAL NOT NULL,
    client_request_id TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS paper_equity (
    ts REAL PRIMARY KEY,
    balance TEXT NOT NULL,
    equity TEXT NOT NULL,
    used_margin TEXT NOT NULL
);
"""

_POSITION_COLUMNS = (
    "position_id, strategy, instrument, side, volume, entry_price, stop_loss, take_profit, "
    "opened_at, status, closed_at, exit_price, profit, close_reason, client_request_id, comment"
)
_DEAL_COLUMNS = (
    "deal_id, position_id, strategy, instrument, side, volume, price, profit, kind, reason, ts, "
    "client_request_id"
)


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


class PaperBroker:
    def __init__(self, path: Path | str, *, initial_balance: Decimal = Decimal("3000"),
                 currency: str = "USD", leverage: Decimal = Decimal("2000"),
                 catalog=None, quotes_provider=None, clock=time.time):
        self.path = Path(path)
        self.initial_balance = Decimal(str(initial_balance))
        self.currency = currency.upper()
        self.leverage = Decimal(str(leverage))
        self.catalog = catalog
        self.quotes_provider = quotes_provider or (lambda: {})
        self.clock = clock
        self._lock = threading.RLock()
        if str(self.path.parent) not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            row = conn.execute("SELECT id FROM paper_account WHERE id = 1").fetchone()
            if row is None:
                now = self.clock()
                conn.execute(
                    "INSERT INTO paper_account (id, currency, balance, initial_balance, leverage, "
                    "created_at, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?)",
                    (
                        self.currency, num(self.initial_balance), num(self.initial_balance),
                        num(self.leverage), now, now,
                    ),
                )

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.row_factory = sqlite3.Row
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # -- helpers -----------------------------------------------------------
    def _quotes(self) -> dict:
        data = self.quotes_provider() or {}
        if isinstance(data, dict) and isinstance(data.get("quotes"), dict):
            data = data["quotes"]
        return data if isinstance(data, dict) else {}

    def _conditions(self, instrument: str) -> dict | None:
        if self.catalog is None:
            return None
        try:
            data = self.catalog.conditions(instrument)
        except (ApiError, TransportError):
            return None
        return data if isinstance(data, dict) else None

    def _account_row(self) -> dict:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT currency, balance, initial_balance, leverage, created_at, updated_at "
                "FROM paper_account WHERE id = 1"
            ).fetchone()
        return dict(row) if row is not None else {
            "currency": self.currency, "balance": num(self.initial_balance),
            "initial_balance": num(self.initial_balance), "leverage": num(self.leverage),
            "created_at": None, "updated_at": None,
        }

    def _position_rows(self, status: str | None = "open") -> list[sqlite3.Row]:
        query = f"SELECT {_POSITION_COLUMNS} FROM paper_positions"
        params: list = []
        if status is not None:
            query += " WHERE status = ?"
            params.append(status)
        query += " ORDER BY opened_at, position_id"
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def _position_row(self, position_id) -> sqlite3.Row | None:
        try:
            key = int(str(position_id))
        except (TypeError, ValueError):
            return None
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {_POSITION_COLUMNS} FROM paper_positions WHERE position_id = ?", (key,)
            ).fetchone()

    def _position_dict(self, row: sqlite3.Row, quotes: dict | None = None,
                       conditions_cache: dict | None = None) -> dict:
        quotes = self._quotes() if quotes is None else quotes
        cache = {} if conditions_cache is None else conditions_cache
        account = self._account_row()
        currency = account["currency"]
        side = row["side"]
        instrument = row["instrument"]
        result = {
            "position_id": str(row["position_id"]),
            "strategy": row["strategy"],
            "instrument": instrument,
            "side": side,
            "direction": side,
            "volume": row["volume"],
            "entry_price": row["entry_price"],
            "stop_loss_price": row["stop_loss"],
            "take_profit_price": row["take_profit"],
            "opened_at": row["opened_at"],
            "status": row["status"],
            "state": row["status"],
            "closed_at": row["closed_at"],
            "exit_price": row["exit_price"],
            "profit": row["profit"],
            "close_reason": row["close_reason"],
            "client_request_id": row["client_request_id"],
            "comment": row["comment"],
        }
        if row["status"] == "open":
            if instrument not in cache:
                cache[instrument] = self._conditions(instrument)
            conditions = cache[instrument]
            quote = quotes.get(instrument)
            unrealized = None
            if conditions and isinstance(quote, dict):
                exit_side = "sell" if side == "buy" else "buy"
                exit_price = quote_price(quote, exit_side)
                if exit_price is not None:
                    unrealized = position_profit(
                        instrument, side, row["volume"], row["entry_price"], exit_price,
                        conditions, quotes, currency,
                    )
            result["unrealized_profit"] = None if unrealized is None else num(_q2(unrealized))
        return result

    def _account_numbers(self, now: float | None = None) -> dict:
        account = self._account_row()
        currency = account["currency"]
        leverage = dec(account["leverage"]) or Decimal("0")
        balance = dec(account["balance"]) or Decimal("0")
        quotes = self._quotes()
        unrealized = Decimal("0")
        used_margin = Decimal("0")
        conditions_cache: dict = {}
        for row in self._position_rows("open"):
            instrument = row["instrument"]
            if instrument not in conditions_cache:
                conditions_cache[instrument] = self._conditions(instrument)
            conditions = conditions_cache[instrument]
            quote = quotes.get(instrument)
            if not conditions or not isinstance(quote, dict):
                continue
            side = row["side"]
            volume = dec(row["volume"])
            exit_side = "sell" if side == "buy" else "buy"
            exit_price = quote_price(quote, exit_side)
            if exit_price is not None:
                profit = position_profit(
                    instrument, side, volume, row["entry_price"], exit_price,
                    conditions, quotes, currency,
                )
                if profit is not None:
                    unrealized += profit
            margin_price = quote_price(quote, side) or dec(row["entry_price"])
            margin = margin_for(
                instrument, volume, margin_price, side, conditions, quotes, currency, leverage
            )
            if margin is not None:
                used_margin += margin
        equity = balance + unrealized
        return {
            "currency": currency,
            "leverage": leverage,
            "balance": balance,
            "equity": equity,
            "unrealized": unrealized,
            "used_margin": used_margin,
            "free_margin": equity - used_margin,
        }

    # -- read model --------------------------------------------------------
    def account_currency(self) -> str:
        return self._account_row()["currency"]

    def account_state(self, now: float | None = None) -> dict:
        with self._lock:
            values = self._account_numbers(now)
        return {
            "balance": num(values["balance"]),
            "equity": num(values["equity"]),
            "used_margin": num(values["used_margin"]),
            "free_margin": num(values["free_margin"]),
            "leverage": num(values["leverage"]),
        }

    def account_summary(self, now: float | None = None) -> dict:
        with self._lock:
            values = self._account_numbers(now)
            positions = [self._position_dict(row) for row in self._position_rows("open")]
        return {
            "account": {
                "account_id": "PAPER",
                "account_type": "Paper",
                "is_demo": True,
                "currency": values["currency"],
                "leverage": num(values["leverage"]),
                "trade_mode": "enabled",
                "account_status": "active",
            },
            "account_state": {
                "balance": num(values["balance"]),
                "equity": num(values["equity"]),
                "used_margin": num(values["used_margin"]),
                "free_margin": num(values["free_margin"]),
                "leverage": num(values["leverage"]),
            },
            "positions": positions,
            "orders": [],
        }

    def positions(self) -> list[dict]:
        with self._lock:
            quotes = self._quotes()
            cache: dict = {}
            return [self._position_dict(row, quotes, cache) for row in self._position_rows("open")]

    def open_position_for(self, strategy: str, instrument: str) -> dict | None:
        with self._lock:
            for position in self.positions():
                if position["strategy"] == strategy and position["instrument"] == instrument:
                    return position
        return None

    def closed_positions(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._position_rows("closed")
            rows = sorted(rows, key=lambda row: (row["closed_at"] or 0.0, row["position_id"]), reverse=True)
            return [self._position_dict(row) for row in rows[:max(1, int(limit))]]

    def deals(self, limit: int = 100) -> list[dict]:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    f"SELECT {_DEAL_COLUMNS} FROM paper_deals ORDER BY ts DESC, deal_id DESC LIMIT ?",
                    (max(1, int(limit)),),
                ).fetchall()
            return [dict(row) for row in rows]

    def equity_curve(self, limit: int | None = None) -> list[dict]:
        with self._lock:
            with self._connect() as conn:
                if limit is None:
                    rows = conn.execute(
                        "SELECT ts, balance, equity, used_margin FROM paper_equity ORDER BY ts ASC"
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT ts, balance, equity, used_margin FROM paper_equity "
                        "ORDER BY ts DESC LIMIT ?",
                        (max(1, int(limit)),),
                    ).fetchall()
                    rows = list(reversed(rows))
            return [dict(row) for row in rows]

    def stats(self, now: float | None = None) -> dict:
        with self._lock:
            now = self.clock() if now is None else now
            values = self._account_numbers(now)
            account = self._account_row()
            initial = dec(account["initial_balance"]) or Decimal("0")
            closed = self._position_rows("closed")
            profits = [dec(row["profit"]) or Decimal("0") for row in closed]
            realized = sum(profits, Decimal("0"))
            wins = [profit for profit in profits if profit > 0]
            losses = [profit for profit in profits if profit < 0]
            gross_profit = sum(wins, Decimal("0"))
            gross_loss = -sum(losses, Decimal("0"))
            win_rate = (Decimal(len(wins)) / Decimal(len(profits)) * Decimal("100")) if profits else None
            if gross_loss > 0:
                profit_factor = gross_profit / gross_loss
            elif gross_profit > 0:
                profit_factor = None  # no losing trades yet
            elif profits:
                profit_factor = Decimal("0")
            else:
                profit_factor = None
            curve = [initial] + [
                dec(item["equity"]) or initial for item in self.equity_curve()
            ]
            peak = curve[0] if curve else Decimal("0")
            max_drawdown_pct = Decimal("0")
            for value in curve:
                if value > peak:
                    peak = value
                if peak > 0:
                    drawdown = (value - peak) / peak * Decimal("100")
                    if drawdown < max_drawdown_pct:
                        max_drawdown_pct = drawdown
            total_return_pct = ((values["equity"] - initial) / initial * Decimal("100")) if initial > 0 else Decimal("0")
            open_count = len(self._position_rows("open"))
            return {
                "currency": values["currency"],
                "leverage": num(values["leverage"]),
                "initial_balance": num(_q2(initial)),
                "balance": num(_q2(values["balance"])),
                "equity": num(_q2(values["equity"])),
                "used_margin": num(_q2(values["used_margin"])),
                "free_margin": num(_q2(values["free_margin"])),
                "unrealized_pnl": num(_q2(values["unrealized"])),
                "realized_pnl": num(_q2(realized)),
                "total_return_pct": num(_q2(total_return_pct)),
                "max_drawdown_pct": num(_q2(max_drawdown_pct)),
                "trades": len(profits),
                "open_positions": open_count,
                "wins": len(wins),
                "losses": len(losses),
                "win_rate_pct": None if win_rate is None else num(_q2(win_rate)),
                "profit_factor": None if profit_factor is None else num(_q2(profit_factor)),
                "updated_at": now,
            }

    # -- mutations ---------------------------------------------------------
    def place_market(self, *, strategy: str, body: dict, quote: dict, conditions: dict,
                     client_request_id: str, now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        instrument = body["instrument"]
        side = body["side"]
        fill_price = quote_price(quote, side)
        if fill_price is None or fill_price <= 0:
            raise ConfigError(f"No quote available for {instrument}")
        with self._lock:
            with self._connect() as conn:
                existing = conn.execute(
                    f"SELECT {_POSITION_COLUMNS} FROM paper_positions WHERE client_request_id = ?",
                    (client_request_id,),
                ).fetchone()
                if existing is not None:
                    result = self._position_dict(existing)
                    result["duplicate"] = True
                    result["fill_price"] = existing["entry_price"]
                    return result
                cursor = conn.execute(
                    """
                    INSERT INTO paper_positions (
                        strategy, instrument, side, volume, entry_price, stop_loss, take_profit,
                        opened_at, status, client_request_id, comment
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                    """,
                    (
                        strategy, instrument, side, str(body["volume"]), num(fill_price),
                        body.get("stop_loss_price"), body.get("take_profit_price"), now,
                        client_request_id, body.get("comment"),
                    ),
                )
                position_id = cursor.lastrowid
                conn.execute(
                    """
                    INSERT INTO paper_deals (
                        position_id, strategy, instrument, side, volume, price, profit, kind,
                        reason, ts, client_request_id
                    ) VALUES (?, ?, ?, ?, ?, ?, '0', 'open', NULL, ?, ?)
                    """,
                    (
                        position_id, strategy, instrument, side, str(body["volume"]),
                        num(fill_price), now, client_request_id,
                    ),
                )
            row = self._position_row(position_id)
            result = self._position_dict(row)
        result["duplicate"] = False
        result["fill_price"] = num(fill_price)
        return result

    def _close_locked(self, row: sqlite3.Row, exit_price: Decimal, quotes: dict, conditions: dict, *,
                      client_request_id: str, reason: str, now: float) -> dict:
        account = self._account_row()
        profit = position_profit(
            row["instrument"], row["side"], row["volume"], row["entry_price"], exit_price,
            conditions, quotes, account["currency"],
        )
        if profit is None:
            raise ConfigError(
                f"Cannot convert {row['instrument']} profit into {account['currency']}"
            )
        balance = (dec(account["balance"]) or Decimal("0")) + profit
        with self._connect() as conn:
            conn.execute(
                "UPDATE paper_positions SET status = 'closed', closed_at = ?, exit_price = ?, "
                "profit = ?, close_reason = ? WHERE position_id = ?",
                (now, num(exit_price), num(profit), reason, row["position_id"]),
            )
            conn.execute(
                "UPDATE paper_account SET balance = ?, updated_at = ? WHERE id = 1",
                (num(balance), now),
            )
            cursor = conn.execute(
                """
                INSERT INTO paper_deals (
                    position_id, strategy, instrument, side, volume, price, profit, kind,
                    reason, ts, client_request_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'close', ?, ?, ?)
                """,
                (
                    row["position_id"], row["strategy"], row["instrument"], row["side"],
                    row["volume"], num(exit_price), num(profit), reason, now, client_request_id,
                ),
            )
            deal_id = cursor.lastrowid
        closed_row = self._position_row(row["position_id"])
        result = self._position_dict(closed_row, quotes)
        result.update({
            "duplicate": False,
            "deal_id": deal_id,
            "exit_price": num(exit_price),
            "profit": num(_q2(profit)),
            "close_reason": reason,
            "closed_at": now,
        })
        return result

    def close_position(self, position_id, *, quote: dict | None = None, conditions: dict | None = None,
                       client_request_id: str | None = None, reason: str = "signal",
                       now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        with self._lock:
            row = self._position_row(position_id)
            if row is None:
                raise ConfigError(f"Unknown paper position: {position_id}")
            if row["status"] != "open":
                result = self._position_dict(row)
                result["duplicate"] = True
                return result
            instrument = row["instrument"]
            quotes = self._quotes()
            quote = quotes.get(instrument) if quote is None else quote
            exit_side = "sell" if row["side"] == "buy" else "buy"
            exit_price = quote_price(quote, exit_side)
            if exit_price is None or exit_price <= 0:
                raise ConfigError(f"No quote available for {instrument} to close position {position_id}")
            conditions = conditions or self._conditions(instrument)
            if not conditions:
                raise ConfigError(f"Instrument conditions unavailable for {instrument}")
            key = client_request_id or f"paper-close-{row['position_id']}"
            return self._close_locked(
                row, exit_price, quotes, conditions,
                client_request_id=key, reason=reason, now=now,
            )

    def mark_to_market(self, now: float | None = None) -> list[dict]:
        now = self.clock() if now is None else now
        events: list[dict] = []
        with self._lock:
            quotes = self._quotes()
            for row in self._position_rows("open"):
                instrument = row["instrument"]
                quote = quotes.get(instrument)
                if not isinstance(quote, dict):
                    continue
                bid = dec(quote.get("bid"))
                ask = dec(quote.get("ask"))
                if bid is None or ask is None:
                    continue
                stop_loss = dec(row["stop_loss"])
                take_profit = dec(row["take_profit"])
                reason = None
                exit_price = None
                if row["side"] == "buy":
                    if stop_loss is not None and bid <= stop_loss:
                        reason, exit_price = "stop_loss", bid
                    elif take_profit is not None and bid >= take_profit:
                        reason, exit_price = "take_profit", bid
                else:
                    if stop_loss is not None and ask >= stop_loss:
                        reason, exit_price = "stop_loss", ask
                    elif take_profit is not None and ask <= take_profit:
                        reason, exit_price = "take_profit", ask
                if reason is None or exit_price is None:
                    continue
                conditions = self._conditions(instrument)
                if not conditions:
                    continue
                try:
                    closed = self._close_locked(
                        row, exit_price, quotes, conditions,
                        client_request_id=f"paper-exit-{row['position_id']}",
                        reason=reason, now=now,
                    )
                except ConfigError:
                    continue
                events.append(closed)
        return events

    def record_equity(self, now: float | None = None, min_interval: float = 0.0) -> bool:
        with self._lock:
            now = self.clock() if now is None else now
            with self._connect() as conn:
                last = conn.execute("SELECT MAX(ts) FROM paper_equity").fetchone()[0]
                if min_interval > 0 and last is not None and (now - last) < min_interval:
                    return False
            values = self._account_numbers(now)
            with self._connect() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO paper_equity (ts, balance, equity, used_margin) "
                    "VALUES (?, ?, ?, ?)",
                    (now, num(values["balance"]), num(values["equity"]), num(values["used_margin"])),
                )
            return True

    def reset(self) -> None:
        with self._lock:
            now = self.clock()
            with self._connect() as conn:
                conn.execute("DELETE FROM paper_positions")
                conn.execute("DELETE FROM paper_deals")
                conn.execute("DELETE FROM paper_equity")
                conn.execute("DELETE FROM paper_account")
                conn.execute(
                    "INSERT INTO paper_account (id, currency, balance, initial_balance, leverage, "
                    "created_at, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?)",
                    (
                        self.currency, num(self.initial_balance), num(self.initial_balance),
                        num(self.leverage), now, now,
                    ),
                )
