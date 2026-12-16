"""Exness Trading API v1.0.2 协议层。

模块：
  signing      Ed25519 请求签名、私钥解析、文档测试向量
  config       .env / 环境变量配置加载与校验
  transport    HTTP 调用、ExnessClient（重试/退避/Retry-After）
  discovery    Access Point 发现与缓存
  market_data  K 线时间区间、/limits 解析
  ticks        ticks WebSocket 订阅
  errors       异常类型与错误提示
"""
from .config import Config, load_config, load_env_file, normalize_base_url
from .discovery import AccessPointCache, resolve_access_point
from .errors import ApiError, ConfigError, TransportError, format_api_error
from .market_data import TIMEFRAME_SECONDS, candle_range, find_max_candles
from .signing import (
    TEST_VECTOR, VectorCheck, b64url, build_signed_headers, check_test_vector, load_signing_key,
)
from .ticks import WS_SUBPROTOCOL, run_ticks, ws_url
from .transport import USER_AGENT, ExnessClient, HttpResponse, http_call

__all__ = [
    "ApiError",
    "Config",
    "ConfigError",
    "AccessPointCache",
    "ExnessClient",
    "HttpResponse",
    "TEST_VECTOR",
    "TIMEFRAME_SECONDS",
    "TransportError",
    "USER_AGENT",
    "VectorCheck",
    "WS_SUBPROTOCOL",
    "b64url",
    "build_signed_headers",
    "candle_range",
    "check_test_vector",
    "find_max_candles",
    "format_api_error",
    "http_call",
    "load_config",
    "load_env_file",
    "load_signing_key",
    "normalize_base_url",
    "resolve_access_point",
    "run_ticks",
    "ws_url",
]
