"""Read-only live preflight checks (configuration plus GET-only account verification)."""
from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation

from ..exness.discovery import AccessPointCache
from ..exness.session import ExnessSession
from ..exness.transport import ExnessClient
from .config import (
    LiveProfile,
    STAGE_NAMES,
    checks_ok,
    effective_desk_settings,
    static_checks,
)


def mask_account_id(account_id) -> str:
    text = str(account_id or "")
    if not text:
        return "—"
    if len(text) <= 4:
        return "*" * len(text)
    return "*" * (len(text) - 4) + text[-4:]


def _decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def open_readonly_session(profile: LiveProfile) -> ExnessSession:
    """Build the live session used only for GET requests in preflight/report helpers."""
    client = ExnessClient(profile.config)
    cache = AccessPointCache(profile.paths.access_point_cache)
    return ExnessSession(client, profile.config, cache)


def summarize_account(details: dict, snapshot: dict) -> dict:
    details = details if isinstance(details, dict) else {}
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    settings = details.get("settings") if isinstance(details.get("settings"), dict) else {}
    state = snapshot.get("account_state") if isinstance(snapshot.get("account_state"), dict) else {}
    positions = [item for item in (snapshot.get("positions") or []) if isinstance(item, dict)]
    orders = [item for item in (snapshot.get("orders") or []) if isinstance(item, dict)]
    equity = _decimal(state.get("equity"))
    used = _decimal(state.get("used_margin"))
    free_margin = str(equity - used) if equity is not None and used is not None else None
    margin_level = (
        str((equity / used * Decimal("100")).quantize(Decimal("0.01")))
        if equity is not None and used is not None and used > 0 else None
    )
    return {
        "account_id_masked": mask_account_id(details.get("account_id")),
        "account_type": details.get("account_type"),
        "is_demo": details.get("is_demo"),
        "currency": settings.get("currency"),
        "leverage": settings.get("leverage") or state.get("leverage"),
        "trade_mode": settings.get("trade_mode"),
        "account_status": settings.get("account_status"),
        "balance": state.get("balance"),
        "equity": state.get("equity"),
        "used_margin": state.get("used_margin"),
        "free_margin": free_margin,
        "margin_level": margin_level,
        "position_count": len(positions),
        "order_count": len(orders),
        "positions": [
            {
                "instrument": item.get("instrument"),
                "direction": item.get("direction") or item.get("side"),
                "volume": item.get("volume"),
                "open_price": item.get("open_price") or item.get("price"),
                "profit": item.get("profit"),
            }
            for item in positions
        ],
        "orders": [
            {
                "instrument": item.get("instrument"),
                "order_type": item.get("order_type"),
                "direction": item.get("direction") or item.get("side"),
                "volume": item.get("volume"),
                "price": item.get("price"),
                "state": item.get("state"),
            }
            for item in orders
        ],
    }


def run_preflight(
    profile: LiveProfile,
    *,
    session=None,
    check_account: bool = True,
    clock=time.time,
) -> dict:
    """Run local safety checks and optional GET-only account checks.

    This function never submits trading requests. Without ``check_account`` it is fully
    offline; with it, only access-point discovery and account/snapshot GETs are issued.
    """
    now_ts = float(clock())
    checks = list(static_checks(profile))
    account_summary = None
    account_id = profile.config.account_id

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"name": name, "status": status, "detail": detail})

    if check_account:
        if session is None:
            session = open_readonly_session(profile)
        connected = False
        try:
            session.connect()
            connected = True
            add("account_connection", "pass", "Read-only session connected to the access point.")
        except Exception as error:  # noqa: BLE001 - preflight reports failures as checks
            add(
                "account_connection", "fail",
                f"Unable to connect for read-only account checks: {type(error).__name__}: {error}",
            )

        details = None
        snapshot = None
        if connected:
            try:
                details = session.get_json(f"/v1/configuration/accounts/{account_id}/account")
            except Exception as error:  # noqa: BLE001
                add(
                    "account_details", "fail",
                    f"GET account details failed: {type(error).__name__}: {error}",
                )
            if isinstance(details, dict):
                add(
                    "account_details", "pass",
                    f"Account details readable for {mask_account_id(details.get('account_id') or account_id)}.",
                )
                found_id = details.get("account_id")
                if found_id is not None and str(found_id) != str(account_id):
                    add(
                        "account_identity", "fail",
                        "Account details returned a different account id than EXN_ACCOUNT_ID "
                        f"({mask_account_id(found_id)} vs {mask_account_id(account_id)}).",
                    )
                else:
                    add(
                        "account_identity", "pass",
                        f"Account identity matches configured id {mask_account_id(account_id)}.",
                    )
                is_demo = details.get("is_demo")
                if is_demo is True:
                    if profile.live.require_real_account:
                        add(
                            "account_is_demo", "fail",
                            "Account is a DEMO account; the live profile requires a real account "
                            "(clear LIVE_REQUIRE_REAL_ACCOUNT only for explicit test runs).",
                        )
                    else:
                        add(
                            "account_is_demo", "warn",
                            "Account is a DEMO account; allowed only because "
                            "LIVE_REQUIRE_REAL_ACCOUNT=0.",
                        )
                elif is_demo is False:
                    add("account_is_demo", "pass", "Account details confirm a real account.")
                else:
                    add(
                        "account_is_demo", "fail",
                        "Account details did not report is_demo; refusing to assume a real account.",
                    )

                settings = details.get("settings") if isinstance(details.get("settings"), dict) else {}
                trade_mode = settings.get("trade_mode")
                account_status = settings.get("account_status")
                effective_desk = effective_desk_settings(profile)
                armed = effective_desk.trading_enabled
                if trade_mode == "enabled":
                    add("account_trade_mode", "pass", "Account trade_mode is enabled.")
                elif trade_mode is None:
                    add("account_trade_mode", "warn", "Account trade_mode was not reported.")
                elif armed:
                    add(
                        "account_trade_mode", "fail",
                        f"Account trade_mode is {trade_mode!r}; live order entry is armed.",
                    )
                else:
                    add(
                        "account_trade_mode", "warn",
                        f"Account trade_mode is {trade_mode!r}; the live desk will run read-only.",
                    )
                if account_status == "active":
                    add("account_status", "pass", "Account status is active.")
                elif account_status is None:
                    add("account_status", "warn", "Account status was not reported.")
                elif armed:
                    add(
                        "account_status", "fail",
                        f"Account status is {account_status!r}; live order entry is armed.",
                    )
                else:
                    add(
                        "account_status", "warn",
                        f"Account status is {account_status!r}; the live desk will run read-only.",
                    )
            elif details is not None:
                add("account_details", "fail", "Account details response is not a JSON object.")

            try:
                snapshot = session.get_json(f"/v1/trading/accounts/{account_id}/snapshot")
            except Exception as error:  # noqa: BLE001
                add(
                    "account_snapshot", "fail",
                    f"GET trading snapshot failed: {type(error).__name__}: {error}",
                )
            if isinstance(snapshot, dict):
                state = snapshot.get("account_state")
                if isinstance(state, dict) and state.get("equity") is not None:
                    add(
                        "account_snapshot", "pass",
                        f"Snapshot readable: {len(snapshot.get('positions') or [])} open position(s), "
                        f"{len(snapshot.get('orders') or [])} active order(s).",
                    )
                else:
                    add(
                        "account_snapshot", "warn",
                        "Snapshot returned without an account_state equity value.",
                    )
            elif snapshot is not None:
                add("account_snapshot", "fail", "Snapshot response is not a JSON object.")
            if isinstance(details, dict) and isinstance(snapshot, dict):
                account_summary = summarize_account(details, snapshot)

    return {
        "profile": "live",
        "ok": checks_ok(checks),
        "env_file": str(profile.live.env_file),
        "state_dir": str(profile.live.state_dir),
        "stage": {"number": profile.live.stage, "name": STAGE_NAMES[profile.live.stage]},
        "account_id_masked": mask_account_id(account_id),
        "account": account_summary,
        "checks": checks,
        "checked_at": now_ts,
    }
