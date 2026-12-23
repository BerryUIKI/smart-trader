"""Observation-stage metrics and explicit scaling checklist for live deployments."""
from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timezone

from ..risk.audit import RiskAuditLog
from ..trading.audit import TradingAuditLog
from ..trading.history import TradingHistoryStore
from .config import (
    STAGE_NAMES,
    LiveProfile,
    isolated_paths,
    static_checks,
)

SECONDS_PER_DAY = 86400.0


def _iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_local_stores(profile: LiveProfile, *, audit=None, risk_audit=None, history=None):
    """Open the isolated live SQLite stores if the live desk database already exists."""
    paths = isolated_paths(profile.live)
    if paths.desk_db.exists():
        if audit is None:
            audit = TradingAuditLog(paths.desk_db)
        if risk_audit is None:
            risk_audit = RiskAuditLog(paths.desk_db)
        if history is None:
            history = TradingHistoryStore(paths.desk_db)
    return audit, risk_audit, history


def _safe_list(provider, limit: int) -> list[dict]:
    if provider is None:
        return []
    try:
        items = provider(limit)
    except Exception:  # noqa: BLE001 - observation must degrade gracefully
        return []
    return [item for item in (items or []) if isinstance(item, dict)]


def _deal_profit(deal: dict) -> float | None:
    profit = deal.get("profit")
    if isinstance(profit, dict):
        profit = profit.get("amount")
    if profit is None:
        return None
    try:
        return float(profit)
    except (TypeError, ValueError):
        return None


def evaluate_observation(
    profile: LiveProfile,
    *,
    now: float | None = None,
    audit=None,
    risk_audit=None,
    history=None,
    static=None,
) -> dict:
    """Compute observation metrics and whether the next stage's checklist is complete.

    Scaling is never automatic: passing the checklist only marks a manual review as ready.
    """
    now_ts = time.time() if now is None else float(now)
    audit, risk_audit, history = load_local_stores(
        profile, audit=audit, risk_audit=risk_audit, history=history,
    )
    operations = _safe_list(audit.list if audit is not None else None, 1000)
    risk_decisions = _safe_list(risk_audit.list if risk_audit is not None else None, 1000)
    deal_items = _safe_list(history.list_deals if history is not None else None, 1000)

    status_counts = Counter(str(item.get("status") or "").lower() for item in operations)
    created_values = []
    for item in operations:
        value = item.get("created_at")
        if isinstance(value, (int, float)):
            created_values.append(float(value))
    first_operation_at = min(created_values) if created_values else None

    closed_deals = 0
    realized_pnl = 0.0
    for item in deal_items:
        deal = item.get("deal")
        if not isinstance(deal, dict):
            deal = item
        if str(deal.get("type") or "").lower() != "close":
            continue
        closed_deals += 1
        amount = _deal_profit(deal)
        if amount is not None:
            realized_pnl += amount

    risk_approved = sum(1 for item in risk_decisions if item.get("approved"))
    risk_rejected = len(risk_decisions) - risk_approved
    rejection_reasons = Counter(
        reason
        for item in risk_decisions
        if not item.get("approved")
        for reason in (item.get("reasons") or [])
    )

    observation_start = profile.live.observation_start.timestamp() if profile.live.observation_start else first_operation_at
    observation_days = (
        max(0.0, (now_ts - observation_start) / SECONDS_PER_DAY)
        if observation_start is not None else 0.0
    )
    operation_errors = (
        status_counts.get("rejected", 0)
        + status_counts.get("failed", 0)
        + status_counts.get("error", 0)
    )
    pending_operations = status_counts.get("pending", 0)
    static_checks_list = static_checks(profile) if static is None else static
    failed_static = [
        check["name"] for check in static_checks_list if check.get("status") == "fail"
    ]

    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    add(
        "profile_safety",
        not failed_static,
        "All static live safety checks pass."
        if not failed_static
        else "Failing static checks: " + ", ".join(failed_static),
    )
    min_days = profile.live.min_observation_days
    if observation_start is None:
        add(
            "observation_period", False,
            f"No live activity or LIVE_OBSERVATION_START yet; need {min_days} day(s).",
        )
    else:
        add(
            "observation_period",
            observation_days >= min_days,
            f"{observation_days:.2f} observed day(s); threshold {min_days} day(s).",
        )
    min_deals = profile.live.min_closed_deals
    add(
        "closed_deals",
        closed_deals >= min_deals,
        f"{closed_deals} closed deal(s); threshold {min_deals}.",
    )
    add(
        "operation_errors",
        operation_errors == 0,
        f"{operation_errors} rejected/failed/error trading operation(s).",
    )
    add(
        "pending_operations",
        pending_operations == 0,
        f"{pending_operations} pending trading operation(s).",
    )
    kill_active = profile.paths.kill_switch.exists()
    add(
        "kill_switch",
        not kill_active,
        f"Kill switch active at {profile.paths.kill_switch}."
        if kill_active else "Kill switch is inactive.",
    )

    stage = profile.live.stage
    next_stage = stage + 1 if stage < max(STAGE_NAMES) else None
    all_passed = all(item["ok"] for item in checks)
    ready_to_scale = bool(next_stage is not None and all_passed)
    if next_stage is not None and ready_to_scale:
        recommended_action = (
            f"Ready for manual review: consider LIVE_STAGE={next_stage} "
            f"({STAGE_NAMES[next_stage]}). Scaling is never automatic."
        )
    elif next_stage is not None:
        failed = [item["name"] for item in checks if not item["ok"]]
        recommended_action = (
            "Continue observing; resolve failing checks before scaling: "
            + ", ".join(failed)
        )
    else:
        recommended_action = (
            f"Maximum live stage ({stage}, {STAGE_NAMES[stage]}) is configured; continue "
            "ongoing risk review."
        )

    return {
        "stage": {"number": stage, "name": STAGE_NAMES[stage]},
        "next_stage": (
            {"number": next_stage, "name": STAGE_NAMES[next_stage]}
            if next_stage is not None else None
        ),
        "observation_started_at": _iso(observation_start),
        "observation_days": round(observation_days, 2),
        "thresholds": {
            "min_observation_days": min_days,
            "min_closed_deals": min_deals,
        },
        "metrics": {
            "operations_total": len(operations),
            "operations_confirmed": status_counts.get("confirmed", 0),
            "operations_pending": pending_operations,
            "operations_rejected": status_counts.get("rejected", 0),
            "operations_failed": status_counts.get("failed", 0),
            "operations_error": status_counts.get("error", 0),
            "operations_errors": operation_errors,
            "deals_total": len(deal_items),
            "closed_deals": closed_deals,
            "realized_pnl": round(realized_pnl, 6),
            "risk_approved": risk_approved,
            "risk_rejected": risk_rejected,
            "risk_top_reasons": dict(rejection_reasons.most_common(5)),
        },
        "checks": checks,
        "all_checks_passed": all_passed,
        "ready_to_scale": ready_to_scale,
        "at_max_stage": next_stage is None,
        "recommended_action": recommended_action,
    }
