"""Desk settings: listen address, watchlist, database path and the trading switch."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..exness.config import load_env_file
from ..exness.errors import ConfigError

DEFAULT_WATCHLIST = ("EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "US30", "BTCUSD")
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off", ""}


@dataclass(frozen=True)
class DeskSettings:
    host: str = "127.0.0.1"
    port: int = 8000
    watchlist: tuple[str, ...] = DEFAULT_WATCHLIST
    db_path: Path = Path("data/desk.sqlite")
    account_cache_ttl: float = 2.5
    conditions_ttl: float = 86400.0
    trading_enabled: bool = False


def load_desk_settings(env_file: Path, base_dir: Path | None = None) -> DeskSettings:
    values = load_env_file(env_file)

    def value(name: str, default: str = "") -> str:
        env_value = os.environ.get(name)
        if env_value and env_value.strip():
            return env_value.strip()
        return (values.get(name) or default).strip()

    host = value("DESK_HOST", "127.0.0.1")
    port_text = value("DESK_PORT", "8000")
    try:
        port = int(port_text)
    except ValueError:
        raise ConfigError(f"DESK_PORT must be an integer, got {port_text!r}") from None
    if not (0 < port < 65536):
        raise ConfigError(f"DESK_PORT must be between 1 and 65535, got {port}")

    raw_watchlist = value("DESK_WATCHLIST", ",".join(DEFAULT_WATCHLIST))
    watchlist = tuple(dict.fromkeys(item.strip().upper() for item in raw_watchlist.split(",") if item.strip()))
    db_raw = value("DESK_DB_PATH", "data/desk.sqlite")
    db_path = Path(db_raw).expanduser()
    if not db_path.is_absolute():
        db_path = (base_dir or env_file.parent or Path.cwd()) / db_path
    trading_raw = value("DESK_TRADING_ENABLED", "0").lower()
    if trading_raw in _TRUTHY:
        trading_enabled = True
    elif trading_raw in _FALSY:
        trading_enabled = False
    else:
        raise ConfigError(
            "DESK_TRADING_ENABLED must be a boolean (1/0, true/false, yes/no, on/off), "
            f"got {trading_raw!r}"
        )
    return DeskSettings(
        host=host,
        port=port,
        watchlist=watchlist or DEFAULT_WATCHLIST,
        db_path=db_path,
        trading_enabled=trading_enabled,
    )
