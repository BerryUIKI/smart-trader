"""Deterministic Markdown renderers for daily briefs and trade reviews."""
from __future__ import annotations

from typing import Iterable, Sequence

ADVISORY_FOOTER = (
    "---\n\n"
    "*Advisory only. Generated from local SmartTrader data and cannot place, modify, "
    "or cancel orders. This is not investment advice or a guarantee of results; "
    "review all figures independently before trading.*\n"
)


def append_advisory(markdown: str) -> str:
    text = (markdown or "").strip()
    if text.endswith(ADVISORY_FOOTER.strip()):
        return text + "\n"
    if not text:
        return ADVISORY_FOOTER
    return text + "\n\n" + ADVISORY_FOOTER


def _text(value) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _pct(value, digits: int = 2) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.{digits}f}%"
    except (TypeError, ValueError):
        return str(value)


def _num(value, digits: int = 2) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _table(headers: Sequence[str], rows: Iterable[Sequence]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        cells = [str(_text(cell)).replace("|", "\\|").replace("\n", " ") for cell in row]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def _positions_rows(positions: Sequence[dict]) -> list[list]:
    return [
        [
            position.get("instrument"), position.get("side") or position.get("direction"),
            position.get("volume"), position.get("entry_price") or position.get("open_price"),
            position.get("stop_loss_price"), position.get("take_profit_price"),
            position.get("unrealized_profit") if "unrealized_profit" in position else position.get("profit"),
            position.get("strategy"),
        ]
        for position in positions
    ]


def render_daily_brief(context: dict, suggestions: Sequence[str], generated_at: str) -> str:
    lines = [
        "# SmartTrader Daily Brief",
        "",
        f"- Generated: {generated_at}",
        f"- UTC day: {context.get('day', '—')}",
        "",
        "## Account and exposure",
        "",
    ]
    account = context.get("account")
    if account:
        lines.extend([
            f"- Account: {_text(account.get('account_type'))} "
            f"({'demo' if account.get('is_demo') else 'real'}), "
            f"currency {_text(account.get('currency'))}, leverage {_text(account.get('leverage'))}"
            + (" (stale snapshot)" if account.get("stale") else ""),
            f"- Balance: {_text(account.get('balance'))} · Equity: {_text(account.get('equity'))} · "
            f"Used margin: {_text(account.get('used_margin'))} · Free margin: {_text(account.get('free_margin'))} · "
            f"Margin level: {_text(account.get('margin_level'))}",
        ])
    else:
        lines.append(
            "- Account snapshot unavailable"
            + (f": {context.get('account_error')}" if context.get("account_error") else ".")
        )
    kill_switch = context.get("kill_switch")
    if kill_switch is not None:
        state = "ACTIVE" if kill_switch.get("active") else "inactive"
        reason = f" ({kill_switch.get('reason')})" if kill_switch.get("reason") else ""
        lines.append(f"- Kill switch: {state}{reason}")

    trading = context.get("trading") or {}
    positions = trading.get("positions") or []
    orders = trading.get("orders") or []
    lines.extend([
        f"- Open positions: {len(positions)} · Active pending orders: {len(orders)}",
        "",
    ])
    if positions:
        lines.extend(_table(
            ["Instrument", "Side", "Volume", "Open", "SL", "TP", "Profit", "Strategy"],
            _positions_rows(positions),
        ))
        lines.append("")
    if orders:
        lines.extend(_table(
            ["Instrument", "Type", "Side", "Volume", "Price", "SL", "TP", "State"],
            [
                [
                    order.get("instrument"), order.get("order_type"),
                    order.get("direction") or order.get("side"), order.get("volume"),
                    order.get("price"), order.get("stop_loss_price"),
                    order.get("take_profit_price"), order.get("state"),
                ]
                for order in orders
            ],
        ))
        lines.append("")

    paper = context.get("paper")
    if paper and paper.get("stats"):
        stats = paper["stats"]
        lines.extend([
            "### Paper forward-test account",
            "",
            f"- Equity: {_text(stats.get('equity'))} · Balance: {_text(stats.get('balance'))} · "
            f"Return: {_text(stats.get('total_return_pct'))}% · Max drawdown: "
            f"{_text(stats.get('max_drawdown_pct'))}% · Trades: {_text(stats.get('trades'))} · "
            f"Win rate: {_text(stats.get('win_rate_pct'))}%",
            "",
        ])
        paper_positions = paper.get("positions") or []
        if paper_positions:
            lines.extend(_table(
                ["Instrument", "Side", "Volume", "Entry", "SL", "TP", "Unrealized", "Strategy"],
                _positions_rows(paper_positions),
            ))
            lines.append("")

    lines.extend(["## Activity today (UTC)", ""])
    operations = context.get("operations_today") or []
    lines.append(f"- Submitted operations today: {len(operations)}")
    if operations:
        lines.extend([
            "",
            *_table(
                ["Created", "Type", "Request", "Status", "Error"],
                [
                    [
                        item.get("created_at"), item.get("request_type"),
                        item.get("summary"), item.get("status"), item.get("error_message"),
                    ]
                    for item in operations[:15]
                ],
            ),
        ])
    risk = context.get("risk_today") or {}
    lines.extend([
        "",
        f"- Risk decisions today: {risk.get('approved', 0)} approved, "
        f"{risk.get('rejected', 0)} rejected",
    ])
    risk_recent = risk.get("recent") or []
    if risk_recent:
        lines.extend([
            "",
            *_table(
                ["Time", "Source", "Action", "Instrument", "Approved", "Reasons"],
                [
                    [
                        item.get("ts"), item.get("source"), item.get("action"),
                        item.get("instrument"), item.get("approved"),
                        "; ".join(item.get("reasons") or []),
                    ]
                    for item in risk_recent[:15]
                ],
            ),
        ])
    runner = context.get("runner_today") or {}
    lines.extend([
        "",
        f"- Runner decisions today: {runner.get('approved', 0)} approved, "
        f"{runner.get('rejected', 0)} rejected",
    ])
    runner_recent = runner.get("recent") or []
    if runner_recent:
        lines.extend([
            "",
            *_table(
                ["Time", "Strategy", "Instrument", "Action", "Approved", "Volume", "Reasons"],
                [
                    [
                        item.get("ts"), item.get("strategy"), item.get("instrument"),
                        item.get("action"), item.get("approved"), item.get("volume"),
                        "; ".join(item.get("reasons") or []),
                    ]
                    for item in runner_recent[:15]
                ],
            ),
        ])

    lines.extend(["", "## Market context", ""])
    markets = context.get("markets") or []
    if markets:
        lines.extend(_table(
            ["Instrument", "TF", "Bars", "Last", "1-bar", "24-bar", "SMA20 gap", "RSI14",
             "ATR14 %", "Range pos", "Last bar"],
            [
                [
                    item.get("instrument"), item.get("timeframe"), item.get("bars"),
                    _num(item.get("last_close"), 5),
                    _pct(item.get("change_1_bar_pct"), 2),
                    _pct(item.get("change_24_bar_pct"), 2),
                    _pct(item.get("sma_20_gap_pct"), 2),
                    _num(item.get("rsi_14"), 1),
                    _pct(item.get("atr_14_pct"), 2),
                    _num(item.get("range_position_20"), 2),
                    item.get("last_bar_time"),
                ]
                for item in markets
            ],
        ))
    else:
        lines.append("No local candle history was available for the configured watchlist.")
    errors = context.get("market_errors") or []
    if errors:
        lines.extend(["", "Market data notes:"])
        for error in errors[:10]:
            lines.append(f"- {error}")

    lines.extend(["", "## Suggested follow-ups", ""])
    if suggestions:
        for item in suggestions:
            lines.append(f"- {item}")
    else:
        lines.append("- No immediate follow-up flagged; continue monitoring risk limits and data feeds.")
    lines.extend(["", ADVISORY_FOOTER])
    return "\n".join(lines).rstrip() + "\n"


def render_trade_review(context: dict, suggestions: Sequence[str], generated_at: str) -> str:
    metrics = context.get("metrics") or {}
    lines = [
        "# SmartTrader Trade Review",
        "",
        f"- Generated: {generated_at}",
        f"- Review limit: latest {context.get('limit', '—')} records per local source",
        "",
        "## Summary metrics",
        "",
        *_table(
            ["Metric", "Value"],
            [
                ["Submitted operations", metrics.get("operations_total")],
                ["Confirmed operations", metrics.get("operations_confirmed")],
                ["Pending operations", metrics.get("operations_pending")],
                ["Rejected/failed operations", metrics.get("operations_errors")],
                ["Risk approvals", metrics.get("risk_approved")],
                ["Risk rejections", metrics.get("risk_rejected")],
                ["Runner approvals", metrics.get("runner_approved")],
                ["Runner rejections", metrics.get("runner_rejected")],
                ["Paper closed trades", metrics.get("paper_closed_trades")],
                ["Paper realized P&L", metrics.get("paper_realized_pnl")],
                ["Paper win rate", metrics.get("paper_win_rate_pct")],
                ["Cached demo deals", metrics.get("demo_deals")],
            ],
        ),
        "",
        "## Account and paper performance",
        "",
    ]
    account = context.get("account")
    if account:
        lines.append(
            f"- Account: {_text(account.get('account_type'))}, "
            f"equity {_text(account.get('equity'))}, free margin {_text(account.get('free_margin'))}"
        )
    else:
        lines.append("- Account snapshot unavailable in this offline/local context.")
    kill_switch = context.get("kill_switch")
    if kill_switch is not None:
        lines.append(
            f"- Kill switch: {'ACTIVE' if kill_switch.get('active') else 'inactive'}"
            + (f" ({kill_switch.get('reason')})" if kill_switch.get("reason") else "")
        )
    paper = context.get("paper")
    if paper and paper.get("stats"):
        stats = paper["stats"]
        lines.append(
            f"- Paper account: equity {_text(stats.get('equity'))}, balance {_text(stats.get('balance'))}, "
            f"return {_text(stats.get('total_return_pct'))}%, max drawdown "
            f"{_text(stats.get('max_drawdown_pct'))}%, trades {_text(stats.get('trades'))}, "
            f"win rate {_text(stats.get('win_rate_pct'))}%"
        )
    lines.append("")

    closed = (paper or {}).get("closed_trades") or []
    lines.extend(["### Recent closed paper trades", ""])
    if closed:
        lines.extend(_table(
            ["Closed", "Instrument", "Strategy", "Side", "Volume", "Entry", "Exit",
             "Profit", "Close reason"],
            [
                [
                    trade.get("closed_at"), trade.get("instrument"), trade.get("strategy"),
                    trade.get("side"), trade.get("volume"), trade.get("entry_price"),
                    trade.get("exit_price"), trade.get("profit"), trade.get("close_reason"),
                ]
                for trade in closed[:25]
            ],
        ))
    else:
        lines.append("No closed paper trades were recorded.")
    lines.append("")

    deals = context.get("deals") or []
    lines.extend(["### Cached demo deals", ""])
    if deals:
        lines.extend(_table(
            ["Event time", "Instrument", "Type", "Direction", "Volume", "Price",
             "Profit", "Commission", "Swap"],
            [
                [
                    deal.get("event_time"), deal.get("instrument"), deal.get("type"),
                    deal.get("direction"), deal.get("volume"), deal.get("price"),
                    deal.get("profit"), deal.get("commission"), deal.get("swap"),
                ]
                for deal in deals[:25]
            ],
        ))
    else:
        lines.append("No cached demo deals were found. Run Reconcile with the desk online to sync history.")
    lines.append("")

    operations = context.get("operations") or []
    lines.extend(["## Recent operations", ""])
    if operations:
        lines.extend(_table(
            ["Created", "Type", "Request", "Status", "Error"],
            [
                [
                    item.get("created_at"), item.get("request_type"), item.get("summary"),
                    item.get("status"), item.get("error_message"),
                ]
                for item in operations[:25]
            ],
        ))
    else:
        lines.append("No submitted operations were recorded.")
    lines.append("")

    risk = context.get("risk") or {}
    lines.extend(["## Risk-gate decisions", ""])
    lines.append(
        f"- Approved: {risk.get('approved', 0)} · Rejected: {risk.get('rejected', 0)}"
    )
    reasons = risk.get("reasons") or {}
    if reasons:
        lines.append("- Rejection reasons:")
        for reason, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"  - {reason}: {count}")
    recent_risk = risk.get("recent") or []
    if recent_risk:
        lines.extend([
            "",
            *_table(
                ["Time", "Source", "Action", "Instrument", "Approved", "Reasons"],
                [
                    [
                        item.get("ts"), item.get("source"), item.get("action"),
                        item.get("instrument"), item.get("approved"),
                        "; ".join(item.get("reasons") or []),
                    ]
                    for item in recent_risk[:20]
                ],
            ),
        ])
    lines.append("")

    runner = context.get("runner") or {}
    lines.extend(["## Strategy runner decisions", ""])
    lines.append(
        f"- Approved: {runner.get('approved', 0)} · Rejected: {runner.get('rejected', 0)}"
    )
    actions = runner.get("actions") or {}
    if actions:
        lines.append(
            "- Actions: " + ", ".join(
                f"{action}={count}" for action, count in sorted(actions.items())
            )
        )
    recent_runner = runner.get("recent") or []
    if recent_runner:
        lines.extend([
            "",
            *_table(
                ["Time", "Strategy", "Instrument", "Signal", "Action", "Approved", "Reasons"],
                [
                    [
                        item.get("ts"), item.get("strategy"), item.get("instrument"),
                        item.get("signal"), item.get("action"), item.get("approved"),
                        "; ".join(item.get("reasons") or []),
                    ]
                    for item in recent_runner[:20]
                ],
            ),
        ])
    else:
        lines.append("- No runner decisions were recorded.")
    lines.append("")

    lines.extend(["## Recent market context", ""])
    markets = context.get("markets") or []
    if markets:
        lines.extend(_table(
            ["Instrument", "TF", "Last", "1-bar", "24-bar", "SMA20 gap", "RSI14", "ATR14 %"],
            [
                [
                    item.get("instrument"), item.get("timeframe"), _num(item.get("last_close"), 5),
                    _pct(item.get("change_1_bar_pct"), 2),
                    _pct(item.get("change_24_bar_pct"), 2),
                    _pct(item.get("sma_20_gap_pct"), 2),
                    _num(item.get("rsi_14"), 1), _pct(item.get("atr_14_pct"), 2),
                ]
                for item in markets
            ],
        ))
    else:
        lines.append("No local candle history was available for the review.")

    lines.extend(["", "## Suggested follow-ups", ""])
    if suggestions:
        for item in suggestions:
            lines.append(f"- {item}")
    else:
        lines.append("- No immediate follow-up flagged; keep reviewing risk adherence and data quality.")
    lines.extend(["", ADVISORY_FOOTER])
    return "\n".join(lines).rstrip() + "\n"
