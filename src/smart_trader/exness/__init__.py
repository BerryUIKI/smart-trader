"""Exness Trading API v1.0.2 protocol layer.

Modules:
  signing      Ed25519 request signing, private-key parsing, documented test vector
  config       .env / environment configuration loading and validation
  transport    HTTP calls, ExnessClient (retries/backoff/Retry-After)
  discovery    Access Point discovery and caching
  market_data  Candle time ranges, /limits parsing
  ticks        ticks WebSocket subscription
  errors       Exception types and error hints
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
