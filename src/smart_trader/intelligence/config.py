"""Intelligence settings: local advisory reports, model registry, and optional LLM access.

All LLM access is read-only and disabled by default. The intelligence layer never
places, modifies, or cancels orders.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..exness.config import load_env_file
from ..exness.errors import ConfigError
from ..exness.market_data import TIMEFRAME_SECONDS

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off", ""}
LLM_EFFORTS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_LLM_MODEL = "claude-opus-5-6"
_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


@dataclass(frozen=True)
class IntelligenceSettings:
    enabled: bool = True
    db_path: Path = Path("data/intelligence.sqlite")
    report_dir: Path = Path("data/intel_reports")
    model_dir: Path = Path("data/models")
    lookback_bars: int = 120
    market_timeframe: str = "H1"
    llm_enabled: bool = False
    llm_model: str = DEFAULT_LLM_MODEL
    llm_api_key: str | None = field(default=None, repr=False, compare=False)
    llm_max_tokens: int = 4096
    llm_effort: str = "medium"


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
    return path


def load_intelligence_settings(
    env_file: Path, base_dir: Path | None = None,
) -> IntelligenceSettings:
    values = load_env_file(env_file)
    base = Path(base_dir or env_file.parent or Path.cwd())
    timeframe = _value(values, "INTEL_TIMEFRAME", "H1").upper()
    if timeframe not in TIMEFRAME_SECONDS:
        raise ConfigError(
            f"INTEL_TIMEFRAME must be a supported timeframe ({', '.join(TIMEFRAME_SECONDS)}), "
            f"got {timeframe!r}"
        )
    effort = _value(values, "INTEL_LLM_EFFORT", "medium").lower()
    if effort not in LLM_EFFORTS:
        raise ConfigError(
            f"INTEL_LLM_EFFORT must be one of {', '.join(LLM_EFFORTS)}, got {effort!r}"
        )
    model = _value(values, "INTEL_LLM_MODEL", DEFAULT_LLM_MODEL)
    if not _MODEL_ID_RE.fullmatch(model):
        raise ConfigError(
            "INTEL_LLM_MODEL must be a model id of 1-128 characters from letters, "
            "digits, '.', '_', ':', or '-'"
        )
    api_key = _value(values, "INTEL_LLM_API_KEY", "")
    if not api_key:
        api_key = (os.environ.get("ANTHROPIC_API_KEY") or values.get("ANTHROPIC_API_KEY") or "").strip()
    return IntelligenceSettings(
        enabled=_bool(values, "INTEL_ENABLED", True),
        db_path=_path(values, "INTEL_DB_PATH", "data/intelligence.sqlite", base),
        report_dir=_path(values, "INTEL_REPORT_DIR", "data/intel_reports", base),
        model_dir=_path(values, "INTEL_MODEL_DIR", "data/models", base),
        lookback_bars=_int(values, "INTEL_LOOKBACK_BARS", 120, minimum=20, maximum=2000),
        market_timeframe=timeframe,
        llm_enabled=_bool(values, "INTEL_LLM_ENABLED", False),
        llm_model=model,
        llm_api_key=api_key or None,
        llm_max_tokens=_int(values, "INTEL_LLM_MAX_TOKENS", 4096, minimum=256, maximum=16000),
        llm_effort=effort,
    )
