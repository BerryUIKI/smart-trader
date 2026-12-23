"""Deterministic daily operations report for the isolated live profile."""
from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timezone

from .config import LiveProfile
from .observation import load_local_stores
from .status import build_status

DISCLAIMER = (
    "*Local live-operations report. It is generated from local runtimes and optional "
    "read-only account data; it does not execute orders and is not investment advice. "
    "Live trading carries a high risk of loss; verify all figures independently.*"
)


def _iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _cell(value) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(value) for value in row) + " |")
    return lines


def _safe_list(provider, limit: int) -> list[dict]:
    if provider is None:
        return []
    try:
        items = provider(limit)
    except Exception:  # noqa: BLE001
        return []
    return [item for item in (items or []) if isinstance(item, dict)]


def _request_summary(request, request_type: str = "") -> str:
    if not isinstance(request, dict):
        return request_type or "—"
    parts: list[str] = []
    for key in ("instrument", "side", "type", "order_type"):
        if request.get(key):
            parts.append(str(request[key]))
    if request.get("volume") not in (None, ""):
        parts.append(f"vol {request['volume']}")
    if request.get("price") not in (None, ""):
        parts.append(f"@ {request['price']}")
    return " ".join(parts) or request_type or "—"


def _condense_operations(items: list[dict], limit: int = 50) -> list[dict]:
    result: list[dict] = []
    for item in items:
        request = item.get("request") if isinstance(item.get("request"), dict) else {}
        result.append({
            "created_at": _iso(item.get("created_at")),
            "request_type": item.get("request_type"),
            "summary": _request_summary(request, str(item.get("request_type") or "")),
            "status": item.get("status"),
            "error_message": item.get("error_message"),
        })
        if len(result) >= limit:
            break
    return result


def _condense_risk(items: list[dict], limit: int = 50) -> list[dict]:
    result: list[dict] = []
    for item in items:
        result.append({
            "ts": _iso(item.get("ts")),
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


def _condense_deals(items: list[dict], limit: int = 50) -> list[dict]:
    result: list[dict] = []
    for item in items:
        deal = item.get("deal") if isinstance(item.get("deal"), dict) else item
        if not isinstance(deal, dict):
            continue
        profit = deal.get("profit")
        if isinstance(profit, dict):
            profit = profit.get("amount")
        result.append({
            "event_time": item.get("event_time") or deal.get("create_time"),
            "instrument": deal.get("instrument"),
            "type": deal.get("type"),
            "direction": deal.get("direction"),
            "volume": deal.get("volume"),
            "price": deal.get("price"),
            "profit": profit,
        })
        if len(result) >= limit:
            break
    return result


def _count_statuses(items: list[dict]) -> dict[str, int]:
    counts = Counter(str(item.get("status") or "").lower() for item in items)
    return {
        "operations_total": len(items),
        "operations_confirmed": counts.get("confirmed", 0),
        "operations_pending": counts.get("pending", 0),
        "operations_rejected": counts.get("rejected", 0),
        "operations_failed": counts.get("failed", 0),
        "operations_error": counts.get("error", 0),
    }


def render_live_report(
    *,
    status: dict,
    account: dict | None,
    account_error: str | None,
    operations: list[dict],
    risk_decisions: list[dict],
    deals: list[dict],
    metrics: dict,
    generated_at: str,
    day: str,
) -> str:
    trading = status.get("trading") or {}
    runner = status.get("runner") or {}
    observation = status.get("observation") or {}
    stage = status.get("stage") or {}
    lines = [
        "# SmartTrader Live Daily Report",
        "",
        f"- Generated: {generated_at}",
        f"- UTC day: {day}",
        f"- Env file: {status.get('env_file', '—')}",
        f"- State directory: {status.get('state_dir', '—')}",
        f"- Live stage: {stage.get('number', '—')} ({stage.get('name', '—')})",
        f"- Account: {((account or {}).get('account_id_masked') if account else '—')} "
        f"({(account or {}).get('account_type') or '—'}, "
        f"demo={_cell((account or {}).get('is_demo'))})",
        f"- Trading gate: {'ARMED' if trading.get('effective_enabled') else 'read-only'} "
        f"(DESK_TRADING_ENABLED={_cell(trading.get('configured_enabled'))}, "
        f"LIVE_TRADING_ACK={_cell(trading.get('ack'))})",
        f"- Runner: mode={runner.get('mode', '—')}, enabled={_cell(runner.get('enabled'))}, "
        "live execution=never",
        "",
        "## Live safety checks",
        "",
    ]
    lines.extend(_table(
        ["Check", "Status", "Detail"],
        [[check.get("name"), str(check.get("status") or "").upper(), check.get("detail")]
         for check in status.get("checks") or []],
    ))

    risk = status.get("risk") or {}
    configured = risk.get("configured") or {}
    effective = risk.get("effective") or {}
    caps = status.get("caps") or {}
    lines.extend(["", "## Risk limits (effective live stage caps)", ""])
    limit_keys = [
        "max_risk_per_trade_pct", "max_positions", "max_positions_per_instrument",
        "max_pending_orders", "max_notional_ratio", "max_margin_ratio",
        "max_daily_loss_pct", "max_quote_age_s",
    ]
    lines.extend(_table(
        ["Limit", "Configured", "Effective", "Stage cap"],
        [[key, configured.get(key), effective.get(key), caps.get(key)] for key in limit_keys],
    ))
    adjustments = risk.get("adjustments") or []
    if adjustments:
        lines.extend(["", "Applied adjustments:", ""])
        lines.extend(f"- {item}" for item in adjustments)

    obs_metrics = observation.get("metrics") or {}
    lines.extend([
        "",
        "## Observation and scaling",
        "",
        f"- Observation started: {observation.get('observation_started_at') or '—'}",
        f"- Observation days: {observation.get('observation_days', 0)} "
        f"(threshold {((observation.get('thresholds') or {}).get('min_observation_days'))})",
        f"- Closed deals: {obs_metrics.get('closed_deals', 0)} "
        f"(threshold {((observation.get('thresholds') or {}).get('min_closed_deals'))})",
        f"- Realized P&L from cached close deals: {obs_metrics.get('realized_pnl', 0)}",
        f"- Trading operations: {obs_metrics.get('operations_confirmed', 0)} confirmed, "
        f"{obs_metrics.get('operations_pending', 0)} pending, "
        f"{obs_metrics.get('operations_errors', 0)} rejected/failed/error",
        f"- Risk decisions: {obs_metrics.get('risk_approved', 0)} approved, "
        f"{obs_metrics.get('risk_rejected', 0)} rejected",
        f"- Next stage: {((observation.get('next_stage') or {}).get('name')) or '— (max stage)'}",
        f"- Recommended action: {observation.get('recommended_action', '—')}",
        "",
    ])
    lines.extend(_table(
        ["Scaling check", "Result", "Detail"],
        [[check.get("name"), "PASS" if check.get("ok") else "FAIL", check.get("detail")]
         for check in observation.get("checks") or []],
    ))

    lines.extend(["", "## Account and exposure", ""])
    if account:
        lines.extend(_table(
            ["Field", "Value"],
            [
                ["Account", account.get("account_id_masked")],
                ["Type", account.get("account_type")],
                ["Demo", account.get("is_demo")],
                ["Currency", account.get("currency")],
                ["Leverage", account.get("leverage")],
                ["Trade mode", account.get("trade_mode")],
                ["Account status", account.get("account_status")],
                ["Balance", account.get("balance")],
                ["Equity", account.get("equity")],
                ["Used margin", account.get("used_margin")],
                ["Free margin", account.get("free_margin")],
                ["Margin level", account.get("margin_level")],
                ["Open positions", account.get("position_count")],
                ["Active orders", account.get("order_count")],
            ],
        ))
        positions = account.get("positions") or []
        if positions:
            lines.extend(["", "Open positions:", ""])
            lines.extend(_table(
                ["Instrument", "Direction", "Volume", "Open price", "Profit"],
                [[item.get("instrument"), item.get("direction"), item.get("volume"),
                  item.get("open_price"), item.get("profit")] for item in positions],
            ))
    else:
        lines.append("Account snapshot not included (offline report or unavailable).")
        if account_error:
            lines.append("")
            lines.append(f"Account error: {account_error}")

    lines.extend(["", "## Trading activity", ""])
    lines.append(
        f"- Operations: {metrics.get('operations_confirmed', 0)} confirmed, "
        f"{metrics.get('operations_pending', 0)} pending, "
        f"{metrics.get('operations_rejected', 0)} rejected, "
        f"{metrics.get('operations_failed', 0)} failed, "
        f"{metrics.get('operations_error', 0)} error "
        f"({metrics.get('operations_today', 0)} created today)."
    )
    lines.append(
        f"- Risk decisions: {metrics.get('risk_approved', 0)} approved, "
        f"{metrics.get('risk_rejected', 0)} rejected "
        f"({metrics.get('risk_rejected_today', 0)} rejected today)."
    )
    top_reasons = obs_metrics.get("risk_top_reasons") or {}
    if top_reasons:
        lines.append(
            "- Top risk rejection reasons: "
            + "; ".join(f"{reason} ({count})" for reason, count in top_reasons.items())
        )
    lines.append(
        f"- Cached deals: {metrics.get('deals_total', 0)} total, "
        f"{metrics.get('closed_deals', 0)} close deal(s), realized P&L "
        f"{metrics.get('realized_pnl', 0)}."
    )
    if operations:
        lines.extend(["", "Recent operations:", ""])
        lines.extend(_table(
            ["Created", "Type", "Summary", "Status", "Error"],
            [[item.get("created_at"), item.get("request_type"), item.get("summary"),
              item.get("status"), item.get("error_message")] for item in operations[:20]],
        ))
    if risk_decisions:
        lines.extend(["", "Recent risk decisions:", ""])
        lines.extend(_table(
            ["Time", "Source", "Action", "Instrument", "Side", "Volume", "Approved", "Reasons"],
            [[item.get("ts"), item.get("source"), item.get("action"), item.get("instrument"),
              item.get("side"), item.get("volume"), item.get("approved"),
              "; ".join(item.get("reasons") or [])] for item in risk_decisions[:20]],
        ))
    if deals:
        lines.extend(["", "Recent deals:", ""])
        lines.extend(_table(
            ["Time", "Instrument", "Type", "Direction", "Volume", "Price", "Profit"],
            [[item.get("event_time"), item.get("instrument"), item.get("type"),
              item.get("direction"), item.get("volume"), item.get("price"),
              item.get("profit")] for item in deals[:20]],
        ))
    else:
        lines.extend(["", "No cached deals yet."])

    lines.extend([
        "",
        "## Notes",
        "",
        "- This report is read-only and advisory; it never places, modifies, or cancels orders.",
        "- Runtime state is isolated under the live state directory; demo and paper state "
        "must not be reused.",
        "- Scaling changes are manual: review the checklist and update LIVE_STAGE deliberately.",
        "",
        "---",
        "",
        DISCLAIMER,
        "",
    ])
    return "\n".join(lines)


def build_live_report(
    profile: LiveProfile,
    *,
    account_provider=None,
    now: float | None = None,
    audit=None,
    risk_audit=None,
    history=None,
) -> dict:
    now_ts = time.time() if now is None else float(now)
    generated_at = _iso(now_ts) or ""
    day = datetime.fromtimestamp(now_ts, timezone.utc).strftime("%Y-%m-%d")
    day_start = datetime.fromtimestamp(now_ts, timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0,
    ).timestamp()

    audit, risk_audit, history = load_local_stores(
        profile, audit=audit, risk_audit=risk_audit, history=history,
    )
    status = build_status(
        profile, now=now_ts, audit=audit, risk_audit=risk_audit, history=history,
    )

    account = None
    account_error = None
    if account_provider is not None:
        try:
            raw = account_provider()
        except Exception as error:  # noqa: BLE001 - report must still be written
            account_error = f"{type(error).__name__}: {error}"
        else:
            if isinstance(raw, dict):
                account = raw
            else:
                account_error = "account provider returned no data"

    operations_raw = _safe_list(audit.list if audit is not None else None, 500)
    risk_raw = _safe_list(risk_audit.list if risk_audit is not None else None, 500)
    deals_raw = _safe_list(history.list_deals if history is not None else None, 500)

    operations = _condense_operations(operations_raw)
    risk_decisions = _condense_risk(risk_raw)
    deals = _condense_deals(deals_raw)

    status_counts = _count_statuses(operations_raw)
    risk_approved = sum(1 for item in risk_raw if item.get("approved"))
    risk_rejected = len(risk_raw) - risk_approved
    ops_today = sum(
        1 for item in operations_raw
        if isinstance(item.get("created_at"), (int, float)) and item["created_at"] >= day_start
    )
    risk_rejected_today = sum(
        1 for item in risk_raw
        if not item.get("approved") and isinstance(item.get("ts"), (int, float))
        and item["ts"] >= day_start
    )
    obs_metrics = (status.get("observation") or {}).get("metrics") or {}
    metrics = {
        **status_counts,
        "operations_today": ops_today,
        "risk_approved": risk_approved,
        "risk_rejected": risk_rejected,
        "risk_rejected_today": risk_rejected_today,
        "deals_total": obs_metrics.get("deals_total", len(deals_raw)),
        "closed_deals": obs_metrics.get("closed_deals", 0),
        "realized_pnl": obs_metrics.get("realized_pnl", 0.0),
    }
    content_md = render_live_report(
        status=status,
        account=account,
        account_error=account_error,
        operations=operations,
        risk_decisions=risk_decisions,
        deals=deals,
        metrics=metrics,
        generated_at=generated_at,
        day=day,
    )
    path = profile.paths.reports_dir / f"live_{day}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content_md, encoding="utf-8")
    return {
        "kind": "live_daily_report",
        "day": day,
        "generated_at": generated_at,
        "path": str(path),
        "content_md": content_md,
        "status": status,
        "account": account,
        "account_error": account_error,
        "metrics": metrics,
        "operations": operations,
        "risk_decisions": risk_decisions,
        "deals": deals,
    }
