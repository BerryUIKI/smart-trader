"""带签名的 HTTP 传输层与 ExnessClient（重试 / 退避 / Retry-After 解析）。"""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable, Mapping

from .config import Config
from .errors import ApiError, TransportError
from .signing import build_signed_headers

USER_AGENT = "SmartTrader/0.1"
# 按文档：500/503 可以退避重试；429（限流）默认不自动重试，由上层限流器处理。
# 可通过 ExnessClient(retry_statuses=...) 覆盖。
RETRYABLE_STATUSES = frozenset({500, 503})
# URLError 是 OSError 的子类；TimeoutError / ConnectionError / RemoteDisconnected 也都是 OSError。
_NETWORK_ERRORS = (OSError, http.client.HTTPException)


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes
    content_type: str
    headers: dict[str, str]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # 不把签名头转发到重定向目标


def http_call(method: str, base_url: str, path_with_query: str, headers: Mapping[str, str],
              body: bytes | None = None, timeout: float = 15.0) -> HttpResponse:
    """发一次 HTTP 请求，不解引用重定向；HTTP 非 2xx 也以 HttpResponse 返回，网络错误向上抛。"""
    request = urllib.request.Request(base_url + path_with_query, data=body, headers=dict(headers),
                                     method=method.upper())
    if body is not None:
        request.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            return HttpResponse(
                status=response.status,
                body=response.read(),
                content_type=response.headers.get("Content-Type", ""),
                headers={k.lower(): v for k, v in response.headers.items()},
            )
    except urllib.error.HTTPError as error:
        try:
            payload = error.read()
        except Exception:
            payload = b""
        response_headers = {k.lower(): v for k, v in error.headers.items()} if error.headers is not None else {}
        return HttpResponse(
            status=error.code,
            body=payload,
            content_type=response_headers.get("content-type", ""),
            headers=response_headers,
        )


def _retry_after_value(raw) -> float | None:
    """把 Retry-After 头或响应体 retry_after（秒数、HTTP 日期、ISO 时间）转成等待秒数。"""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return max(0.0, float(raw))
    text = str(raw).strip()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def _parse_retry_after(headers: Mapping[str, str], payload: dict | None) -> float | None:
    header_value = headers.get("retry-after")
    if header_value:
        parsed = _retry_after_value(header_value)
        if parsed is not None:
            return parsed
    if isinstance(payload, dict) and payload.get("retry_after") is not None:
        return _retry_after_value(payload.get("retry_after"))
    return None


class ExnessClient:
    """带 Ed25519 签名的 Exness REST 客户端。

    - 每次尝试都会重新生成签名（新 timestamp）。
    - 只对“可安全重试”的请求重试：GET/HEAD/OPTIONS，或带非空幂等键的写请求（重试时幂等键不变）。
    - 默认只对 500/503 与网络错误做指数退避重试（backoff_base, 2*backoff_base, ...）；
      响应带 Retry-After / retry_after 时取两者较大值，并封顶 max_backoff。
    - 429（限流）按文档不自动重试，抛出的 ApiError.retry_after 带上服务端建议的等待秒数。
    """

    def __init__(self, config: Config, *, max_attempts: int = 3, backoff_base: float = 0.5,
                 max_backoff: float = 30.0, timeout: float = 15.0,
                 retry_statuses: frozenset[int] = RETRYABLE_STATUSES,
                 sleep: Callable[[float], None] = time.sleep):
        if max_attempts < 1:
            raise ValueError("max_attempts 必须 >= 1")
        if backoff_base < 0 or max_backoff < 0:
            raise ValueError("backoff_base / max_backoff 不能为负")
        self.config = config
        self.max_attempts = max_attempts
        self.backoff_base = backoff_base
        self.max_backoff = max_backoff
        self.timeout = timeout
        self.retry_statuses = frozenset(retry_statuses)
        self._sleep = sleep

    def _retry_delay(self, attempt: int, retry_after: float | None) -> float:
        delay = self.backoff_base * (2 ** (attempt - 1))
        if retry_after is not None:
            delay = max(delay, retry_after)
        return min(delay, self.max_backoff)

    def request_json(self, base_url: str, method: str, path_with_query: str,
                     body: object | None = None, idempotency_key: str = "") -> dict:
        method = method.upper()
        body_bytes = b"" if body is None else json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        safe_to_retry = method in ("GET", "HEAD", "OPTIONS") or bool(idempotency_key)
        for attempt in range(1, self.max_attempts + 1):
            headers = build_signed_headers(
                self.config.api_key, self.config.private_key, method, path_with_query,
                body_bytes, idempotency_key,
            )
            headers["User-Agent"] = USER_AGENT
            try:
                response = http_call(
                    method, base_url, path_with_query, headers,
                    body_bytes if body is not None else None, timeout=self.timeout,
                )
            except _NETWORK_ERRORS as error:
                if safe_to_retry and attempt < self.max_attempts:
                    self._sleep(self._retry_delay(attempt, None))
                    continue
                raise TransportError(f"{type(error).__name__}: {error}") from error

            if 200 <= response.status < 300:
                return self._parse_success(response)

            error = self._api_error(response)
            if response.status in self.retry_statuses and safe_to_retry and attempt < self.max_attempts:
                self._sleep(self._retry_delay(attempt, error.retry_after))
                continue
            raise error
        raise TransportError("请求失败")  # 循环内一定 return/raise，仅用于类型完整性

    @staticmethod
    def _parse_success(response: HttpResponse) -> dict:
        text = response.body.decode("utf-8", errors="replace")
        if not text.strip():
            return {}
        try:
            parsed = json.loads(text)
        except ValueError:
            raise ApiError(response.status, None, "响应不是合法 JSON", None, text[:300], response.content_type)
        return parsed if isinstance(parsed, dict) else {"data": parsed}

    @staticmethod
    def _api_error(response: HttpResponse) -> ApiError:
        text = response.body.decode("utf-8", errors="replace")
        code = message = description = None
        parsed = None
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            code = parsed.get("code")
            message = parsed.get("error_message") or parsed.get("message")
            description = parsed.get("description")
        retry_after = _parse_retry_after(response.headers, parsed if isinstance(parsed, dict) else None)
        return ApiError(response.status, code, message, description, text[:300], response.content_type,
                        retry_after=retry_after)
