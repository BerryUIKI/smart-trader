"""配置加载：.env 解析、凭据校验、基础地址规范化。"""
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
    """极简 .env 解析：KEY=VALUE，# 开头为注释，支持引号和用 \\n 写成单行的 PEM。"""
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
        raise ConfigError(f"期望整数，得到 {value!r}")


def _to_float(value: str, default: float) -> float:
    if not value:
        return default
    try:
        return float(value)
    except ValueError:
        raise ConfigError(f"期望数字，得到 {value!r}")


def normalize_base_url(value: str, name: str) -> str:
    """校验并规范化基础地址：必须是 https://host（无路径/查询/凭据）；localhost 允许 http 便于本地测试。"""
    text = value.strip().rstrip("/")
    parts = urlsplit(text)
    is_local_http = parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")
    if ((parts.scheme != "https" and not is_local_http) or not parts.hostname
            or parts.username or parts.password
            or parts.path not in ("", "/") or parts.query or parts.fragment):
        raise ConfigError(f"{name} 应为形如 https://host 的地址（不带路径、查询参数或凭据），当前: {value!r}")
    return f"{parts.scheme}://{parts.netloc}"


def load_config(env_file: Path, args: argparse.Namespace | None = None) -> Config:
    """从环境变量与 .env 文件加载配置（环境变量优先）。args 可提供 instrument/timeframe/candles/ticks_seconds 覆盖。"""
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
        missing.append("EXN_PRIVATE_KEY 或 EXN_PRIVATE_KEY_FILE")
    if missing:
        hint = "" if env_file.exists() else f"（没有找到 {env_file}）"
        raise ConfigError(f"缺少配置: {', '.join(missing)}。请填写 {env_file}{hint}，或设置同名环境变量。")

    if not re.fullmatch(r"[1-9][0-9]*", account_id) or int(account_id) > 2**64 - 1:
        raise ConfigError(f"EXN_ACCOUNT_ID 应为正整数字符串，当前为: {account_id!r}")

    if not private_text:
        key_path = Path(private_file).expanduser()
        if not key_path.is_absolute():
            key_path = env_file.parent / key_path
        if not key_path.exists():
            raise ConfigError(f"找不到私钥文件: {key_path}")
        private_text = key_path.read_text(encoding="utf-8")

    private_key = load_signing_key(private_text)
    discovery_base_url = normalize_base_url(discovery_raw, "EXN_DISCOVERY_BASE_URL")

    instrument = (arg("instrument") or value("EXN_INSTRUMENT") or "EURUSD").strip().upper()
    if not re.fullmatch(r"[A-Z0-9._-]{1,11}", instrument):
        raise ConfigError(f"品种名不合法: {instrument!r}（例如 EURUSD、XAUUSD）")
    timeframe = (arg("timeframe") or value("EXN_TIMEFRAME") or "M15").strip().upper()
    if timeframe not in TIMEFRAME_SECONDS:
        raise ConfigError(f"不支持的 timeframe: {timeframe!r}，可选: {' '.join(TIMEFRAME_SECONDS)}")

    candles_arg = arg("candles")
    candle_count = candles_arg if candles_arg is not None else _to_int(value("EXN_CANDLES_COUNT"), 20)
    if candle_count < 1:
        raise ConfigError("--candles / EXN_CANDLES_COUNT 必须 >= 1")
    ticks_arg = arg("ticks_seconds")
    ticks_seconds = ticks_arg if ticks_arg is not None else _to_float(value("EXN_TICKS_SECONDS"), 10.0)
    if ticks_seconds <= 0:
        raise ConfigError("--ticks-seconds / EXN_TICKS_SECONDS 必须 > 0")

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
