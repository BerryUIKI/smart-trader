"""Configuration loading: .env parsing, credential validation, base-URL normalization."""
from __future__ import annotations

import argparse
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .errors import ConfigError
from .market_data import TIMEFRAME_SECONDS
from .signing import load_signing_key


@dataclass(frozen=True)
class Config:
    api_key: str = field(repr=False)
    private_key: Ed25519PrivateKey = field(repr=False)
    account_id: str
    discovery_base_url: str
    env_file: Path
    instrument: str = "EURUSD"
    timeframe: str = "M15"
    candle_count: int = 20
    ticks_seconds: float = 10.0


def load_env_file(path: Path) -> dict:
    """Minimal .env parser: KEY=VALUE, '#' starts a comment, supports quotes and single-line PEM written with \\n."""
    values = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value.replace("\\n", "\n")
    return values


def _to_int(value: str, default: int) -> int:
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        raise ConfigError(f"expected an integer, got {value!r}")


def _to_float(value: str, default: float) -> float:
    if not value:
        return default
    try:
        return float(value)
    except ValueError:
        raise ConfigError(f"expected a number, got {value!r}")


def normalize_base_url(value: str, name: str) -> str:
    """Validate and normalize a base URL: must be https://host (no path, query, or credentials);
    http is allowed for localhost so local tests work."""
    text = value.strip().rstrip("/")
    parts = urlsplit(text)
    is_local_http = parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")
    if ((parts.scheme != "https" and not is_local_http) or not parts.hostname
            or parts.username or parts.password
            or parts.path not in ("", "/") or parts.query or parts.fragment):
        raise ConfigError(f"{name} must look like https://host (no path, query, or credentials), got: {value!r}")
    return f"{parts.scheme}://{parts.netloc}"


def load_config(env_file: Path, args: argparse.Namespace | None = None) -> Config:
    """Load configuration from environment variables and the .env file (environment wins).
    args may override instrument/timeframe/candles/ticks_seconds."""
    file_values = load_env_file(env_file)

    def arg(name: str):
        return getattr(args, name, None) if args is not None else None

    def value(name: str) -> str:
        env_value = os.environ.get(name)
        if env_value and env_value.strip():
            return env_value.strip()
        return file_values.get(name, "").strip()

    api_key = value("EXN_API_KEY")
    account_id = value("EXN_ACCOUNT_ID")
    discovery_raw = value("EXN_DISCOVERY_BASE_URL")
    private_text = value("EXN_PRIVATE_KEY")
    private_file = value("EXN_PRIVATE_KEY_FILE")

    missing = []
    if not api_key:
        missing.append("EXN_API_KEY")
    if not account_id:
        missing.append("EXN_ACCOUNT_ID")
    if not discovery_raw:
        missing.append("EXN_DISCOVERY_BASE_URL")
    if not private_text and not private_file:
        missing.append("EXN_PRIVATE_KEY or EXN_PRIVATE_KEY_FILE")
    if missing:
        hint = "" if env_file.exists() else f" (file not found: {env_file})"
        raise ConfigError(f"Missing configuration: {', '.join(missing)}. Fill in {env_file}{hint}, "
                          "or set the matching environment variables.")

    if not re.fullmatch(r"[1-9][0-9]*", account_id) or int(account_id) > 2**64 - 1:
        raise ConfigError(f"EXN_ACCOUNT_ID must be a positive integer string, got: {account_id!r}")

    if not private_text:
        key_path = Path(private_file).expanduser()
        if not key_path.is_absolute():
            key_path = env_file.parent / key_path
        if not key_path.exists():
            raise ConfigError(f"Private key file not found: {key_path}")
        private_text = key_path.read_text(encoding="utf-8")

    private_key = load_signing_key(private_text)
    discovery_base_url = normalize_base_url(discovery_raw, "EXN_DISCOVERY_BASE_URL")

    instrument = (arg("instrument") or value("EXN_INSTRUMENT") or "EURUSD").strip().upper()
    if not re.fullmatch(r"[A-Z0-9._-]{1,11}", instrument):
        raise ConfigError(f"Invalid instrument: {instrument!r} (for example EURUSD, XAUUSD)")
    timeframe = (arg("timeframe") or value("EXN_TIMEFRAME") or "M15").strip().upper()
    if timeframe not in TIMEFRAME_SECONDS:
        raise ConfigError(f"Unsupported timeframe: {timeframe!r}. Available: {' '.join(TIMEFRAME_SECONDS)}")

    candles_arg = arg("candles")
    candle_count = candles_arg if candles_arg is not None else _to_int(value("EXN_CANDLES_COUNT"), 20)
    if candle_count < 1:
        raise ConfigError("--candles / EXN_CANDLES_COUNT must be >= 1")
    ticks_arg = arg("ticks_seconds")
    ticks_seconds = ticks_arg if ticks_arg is not None else _to_float(value("EXN_TICKS_SECONDS"), 10.0)
    if ticks_seconds <= 0:
        raise ConfigError("--ticks-seconds / EXN_TICKS_SECONDS must be > 0")

    return Config(
        api_key=api_key,
        private_key=private_key,
        account_id=account_id,
        discovery_base_url=discovery_base_url,
        env_file=env_file,
        instrument=instrument,
        timeframe=timeframe,
        candle_count=candle_count,
        ticks_seconds=ticks_seconds,
    )
