"""Build an isolated live DeskService from a validated live profile."""
from __future__ import annotations

from ..data.store import Store
from ..desk.service import DeskService
from ..exness.discovery import AccessPointCache
from ..exness.errors import ConfigError
from .config import (
    LiveProfile,
    effective_desk_settings,
    effective_intelligence_settings,
    effective_risk_settings,
    effective_runner_settings,
    static_checks,
)


def build_live_service(profile: LiveProfile, *, session=None, client=None) -> DeskService:
    """Wire the desk with isolated live paths and stage-capped risk settings.

    Refuses to start when any static live safety check fails (for example a demo runner
    mode, disabled risk gates, or a path overlap with the sibling demo profile).
    """
    checks = static_checks(profile)
    failures = [check for check in checks if check.get("status") == "fail"]
    if failures:
        details = "; ".join(f"{item['name']}: {item['detail']}" for item in failures)
        raise ConfigError(f"Live profile is not ready: {details}")
    paths = profile.paths
    desk_settings = effective_desk_settings(profile)
    risk_settings = effective_risk_settings(profile)
    runner_settings = effective_runner_settings(profile)
    intelligence_settings = effective_intelligence_settings(profile)
    store = Store(paths.desk_db)
    cache = AccessPointCache(paths.access_point_cache)
    return DeskService(
        profile.config,
        desk_settings,
        store=store,
        session=session,
        client=client,
        cache=cache,
        risk_settings=risk_settings,
        runner_settings=runner_settings,
        intelligence_settings=intelligence_settings,
    )
