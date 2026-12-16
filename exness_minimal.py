#!/usr/bin/env python3
"""Exness Trading API 最小验证脚本。

流程：
  1. 用 .env 里的凭据向 Gateway 发签名请求 GET /v1/trading/access-point?account_id=...
     发现该账户的 Access Point（结果缓存到 .cache/access_point.json，避免重复发现）
  2. 读取账户信息，确认签名 / 主机 / 权限都正常
  3. 拉一段最近已收盘的 K 线：GET /v1/market-data/accounts/{id}/candles
  4. 连 ticks WebSocket，订阅实时 bid/ask 几秒

用法：
  python exness_minimal.py                         # 读取脚本同目录的 .env
  python exness_minimal.py --instrument XAUUSD --timeframe M5 --candles 10 --ticks-seconds 5
  python exness_minimal.py --skip-ticks            # 只跑 REST
  python exness_minimal.py --refresh-ap            # 忽略缓存的 Access Point，重新发现
  python exness_minimal.py --self-test             # 只用文档测试向量校验签名实现，不联网
  python exness_minimal.py --env-file D:/path/to/.env

依赖：cryptography（必需），websockets（仅 ticks 需要）。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:  # pragma: no cover
    print("缺少依赖 cryptography，请先运行: python -m pip install -r requirements.txt", file=sys.stderr)
    raise SystemExit(2)

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = SCRIPT_DIR / ".env"
CACHE_FILE = SCRIPT_DIR / ".cache" / "access_point.json"
USER_AGENT = "IntelligentTrading-minimal/0.1"
WS_SUBPROTOCOL = "exness-ws-protocol"

TIMEFRAME_SECONDS = {
    "S1": 1, "S5": 5, "S15": 15,
    "M1": 60, "M3": 180, "M5": 300, "M10": 600, "M15": 900, "M30": 1800,
    "H1": 3600, "H2": 7200, "H4": 14400,
    "D1": 86400, "W1": 604800, "MN": 2592000,
}


class ConfigError(Exception):
    """配置或输入不合法。"""


class ApiError(Exception):
    """HTTP 非 2xx，或响应不是预期 JSON。"""

    def __init__(self, status, code=None, message=None, description=None, raw="", content_type=""):
        self.status = status
        self.code = code
        self.message = message
        self.description = description
        self.raw = raw
        self.content_type = content_type
        super().__init__(f"HTTP {status} code={code} {message}")


@dataclass
class Config:
    api_key: str
    private_key: Ed25519PrivateKey
    account_id: str
    discovery_base_url: str
    instrument: str
    timeframe: str
    candle_count: int
    ticks_seconds: float
    env_file: Path


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------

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


def load_signing_key(text: str) -> Ed25519PrivateKey:
    """支持两种格式：128 位十六进制（32 字节 seed + 32 字节公钥）或未加密 PKCS#8 PEM。"""
    text = text.strip()
    if text.startswith("-----BEGIN PRIVATE KEY-----"):
        try:
            key = serialization.load_pem_private_key(text.encode("utf-8"), password=None)
        except (ValueError, TypeError) as error:
            raise ConfigError(f"无法加载 PEM 私钥: {error}")
        if not isinstance(key, Ed25519PrivateKey):
            raise ConfigError("EXN_PRIVATE_KEY 不是 Ed25519 私钥")
        return key
    if not re.fullmatch(r"[0-9a-fA-F]{128}", text):
        raise ConfigError(
            "EXN_PRIVATE_KEY 应为 128 位十六进制 private_key（Key Management 提供）"
            "或未加密的 PKCS#8 PEM（-----BEGIN PRIVATE KEY-----）"
        )
    raw = bytes.fromhex(text)
    key = Ed25519PrivateKey.from_private_bytes(raw[:32])
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if public != raw[32:]:
        raise ConfigError("私钥中公钥部分与 seed 不匹配，请检查是否复制完整")
    return key


def load_config(env_file: Path, args: argparse.Namespace) -> Config:
    file_values = load_env_file(env_file)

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

    instrument = (args.instrument or value("EXN_INSTRUMENT") or "EURUSD").strip().upper()
    if not re.fullmatch(r"[A-Z0-9._-]{1,11}", instrument):
        raise ConfigError(f"品种名不合法: {instrument!r}（例如 EURUSD、XAUUSD）")
    timeframe = (args.timeframe or value("EXN_TIMEFRAME") or "M15").strip().upper()
    if timeframe not in TIMEFRAME_SECONDS:
        raise ConfigError(f"不支持的 timeframe: {timeframe!r}，可选: {' '.join(TIMEFRAME_SECONDS)}")

    candle_count = args.candles if args.candles is not None else _to_int(value("EXN_CANDLES_COUNT"), 20)
    if candle_count < 1:
        raise ConfigError("--candles / EXN_CANDLES_COUNT 必须 >= 1")
    ticks_seconds = (args.ticks_seconds if args.ticks_seconds is not None
                     else _to_float(value("EXN_TICKS_SECONDS"), 10.0))
    if ticks_seconds <= 0:
        raise ConfigError("--ticks-seconds / EXN_TICKS_SECONDS 必须 > 0")

    return Config(
        api_key=api_key,
        private_key=private_key,
        account_id=account_id,
        discovery_base_url=discovery_base_url,
        instrument=instrument,
        timeframe=timeframe,
        candle_count=candle_count,
        ticks_seconds=ticks_seconds,
        env_file=env_file,
    )


# ---------------------------------------------------------------------------
# 签名与 HTTP
# ---------------------------------------------------------------------------

def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def build_signed_headers(api_key: str, private_key: Ed25519PrivateKey, method: str,
                         path_with_query: str, body: bytes = b"", idempotency_key: str = "",
                         timestamp_ms: int | None = None) -> dict:
    """生成 6 个 EXN-* 签名头。GET 请求的 idempotency_key 必须为空字符串，但请求头不能省。"""
    timestamp = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    # 只序列化一次：编码和签名用的是同一份 UTF-8 字节
    payload = json.dumps({
        "api_key": api_key,
        "idempotency_key": idempotency_key,
        "timestamp": timestamp,
        "sign_version": 1,
        "method": method.upper(),
        "path": path_with_query,  # 包含 query，必须与实际发送的路径逐字节一致
        "body_hash": b64url(hashlib.sha256(body).digest()),
    }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {
        "EXN-API-KEY": api_key,
        "EXN-IDEMPOTENCY-KEY": idempotency_key,
        "EXN-TIMESTAMP": str(timestamp),
        "EXN-SIGN-VERSION": "1",
        "EXN-DATA": b64url(payload),
        "EXN-SIGN": b64url(private_key.sign(payload)),
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # 不把签名头转发到重定向目标


def http_call(method: str, base_url: str, path_with_query: str, headers: dict,
              body: bytes | None = None, timeout: float = 15.0):
    request = urllib.request.Request(base_url + path_with_query, data=body, headers=headers, method=method.upper())
    if body is not None:
        request.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        try:
            payload = error.read()
        except Exception:
            payload = b""
        content_type = error.headers.get("Content-Type", "") if error.headers is not None else ""
        return error.code, payload, content_type


class ExnessClient:
    def __init__(self, config: Config):
        self.config = config

    def request_json(self, base_url: str, method: str, path_with_query: str,
                     body: object | None = None, idempotency_key: str = "") -> dict:
        body_bytes = b"" if body is None else json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        headers = build_signed_headers(
            self.config.api_key, self.config.private_key, method, path_with_query,
            body_bytes, idempotency_key,
        )
        headers["User-Agent"] = USER_AGENT
        status, raw, content_type = http_call(
            method, base_url, path_with_query, headers,
            body_bytes if body is not None else None,
        )
        text = raw.decode("utf-8", errors="replace")
        if not (200 <= status < 300):
            code = message = description = None
            try:
                parsed = json.loads(text)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict):
                code = parsed.get("code")
                message = parsed.get("error_message") or parsed.get("message")
                description = parsed.get("description")
            raise ApiError(status, code, message, description, text[:300], content_type)
        if not text.strip():
            return {}
        try:
            parsed = json.loads(text)
        except ValueError:
            raise ApiError(status, None, "响应不是合法 JSON", None, text[:300], content_type)
        return parsed if isinstance(parsed, dict) else {"data": parsed}


ERROR_HINTS = {
    1000: "检查 EXN_API_KEY 是否正确/过期，以及能否访问该账户",
    1001: "签名不匹配：检查私钥格式、系统时钟，以及 EXN-DATA/EXN-SIGN 是否为无 padding 的 base64url",
    1002: "权限不足：检查 Key 的 scope、账户授权和 IP 白名单",
    2000: "账户不存在，或该 Key 无权访问该账户",
    3001: "请求参数不合法：签名里的 path 必须与实际发送的路径（含 query 编码）完全一致",
    3015: "触发了端点限流，稍后再试",
    4000: "品种不存在：换一个可用品种（可先查 GET .../instruments）",
    4003: "市场休市：稍后再试或换品种",
    4004: "当前没有报价（可能休市）",
}


def format_api_error(error: ApiError) -> str:
    line = f"HTTP {error.status}"
    if error.code is not None:
        line += f" / code {error.code}"
    if error.message:
        line += f" / {error.message}"
    if error.description:
        line += f" — {error.description}"
    lines = [line]
    hint = ERROR_HINTS.get(error.code) if error.code is not None else None
    if hint:
        lines.append(f"  提示: {hint}")
    if error.raw and error.code is None:
        snippet = " ".join(error.raw.split())[:200]
        lines.append(f"  响应片段（{error.content_type or '未知 Content-Type'}）: {snippet}")
        if "html" in (error.content_type or "").lower():
            lines.append("  提示: 非 JSON 的 403/HTML 多来自边缘层：确认 EXN_DISCOVERY_BASE_URL 是 DNS widget 里的 Gateway 主机、User-Agent 非空、账号有访问权限")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Access Point 发现与缓存
# ---------------------------------------------------------------------------

def _cache_key(config: Config) -> str:
    return f"{config.discovery_base_url}|{config.account_id}"


def load_cached_access_point(config: Config) -> str | None:
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    entry = data.get(_cache_key(config)) if isinstance(data, dict) else None
    if isinstance(entry, dict) and isinstance(entry.get("access_point"), str):
        return entry["access_point"]
    return None


def save_cached_access_point(config: Config, access_point: str) -> None:
    try:
        try:
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data[_cache_key(config)] = {
            "access_point": access_point,
            "resolved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # 缓存写失败不影响主流程


def resolve_access_point(client: ExnessClient, config: Config, refresh: bool = False):
    """返回 (access_point, from_cache)。发现结果会缓存到 .cache/access_point.json。"""
    if not refresh:
        cached = load_cached_access_point(config)
        if cached:
            try:
                return normalize_base_url(cached, "缓存的 access_point"), True
            except ConfigError:
                pass
    path = "/v1/trading/access-point?" + urllib.parse.urlencode({"account_id": config.account_id})
    data = client.request_json(config.discovery_base_url, "GET", path)
    value = data.get("access_point")
    if not isinstance(value, str) or not value:
        raise ApiError(200, None, "发现响应里缺少 access_point", None, json.dumps(data)[:200], "application/json")
    access_point = normalize_base_url(value, "access_point")
    save_cached_access_point(config, access_point)
    return access_point, False


# ---------------------------------------------------------------------------
# 行情
# ---------------------------------------------------------------------------

def candle_range(timeframe: str, count: int) -> tuple[str, str]:
    """返回 [from, to) —— 以当前周期的整点边界为 to，往前 count 根已收盘 K 线。"""
    step = TIMEFRAME_SECONDS[timeframe]
    now_s = int(time.time())
    end = now_s - (now_s % step)
    start = end - count * step
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return (
        datetime.fromtimestamp(start, timezone.utc).strftime(fmt),
        datetime.fromtimestamp(end, timezone.utc).strftime(fmt),
    )


def find_max_candles(limits_json: dict) -> int | None:
    """从 /limits 响应里找 getCandleHistory 的 max_candles_per_request。"""
    try:
        methods = limits_json["limits"]["rest"]["methods"]
    except (KeyError, TypeError):
        return None
    for method in methods:
        if isinstance(method, dict) and method.get("api_operation_id") == "getCandleHistory":
            value = (method.get("limits") or {}).get("max_candles_per_request")
            if isinstance(value, int) and value > 0:
                return value
    return None


def run_ticks(access_point: str, path: str, config: Config) -> int | None:
    """连接 ticks WebSocket 并订阅，返回收到的 tick 条数；缺依赖或连接失败返回 None。"""
    try:
        from websockets.exceptions import ConnectionClosed
        from websockets.sync.client import connect as ws_connect
    except ImportError:
        print("      未安装 websockets，跳过 ticks（python -m pip install websockets 后再试）")
        return None

    parts = urlsplit(access_point)
    ws_scheme = "ws" if parts.scheme == "http" else "wss"
    uri = f"{ws_scheme}://{parts.netloc}{path}"
    headers = build_signed_headers(config.api_key, config.private_key, "GET", path)
    try:
        connection_cm = ws_connect(
            uri,
            additional_headers=headers,
            subprotocols=[WS_SUBPROTOCOL],
            user_agent_header=USER_AGENT,
            open_timeout=10,
            close_timeout=3,
            max_size=2 ** 20,
        )
    except Exception as error:  # noqa: BLE001 - 最小脚本，直接给出原因
        print(f"      WebSocket 连接失败: {type(error).__name__}: {error}")
        return None

    ticks = 0
    others = 0
    # websockets 17 的 connect() 需要作为上下文管理器使用（退出时自动关闭连接）
    with connection_cm as connection:
        print(f"      已连接 {uri}")
        subscription = {
            "id": f"minimal-ticks-{int(time.time())}",
            "subscribe": {
                "event": "ticks",
                "instruments": [config.instrument],
                "send-last-ticks-on-subscribe": True,
            },
        }
        connection.send(json.dumps(subscription))
        deadline = time.monotonic() + config.ticks_seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                raw = connection.recv(timeout=remaining)
            except TimeoutError:
                break
            except ConnectionClosed as error:
                print(f"      连接已关闭: {error}")
                break
            text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw
            try:
                message = json.loads(text)
            except ValueError:
                message = None
            if isinstance(message, dict) and "bid" in message and "ask" in message:
                ticks += 1
                print(f"      {message.get('timestamp', '')}  {message.get('instrument', '')}  "
                      f"bid={message.get('bid')}  ask={message.get('ask')}")
            else:
                others += 1
                if others <= 5:
                    print(f"      [其他消息] {text[:300]}")
                if isinstance(message, dict) and message.get("error_message"):
                    break
    return ticks


# ---------------------------------------------------------------------------
# 文档测试向量自检（不联网）
# ---------------------------------------------------------------------------

TEST_VECTOR = {
    "private_key_hex": (
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
        "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    ),
    "private_key_pem": (
        "-----BEGIN PRIVATE KEY-----\n"
        "MC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\n"
        "-----END PRIVATE KEY-----\n"
    ),
    "api_key": "exnsk-synthetic-example",
    "timestamp": 1773656070123,
    "path": "/v1/trading/access-point?account_id=123456",
    "expected_data": (
        "eyJhcGlfa2V5IjoiZXhuc2stc3ludGhldGljLWV4YW1wbGUiLCJpZGVtcG90ZW5jeV9rZXkiOiIiLCJ0aW1lc3Rh"
        "bXAiOjE3NzM2NTYwNzAxMjMsInNpZ25fdmVyc2lvbiI6MSwibWV0aG9kIjoiR0VUIiwicGF0aCI6Ii92MS90cmFk"
        "aW5nL2FjY2Vzcy1wb2ludD9hY2NvdW50X2lkPTEyMzQ1NiIsImJvZHlfaGFzaCI6IjQ3REVRcGo4SEJTYS1fVElt"
        "Vy01SkNldVFlUmttNU5NcEpXWkczaFN1RlUifQ"
    ),
    "expected_sign": "l-H_Acia8YoTjKFMg-3fon3NOEX8TalNVA7c01DQ9dHb7pVBJC4y06qC-DbpETzh1KToiOprqEV6uzN3t69ICQ",
}


def run_self_test() -> int:
    ok = True
    for label, key_text in (("hex", TEST_VECTOR["private_key_hex"]), ("pem", TEST_VECTOR["private_key_pem"])):
        key = load_signing_key(key_text)
        headers = build_signed_headers(
            TEST_VECTOR["api_key"], key, "GET", TEST_VECTOR["path"], b"", "",
            timestamp_ms=TEST_VECTOR["timestamp"],
        )
        data_ok = headers["EXN-DATA"] == TEST_VECTOR["expected_data"]
        sign_ok = headers["EXN-SIGN"] == TEST_VECTOR["expected_sign"]
        print(f"self-test [{label}]: EXN-DATA {'OK' if data_ok else 'MISMATCH'}, "
              f"EXN-SIGN {'OK' if sign_ok else 'MISMATCH'}")
        ok = ok and data_ok and sign_ok
    print("签名实现与文档测试向量一致 ✅" if ok else "签名实现与文档测试向量不一致 ❌")
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Exness Trading API 最小验证脚本（发现 Access Point → 账户 → K 线 → ticks）")
    parser.add_argument("--env-file", help="配置文件路径，默认脚本同目录的 .env")
    parser.add_argument("--instrument", help="品种，默认取 EXN_INSTRUMENT 或 EURUSD")
    parser.add_argument("--timeframe", help="K 线周期，默认取 EXN_TIMEFRAME 或 M15")
    parser.add_argument("--candles", type=int, help="请求的已收盘 K 线根数，默认取 EXN_CANDLES_COUNT 或 20")
    parser.add_argument("--ticks-seconds", type=float, help="订阅 ticks 的秒数，默认取 EXN_TICKS_SECONDS 或 10")
    parser.add_argument("--skip-ticks", action="store_true", help="跳过 WebSocket ticks")
    parser.add_argument("--refresh-ap", action="store_true", help="忽略缓存的 Access Point，重新调用发现接口")
    parser.add_argument("--self-test", action="store_true", help="只校验签名实现（文档测试向量），不联网、不需要凭据")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_test()

    env_file = Path(args.env_file).expanduser().resolve() if args.env_file else DEFAULT_ENV_FILE
    if not env_file.exists() and not args.env_file:
        print(f"提示: 没有找到 {env_file}，只从环境变量读取配置。", file=sys.stderr)
    try:
        config = load_config(env_file, args)
    except ConfigError as error:
        print(f"配置错误: {error}", file=sys.stderr)
        return 2

    client = ExnessClient(config)
    try:
        print(f"[1/4] 发现 Access Point（Gateway: {config.discovery_base_url}）")
        access_point, from_cache = resolve_access_point(client, config, refresh=args.refresh_ap)
        print(f"      Access Point: {access_point}" + ("（来自缓存，--refresh-ap 可重新发现）" if from_cache else ""))

        print("[2/4] 读取账户信息")
        account_path = f"/v1/configuration/accounts/{config.account_id}/account"
        try:
            account = client.request_json(access_point, "GET", account_path)
        except (urllib.error.URLError, TimeoutError, OSError):
            if not from_cache:
                raise
            print("      缓存的 Access Point 连不上，重新发现 ...")
            access_point, from_cache = resolve_access_point(client, config, refresh=True)
            print(f"      Access Point: {access_point}")
            account = client.request_json(access_point, "GET", account_path)
        settings = account.get("settings") or {}
        print(f"      account_id={account.get('account_id')}  type={account.get('account_type')}  "
              f"is_demo={account.get('is_demo')}")
        print(f"      currency={settings.get('currency')}  leverage={settings.get('leverage')}  "
              f"trade_mode={settings.get('trade_mode')}  account_status={settings.get('account_status')}  "
              f"execution_mode={settings.get('execution_mode')}")

        print(f"[3/4] 行情: {config.instrument} {config.timeframe}（bid，最近已收盘 K 线）")
        instrument_q = urllib.parse.quote(config.instrument, safe="")
        conditions = client.request_json(
            access_point, "GET",
            f"/v1/configuration/accounts/{config.account_id}/instruments/{instrument_q}/conditions",
        )
        print(f"      point_digits={conditions.get('point_digits')}  volume_min={conditions.get('volume_min')}  "
              f"volume_max={conditions.get('volume_max')}  volume_step={conditions.get('volume_step')}  "
              f"trade_mode={conditions.get('trade_mode')}")

        count = config.candle_count
        try:
            limits = client.request_json(
                access_point, "GET", f"/v1/configuration/accounts/{config.account_id}/limits")
            max_candles = find_max_candles(limits)
            if max_candles and count > max_candles:
                print(f"      /limits 返回 max_candles_per_request={max_candles}，{count} 根按上限请求")
                count = max_candles
        except ApiError as error:
            print(f"      （读取 /limits 失败，跳过上限检查: {format_api_error(error)}）")

        from_iso, to_iso = candle_range(config.timeframe, count)
        query = urllib.parse.urlencode({
            "instrument": config.instrument,
            "timeframe": config.timeframe,
            "price_type": "bid",
            "from": from_iso,
            "to": to_iso,
        })
        candles_path = f"/v1/market-data/accounts/{config.account_id}/candles?{query}"
        data = client.request_json(access_point, "GET", candles_path)
        candles = data.get("candles") or []
        print(f"      [{from_iso}, {to_iso}) 返回 {len(candles)} 根")
        for candle in candles:
            print(f"      {candle.get('time')}  O={candle.get('open')}  H={candle.get('high')}  "
                  f"L={candle.get('low')}  C={candle.get('close')}  V={candle.get('volume')}")

        print(f"[4/4] 实时 ticks: {config.instrument}，订阅 {config.ticks_seconds:g} 秒")
        if args.skip_ticks:
            print("      已用 --skip-ticks 跳过")
        else:
            ticks_path = f"/v1/server-events/accounts/{config.account_id}/ws/ticks"
            received = run_ticks(access_point, ticks_path, config)
            if received is not None:
                print(f"      收到 {received} 条 tick")
        print("完成")
        return 0
    except ApiError as error:
        print(f"API 错误: {format_api_error(error)}", file=sys.stderr)
        return 1
    except ConfigError as error:
        print(f"响应异常: {error}", file=sys.stderr)
        return 1
    except urllib.error.URLError as error:
        print(f"网络错误: {error.reason}（检查网络/代理，以及 EXN_DISCOVERY_BASE_URL 是否为 DNS widget 里的 Gateway 主机）",
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中断")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
