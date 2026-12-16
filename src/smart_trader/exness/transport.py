"""Signed HTTP transport and ExnessClient (retries / backoff / Retry-After parsing)."""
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
# Per the docs, 500/503 may be retried with backoff; 429 (rate limited) is not retried
# automatically by default and is left to the caller's rate limiter.
# Override via ExnessClient(retry_statuses=...).
RETRYABLE_STATUSES = frozenset({500, 503})
# URLError subclasses OSError; TimeoutError / ConnectionError / RemoteDisconnected are OSErrors too.
_NETWORK_ERRORS = (OSError, http.client.HTTPException)


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes
    content_type: str
    headers: dict[str, str]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # never forward signed headers to a redirect target


def http_call(method: str, base_url: str, path_with_query: str, headers: Mapping[str, str],
              body: bytes | None = None, timeout: float = 15.0) -> HttpResponse:
    """Send a single HTTP request without following redirects; non-2xx responses are returned
    as HttpResponse and network errors propagate."""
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
    """Convert a Retry-After header or response-body retry_after (seconds, HTTP date, ISO time)
    into a wait in seconds."""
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
    """Exness REST client with Ed25519 request signing.

    - Every attempt is signed afresh (new timestamp).
    - Only "safe to retry" requests are retried: GET/HEAD/OPTIONS, or writes carrying a non-empty
      idempotency key (the key stays the same across retries).
    - By default only 500/503 and network errors are retried with exponential backoff
      (backoff_base, 2*backoff_base, ...); when a response carries Retry-After / retry_after the
      larger of the two is used, capped at max_backoff.
    - 429 (rate limited) is not retried automatically per the docs; the raised ApiError exposes
      the server-suggested wait in ApiError.retry_after.
    """

    def __init__(self, config: Config, *, max_attempts: int = 3, backoff_base: float = 0.5,
                 max_backoff: float = 30.0, timeout: float = 15.0,
                 retry_statuses: frozenset[int] = RETRYABLE_STATUSES,
                 sleep: Callable[[float], None] = time.sleep):
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if backoff_base < 0 or max_backoff < 0:
            raise ValueError("backoff_base and max_backoff must not be negative")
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
        raise TransportError("request failed")  # unreachable: the loop always returns or raises

    @staticmethod
    def _parse_success(response: HttpResponse) -> dict:
        text = response.body.decode("utf-8", errors="replace")
        if not text.strip():
            return {}
        try:
            parsed = json.loads(text)
        except ValueError:
            raise ApiError(response.status, None, "response is not valid JSON", None, text[:300],
                           response.content_type)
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
