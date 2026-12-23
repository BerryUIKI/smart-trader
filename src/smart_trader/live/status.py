"""Offline live-profile status payload."""
from __future__ import annotations

import time

from .config import (
    LiveProfile,
    STAGE_NAMES,
    checks_ok,
    effective_desk_settings,
    effective_risk_settings,
    risk_adjustments,
    risk_limits_dict,
    static_checks,
)
from .observation import evaluate_observation, load_local_stores


def build_status(
    profile: LiveProfile,
    *,
    now: float | None = None,
    audit=None,
    risk_audit=None,
    history=None,
) -> dict:
    now_ts = time.time() if now is None else float(now)
    static = static_checks(profile)
    audit, risk_audit, history = load_local_stores(
        profile, audit=audit, risk_audit=risk_audit, history=history,
    )
    observation = evaluate_observation(
        profile, now=now_ts, audit=audit, risk_audit=risk_audit, history=history,
        static=static,
    )
    effective_desk = effective_desk_settings(profile)
    effective_risk = effective_risk_settings(profile)
    next_stage = (
        {"number": profile.live.stage + 1, "name": STAGE_NAMES[profile.live.stage + 1]}
        if profile.live.stage < max(STAGE_NAMES) else None
    )
    return {
        "profile": "live",
        "env_file": str(profile.live.env_file),
        "state_dir": str(profile.live.state_dir),
        "isolated_paths": profile.paths.to_dict(),
        "stage": {
            "number": profile.live.stage,
            "name": profile.live.stage_name,
            "next_stage": next_stage,
        },
        "caps": profile.live.caps.to_dict(),
        "trading": {
            "configured_enabled": profile.desk_settings.trading_enabled,
            "ack": profile.live.trading_ack,
            "effective_enabled": effective_desk.trading_enabled,
            "read_only": not effective_desk.trading_enabled,
        },
        "runner": {
            "enabled": profile.runner_settings.enabled,
            "mode": profile.runner_settings.mode,
            "live_execution": False,
        },
        "risk": {
            "configured": risk_limits_dict(profile.risk_settings),
            "effective": risk_limits_dict(effective_risk),
            "adjustments": risk_adjustments(profile),
        },
        "checks": static,
        "ok": checks_ok(static),
        "observation": observation,
        "checked_at": now_ts,
    }
