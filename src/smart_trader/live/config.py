"""Live deployment profile: isolated credentials, state paths, and staged risk caps.

The live profile is intentionally strict. It loads all runtime configuration from a
dedicated env file (for example ``.env.real``), ignores ambient configuration environment
variables, forces all runtime state under ``LIVE_STATE_DIR``, rejects the strategy runner's
demo execution mode (which would submit to whichever account the credentials belong to),
and caps risk limits by observation stage. It never disables the pre-trade risk gates.
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from ..desk.config import DeskSettings, load_desk_settings
from ..exness.config import Config, load_config, load_env_file
from ..exness.errors import ConfigError
from ..intelligence.config import IntelligenceSettings, load_intelligence_settings
from ..research.data import parse_time
from ..risk.config import RiskSettings, load_risk_settings
from ..runner.config import RunnerSettings, load_runner_settings

LIVE_ENV_FILENAME = ".env.real"
DEFAULT_LIVE_STATE_DIR = "data/live"
STAGE_NAMES = {1: "observation", 2: "standard", 3: "scaled"}
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off", ""}
_ISOLATED_ENV_PREFIXES = ("EXN_", "DESK_", "RISK_", "RUNNER_", "INTEL_", "LIVE_")
_ISOLATED_EXACT_ENV = ("ANTHROPIC_API_KEY",)
_ENV_LOCK = threading.Lock()


@dataclass(frozen=True)
class LiveCaps:
    """Maximum risk limits allowed for one live observation stage."""

    max_risk_per_trade_pct: Decimal
    max_positions: int
    max_positions_per_instrument: int
    max_pending_orders: int
    max_notional_ratio: Decimal
    max_margin_ratio: Decimal
    max_daily_loss_pct: Decimal
    max_quote_age_s: float

    def to_dict(self) -> dict:
        return {
            "max_risk_per_trade_pct": str(self.max_risk_per_trade_pct),
            "max_positions": self.max_positions,
            "max_positions_per_instrument": self.max_positions_per_instrument,
            "max_pending_orders": self.max_pending_orders,
            "max_notional_ratio": str(self.max_notional_ratio),
            "max_margin_ratio": str(self.max_margin_ratio),
            "max_daily_loss_pct": str(self.max_daily_loss_pct),
            "max_quote_age_s": self.max_quote_age_s,
        }


STAGE_CAPS: dict[int, LiveCaps] = {
    1: LiveCaps(
        max_risk_per_trade_pct=Decimal("0.25"),
        max_positions=1,
        max_positions_per_instrument=1,
        max_pending_orders=1,
        max_notional_ratio=Decimal("1.0"),
        max_margin_ratio=Decimal("0.15"),
        max_daily_loss_pct=Decimal("1.0"),
        max_quote_age_s=15.0,
    ),
    2: LiveCaps(
        max_risk_per_trade_pct=Decimal("0.50"),
        max_positions=2,
        max_positions_per_instrument=1,
        max_pending_orders=2,
        max_notional_ratio=Decimal("2.0"),
        max_margin_ratio=Decimal("0.25"),
        max_daily_loss_pct=Decimal("1.5"),
        max_quote_age_s=15.0,
    ),
    3: LiveCaps(
        max_risk_per_trade_pct=Decimal("1.0"),
        max_positions=4,
        max_positions_per_instrument=2,
        max_pending_orders=4,
        max_notional_ratio=Decimal("3.0"),
        max_margin_ratio=Decimal("0.40"),
        max_daily_loss_pct=Decimal("2.5"),
        max_quote_age_s=15.0,
    ),
}


@dataclass(frozen=True)
class LiveSettings:
    env_file: Path
    state_dir: Path
    stage: int = 1
    trading_ack: bool = False
    require_real_account: bool = True
    observation_start: datetime | None = None
    min_observation_days: int = 14
    min_closed_deals: int = 10

    @property
    def stage_name(self) -> str:
        return STAGE_NAMES[self.stage]

    @property
    def caps(self) -> LiveCaps:
        return STAGE_CAPS[self.stage]


@dataclass(frozen=True)
class IsolatedPaths:
    state_dir: Path
    desk_db: Path
    runner_db: Path
    intel_db: Path
    kill_switch: Path
    reports_dir: Path
    models_dir: Path
    cache_dir: Path
    access_point_cache: Path
    candles_cache: Path

    def to_dict(self) -> dict:
        return {
            "state_dir": str(self.state_dir),
            "desk_db": str(self.desk_db),
            "runner_db": str(self.runner_db),
            "intel_db": str(self.intel_db),
            "kill_switch": str(self.kill_switch),
            "reports_dir": str(self.reports_dir),
            "models_dir": str(self.models_dir),
            "cache_dir": str(self.cache_dir),
            "access_point_cache": str(self.access_point_cache),
            "candles_cache": str(self.candles_cache),
        }


@dataclass(frozen=True)
class LiveProfile:
    config: Config
    desk_settings: DeskSettings
    risk_settings: RiskSettings
    runner_settings: RunnerSettings
    intelligence_settings: IntelligenceSettings
    live: LiveSettings

    @property
    def paths(self) -> IsolatedPaths:
        return isolated_paths(self.live)


def isolated_paths(settings: LiveSettings) -> IsolatedPaths:
    root = Path(settings.state_dir)
    cache_dir = root / ".cache"
    return IsolatedPaths(
        state_dir=root,
        desk_db=root / "desk.sqlite",
        runner_db=root / "runner.sqlite",
        intel_db=root / "intelligence.sqlite",
        kill_switch=root / "KILL_SWITCH",
        reports_dir=root / "reports",
        models_dir=root / "models",
        cache_dir=cache_dir,
        access_point_cache=cache_dir / "access_point.json",
        candles_cache=cache_dir / "candles",
    )


def _value(values: dict, name: str, default: str) -> str:
    env_value = os.environ.get(name)
    if env_value is not None and env_value.strip() != "":
        return env_value.strip()
    return (values.get(name) or default).strip()


def _bool(values: dict, name: str, default: bool) -> bool:
    raw = _value(values, name, "1" if default else "0").lower()
    if raw in _TRUTHY:
        return True
    if raw in _FALSY:
        return False
    raise ConfigError(f"{name} must be a boolean (1/0, true/false, yes/no, on/off), got {raw!r}")


def _int(values: dict, name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = _value(values, name, str(default))
    try:
        number = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from None
    if number < minimum or number > maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}, got {number}")
    return number


def _path(values: dict, name: str, default: str, base_dir: Path) -> Path:
    raw = _value(values, name, default)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def load_live_settings(env_file: Path, base_dir: Path | None = None) -> LiveSettings:
    env_path = Path(env_file).expanduser().resolve()
    values = load_env_file(env_path)
    base = Path(base_dir or env_path.parent or Path.cwd()).expanduser().resolve()
    stage = _int(values, "LIVE_STAGE", 1, minimum=1, maximum=3)
    observation_raw = _value(values, "LIVE_OBSERVATION_START", "")
    observation_start = None
    if observation_raw:
        try:
            observation_start = parse_time(observation_raw)
        except ValueError:
            raise ConfigError(
                "LIVE_OBSERVATION_START must be an ISO-8601 UTC timestamp, "
                f"got {observation_raw!r}"
            ) from None
    return LiveSettings(
        env_file=env_path,
        state_dir=_path(values, "LIVE_STATE_DIR", DEFAULT_LIVE_STATE_DIR, base),
        stage=stage,
        trading_ack=_bool(values, "LIVE_TRADING_ACK", False),
        require_real_account=_bool(values, "LIVE_REQUIRE_REAL_ACCOUNT", True),
        observation_start=observation_start,
        min_observation_days=_int(values, "LIVE_MIN_OBSERVATION_DAYS", 14, minimum=0, maximum=365),
        min_closed_deals=_int(values, "LIVE_MIN_CLOSED_DEALS", 10, minimum=0, maximum=1_000_000),
    )


@contextmanager
def _file_only_environment():
    """Temporarily hide ambient runtime configuration so live settings come from its env file."""
    saved: dict[str, str] = {}
    for key in list(os.environ):
        if key.startswith(_ISOLATED_ENV_PREFIXES) or key in _ISOLATED_EXACT_ENV:
            saved[key] = os.environ.pop(key)
    try:
        yield
    finally:
        os.environ.update(saved)


def load_live_profile(env_file: Path, base_dir: Path | None = None) -> LiveProfile:
    """Load the complete live profile from a dedicated env file only.

    Ambient ``EXN_*``, ``DESK_*``, ``RISK_*``, ``RUNNER_*``, ``INTEL_*``, ``LIVE_*`` and
    ``ANTHROPIC_API_KEY`` variables are ignored while loading so a shell configured for
    the demo desk cannot leak credentials, paths, or switches into the live profile.
    """
    env_path = Path(env_file).expanduser().resolve()
    if not env_path.exists():
        raise ConfigError(
            f"Live env file not found: {env_path}. Create a dedicated {LIVE_ENV_FILENAME} "
            "with live credentials and settings; do not reuse .env."
        )
    if env_path.name in (".env", ".env.example"):
        raise ConfigError(
            "The live profile requires a dedicated env file (for example .env.real), "
            f"not {env_path.name}."
        )
    base = Path(base_dir or env_path.parent or Path.cwd()).expanduser().resolve()
    with _ENV_LOCK, _file_only_environment():
        config = load_config(env_path, None)
        desk_settings = load_desk_settings(env_path, base_dir=base)
        risk_settings = load_risk_settings(env_path, base_dir=base)
        runner_settings = load_runner_settings(env_path, base_dir=base)
        intelligence_settings = load_intelligence_settings(env_path, base_dir=base)
        live = load_live_settings(env_path, base_dir=base)
    return LiveProfile(
        config=config,
        desk_settings=desk_settings,
        risk_settings=risk_settings,
        runner_settings=runner_settings,
        intelligence_settings=intelligence_settings,
        live=live,
    )


def effective_desk_settings(profile: LiveProfile) -> DeskSettings:
    paths = profile.paths
    return replace(
        profile.desk_settings,
        db_path=paths.desk_db,
        trading_enabled=profile.desk_settings.trading_enabled and profile.live.trading_ack,
    )


def effective_runner_settings(profile: LiveProfile) -> RunnerSettings:
    paths = profile.paths
    return replace(
        profile.runner_settings,
        db_path=paths.runner_db,
        report_path=paths.reports_dir / "runner_report.md",
    )


def effective_intelligence_settings(profile: LiveProfile) -> IntelligenceSettings:
    paths = profile.paths
    return replace(
        profile.intelligence_settings,
        db_path=paths.intel_db,
        report_dir=paths.reports_dir,
        model_dir=paths.models_dir,
    )


def _capped_decimal(value: Decimal, cap: Decimal) -> Decimal:
    if value <= 0:
        return cap
    return min(value, cap)


def _capped_int(value: int, cap: int) -> int:
    if value <= 0:
        return cap
    return min(value, cap)


def _capped_float(value: float, cap: float) -> float:
    if value <= 0:
        return cap
    return min(value, cap)


def effective_risk_settings(profile: LiveProfile) -> RiskSettings:
    """Return risk settings forced into safe live bounds for the configured stage.

    The master gate and mandatory SL/TP are always enabled, the kill switch path is the
    isolated live path, and every numeric limit is tightened to the stage cap when it is
    disabled (0) or looser than the cap. Stricter operator limits are preserved.
    """
    raw = profile.risk_settings
    caps = profile.live.caps
    return replace(
        raw,
        enabled=True,
        kill_switch_file=profile.paths.kill_switch,
        require_stop_loss=True,
        require_take_profit=True,
        max_risk_per_trade_pct=_capped_decimal(raw.max_risk_per_trade_pct, caps.max_risk_per_trade_pct),
        max_positions=_capped_int(raw.max_positions, caps.max_positions),
        max_positions_per_instrument=_capped_int(
            raw.max_positions_per_instrument, caps.max_positions_per_instrument
        ),
        max_pending_orders=_capped_int(raw.max_pending_orders, caps.max_pending_orders),
        max_notional_ratio=_capped_decimal(raw.max_notional_ratio, caps.max_notional_ratio),
        max_margin_ratio=_capped_decimal(raw.max_margin_ratio, caps.max_margin_ratio),
        max_daily_loss_pct=_capped_decimal(raw.max_daily_loss_pct, caps.max_daily_loss_pct),
        max_quote_age_s=_capped_float(raw.max_quote_age_s, caps.max_quote_age_s),
    )


def risk_adjustments(profile: LiveProfile) -> list[str]:
    """Describe every difference between configured and effective live risk settings."""
    raw = profile.risk_settings
    effective = effective_risk_settings(profile)
    adjustments: list[str] = []
    if not raw.enabled:
        adjustments.append("enabled: disabled -> enabled (risk gates cannot be disabled live)")
    if not raw.require_stop_loss:
        adjustments.append("require_stop_loss: disabled -> required")
    if not raw.require_take_profit:
        adjustments.append("require_take_profit: disabled -> required")
    fields = (
        "max_risk_per_trade_pct",
        "max_positions",
        "max_positions_per_instrument",
        "max_pending_orders",
        "max_notional_ratio",
        "max_margin_ratio",
        "max_daily_loss_pct",
        "max_quote_age_s",
    )
    for field in fields:
        before = getattr(raw, field)
        after = getattr(effective, field)
        if before != after:
            adjustments.append(f"{field}: {before} -> {after} (stage {profile.live.stage} cap)")
    return adjustments


def risk_limits_dict(settings: RiskSettings) -> dict:
    return {
        "enabled": settings.enabled,
        "require_stop_loss": settings.require_stop_loss,
        "require_take_profit": settings.require_take_profit,
        "max_risk_per_trade_pct": str(settings.max_risk_per_trade_pct),
        "max_positions": settings.max_positions,
        "max_positions_per_instrument": settings.max_positions_per_instrument,
        "max_pending_orders": settings.max_pending_orders,
        "max_notional_ratio": str(settings.max_notional_ratio),
        "max_margin_ratio": str(settings.max_margin_ratio),
        "max_daily_loss_pct": str(settings.max_daily_loss_pct),
        "max_quote_age_s": settings.max_quote_age_s,
    }


def _sibling_demo_paths(env_file: Path) -> set[Path]:
    demo_env = env_file.parent / ".env"
    if not demo_env.exists() or demo_env.resolve() == env_file.resolve():
        return set()
    values = load_env_file(demo_env)
    parent = env_file.parent.resolve()

    def demo_path(name: str, default: str) -> Path:
        raw = (values.get(name) or default).strip()
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = parent / path
        return path.resolve()

    return {
        demo_path("DESK_DB_PATH", "data/desk.sqlite"),
        demo_path("RUNNER_DB_PATH", "data/runner.sqlite"),
        demo_path("RUNNER_REPORT_PATH", "data/runner_report.md"),
        demo_path("INTEL_DB_PATH", "data/intelligence.sqlite"),
        demo_path("INTEL_REPORT_DIR", "data/intel_reports"),
        demo_path("INTEL_MODEL_DIR", "data/models"),
        demo_path("RISK_KILL_SWITCH_FILE", "data/KILL_SWITCH"),
        (parent / ".cache").resolve(),
    }


def isolation_conflicts(profile: LiveProfile) -> list[str]:
    """Return overlaps between live runtime paths and a sibling demo .env profile."""
    demo_paths = _sibling_demo_paths(profile.live.env_file)
    if not demo_paths:
        return []
    paths = profile.paths
    live_targets = {
        "state_dir": paths.state_dir,
        "desk_db": paths.desk_db,
        "runner_db": paths.runner_db,
        "intel_db": paths.intel_db,
        "kill_switch": paths.kill_switch,
        "reports_dir": paths.reports_dir,
        "models_dir": paths.models_dir,
        "cache_dir": paths.cache_dir,
    }
    conflicts: list[str] = []
    for label, live_path in live_targets.items():
        for demo_path in demo_paths:
            if (
                live_path == demo_path
                or live_path in demo_path.parents
                or demo_path in live_path.parents
            ):
                conflicts.append(f"{label} ({live_path}) overlaps demo path {demo_path}")
    return conflicts


def checks_ok(checks: list[dict]) -> bool:
    return not any(check.get("status") == "fail" for check in checks)


def static_checks(profile: LiveProfile) -> list[dict]:
    """Checks that need no network call: env/path isolation, risk gates, runner, trading."""
    checks: list[dict] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"name": name, "status": status, "detail": detail})

    env_file = profile.live.env_file
    if not env_file.exists():
        add("env_file", "fail", f"Live env file not found: {env_file}")
    elif env_file.name in (".env", ".env.example"):
        add("env_file", "fail", f"Live env file must be dedicated, not {env_file.name}")
    else:
        add("env_file", "pass", f"Dedicated live env file: {env_file}")

    conflicts = isolation_conflicts(profile)
    if conflicts:
        add("state_isolation", "fail", "; ".join(conflicts))
    else:
        add(
            "state_isolation", "pass",
            f"All live runtime state stays under {profile.live.state_dir} and does not overlap "
            "the sibling demo .env paths.",
        )

    runner = profile.runner_settings
    if runner.mode == "demo":
        add(
            "runner_mode", "fail",
            "RUNNER_MODE=demo is not allowed in the live profile because it would submit "
            "to the live account; use paper/signal or manual live-desk orders.",
        )
    else:
        add(
            "runner_mode", "pass",
            f"Runner mode {runner.mode!r} is local/dry-run; the live profile never enables "
            "live runner execution.",
        )

    risk = profile.risk_settings
    if not risk.enabled:
        add("risk_gates", "fail", "RISK_ENABLED=0 is not allowed in the live profile.")
    else:
        add("risk_gates", "pass", "Pre-trade risk gates are enabled.")
    if risk.require_stop_loss and risk.require_take_profit:
        add("required_exits", "pass", "Stop loss and take profit are required.")
    else:
        missing = []
        if not risk.require_stop_loss:
            missing.append("RISK_REQUIRE_STOP_LOSS=0")
        if not risk.require_take_profit:
            missing.append("RISK_REQUIRE_TAKE_PROFIT=0")
        add(
            "required_exits", "fail",
            f"Live orders must require SL and TP; found {', '.join(missing)}.",
        )

    adjustments = risk_adjustments(profile)
    if adjustments:
        add(
            "risk_limits", "warn",
            f"Stage {profile.live.stage} ({profile.live.stage_name}) caps applied: "
            + "; ".join(adjustments),
        )
    else:
        add(
            "risk_limits", "pass",
            f"Configured risk limits are within stage {profile.live.stage} "
            f"({profile.live.stage_name}) caps.",
        )

    configured_trading = profile.desk_settings.trading_enabled
    ack = profile.live.trading_ack
    if configured_trading and not ack:
        add(
            "trading_gate", "fail",
            "DESK_TRADING_ENABLED=1 requires LIVE_TRADING_ACK=1 in the live env file; "
            "live order entry is blocked.",
        )
    elif ack and not configured_trading:
        add(
            "trading_gate", "warn",
            "LIVE_TRADING_ACK=1 but DESK_TRADING_ENABLED=0; the live desk will run read-only.",
        )
    elif configured_trading and ack:
        add(
            "trading_gate", "pass",
            "Live order entry is armed (DESK_TRADING_ENABLED=1 and LIVE_TRADING_ACK=1) with "
            "stage-capped risk limits.",
        )
    else:
        add(
            "trading_gate", "pass",
            "Live desk is read-only (DESK_TRADING_ENABLED=0).",
        )

    kill_path = profile.paths.kill_switch
    if kill_path.exists():
        add(
            "kill_switch", "fail",
            f"Kill switch is active at {kill_path}; clear it before arming or scaling live trading.",
        )
    else:
        add("kill_switch", "pass", f"Kill switch is inactive ({kill_path}).")

    return checks
