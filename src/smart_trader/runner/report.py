"""Markdown forward-test report for the strategy runner."""
from __future__ import annotations

from datetime import datetime, timezone


def _fmt(value) -> str:
    if value is None or value == "":
        return "-"
    text = str(value).replace("|", "\\|").replace("\n", " ")
    return text


def _ts(value) -> str:
    if value is None or value == "":
        return "-"
    try:
        return datetime.fromtimestamp(float(value), timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError, OSError):
        return str(value)


def _table(headers: list[str], rows: list[list]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_fmt(cell) for cell in row) + " |")
    return lines


def render_report(payload: dict, *, closed_trades: list[dict], generated_at: float) -> str:
    lines: list[str] = [
        "# SmartTrader Strategy Runner Report",
        "",
        f"Generated: {_ts(generated_at)}",
        f"Mode: {payload.get('mode')} (runner {'enabled' if payload.get('enabled') else 'disabled'})",
        f"Strategies: {len(payload.get('strategies') or [])}",
        "",
    ]

    paper = payload.get("paper")
    if paper and paper.get("stats"):
        stats = paper["stats"]
        lines += ["## Paper account (simulated)", ""]
        lines += _table(
            ["Metric", "Value"],
            [
                ["Currency", stats.get("currency")],
                ["Initial balance", stats.get("initial_balance")],
                ["Balance", stats.get("balance")],
                ["Equity", stats.get("equity")],
                ["Used margin", stats.get("used_margin")],
                ["Free margin", stats.get("free_margin")],
                ["Unrealized PnL", stats.get("unrealized_pnl")],
                ["Realized PnL", stats.get("realized_pnl")],
                ["Total return %", stats.get("total_return_pct")],
                ["Max drawdown %", stats.get("max_drawdown_pct")],
                ["Closed trades", stats.get("trades")],
                ["Open positions", stats.get("open_positions")],
                ["Wins / losses", f"{stats.get('wins')} / {stats.get('losses')}"],
                ["Win rate %", stats.get("win_rate_pct")],
                ["Profit factor", stats.get("profit_factor")],
            ],
        )
        lines.append("")
    elif payload.get("mode") == "demo":
        lines += [
            "## Execution",
            "",
            "Demo mode: accepted intents are submitted through `TradingService` with the desk's "
            "pre-trade risk gates, idempotency keys and operation audit. See recent decisions below.",
            "",
        ]

    positions = payload.get("positions") or []
    lines += ["## Open positions", ""]
    if positions:
        if payload.get("mode") == "demo":
            lines += _table(
                ["Strategy", "Symbol", "Position", "Side", "Volume", "Status", "Operation"],
                [
                    [
                        item.get("strategy"), item.get("instrument"), item.get("position_id"),
                        item.get("side"), item.get("volume"), item.get("status"),
                        item.get("operation_id"),
                    ]
                    for item in positions
                ],
            )
        else:
            lines += _table(
                ["Position", "Strategy", "Symbol", "Side", "Volume", "Entry", "SL", "TP", "Unrealized"],
                [
                    [
                        item.get("position_id"), item.get("strategy"), item.get("instrument"),
                        item.get("side"), item.get("volume"), item.get("entry_price"),
                        item.get("stop_loss_price"), item.get("take_profit_price"),
                        item.get("unrealized_profit"),
                    ]
                    for item in positions
                ],
            )
    else:
        lines.append("No open positions.")
    lines.append("")

    lines += ["## Closed paper trades", ""]
    if closed_trades:
        lines += _table(
            ["Closed", "Strategy", "Symbol", "Side", "Volume", "Entry", "Exit", "Profit", "Reason"],
            [
                [
                    _ts(item.get("closed_at")), item.get("strategy"), item.get("instrument"),
                    item.get("side"), item.get("volume"), item.get("entry_price"),
                    item.get("exit_price"), item.get("profit"), item.get("close_reason"),
                ]
                for item in closed_trades
            ],
        )
    else:
        lines.append("No closed paper trades.")
    lines.append("")

    lines += ["## Strategies", ""]
    strategies = payload.get("strategies") or []
    if strategies:
        lines += _table(
            ["Strategy", "Symbol", "Timeframe", "Last bar", "Signal", "Last action", "Last error"],
            [
                [
                    item.get("label"), item.get("symbol"), item.get("timeframe"),
                    _ts(item.get("last_bar_ts")) if item.get("last_bar_ts") else "-",
                    item.get("last_signal"), item.get("last_action"), item.get("last_error"),
                ]
                for item in strategies
            ],
        )
    else:
        lines.append("No strategies configured. Set RUNNER_STRATEGIES to SYMBOL:TIMEFRAME:FAMILY/NAME items.")
    lines.append("")

    decisions = payload.get("decisions") or []
    lines += ["## Recent decisions", ""]
    if decisions:
        lines += _table(
            ["Time", "Strategy", "Signal", "Action", "Approved", "Volume", "Price", "Reasons", "Reference"],
            [
                [
                    _ts(item.get("ts")), item.get("strategy"), item.get("signal"), item.get("action"),
                    "yes" if item.get("approved") else "no", item.get("volume"), item.get("price"),
                    "; ".join(str(reason) for reason in (item.get("reasons") or [])),
                    item.get("reference"),
                ]
                for item in decisions
            ],
        )
    else:
        lines.append("No decisions recorded yet.")
    lines.append("")

    counts = payload.get("decision_counts") or {}
    lines += [
        "## Decision summary",
        "",
        f"Total: {counts.get('total', 0)} · Approved: {counts.get('approved', 0)} · "
        f"Rejected: {counts.get('rejected', 0)}",
        "",
        "## Notes",
        "",
        "- Paper fills use live bid/ask quotes (buys at ask, sells at bid); SL/TP exits fill at the "
        "current bid/ask when the level is crossed.",
        "- Swap, commission, and slippage beyond the quoted spread are not modeled, so forward-test "
        "results will differ from a live account.",
        "- This report is simulation and audit output, not investment advice.",
        "",
    ]
    return "\n".join(lines)
