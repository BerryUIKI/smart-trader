import base64
import hashlib
import json
import socket
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from smart_trader.exness.config import Config
from smart_trader.exness.errors import ApiError, TransportError
from smart_trader.exness.signing import TEST_VECTOR, b64url, load_signing_key
from smart_trader.exness.transport import ExnessClient


def make_config() -> Config:
    return Config(
        api_key=TEST_VECTOR["api_key"],
        private_key=load_signing_key(TEST_VECTOR["private_key_hex"]),
        account_id="123456",
        discovery_base_url="http://127.0.0.1:1",
        env_file=Path(".env"),
    )


def verify_request(headers_lower: dict, method: str, path: str, body: bytes) -> dict:
    for name in ("exn-api-key", "exn-idempotency-key", "exn-timestamp", "exn-sign-version", "exn-data", "exn-sign"):
        assert name in headers_lower, f"missing header {name}"
    data_b64 = headers_lower["exn-data"]
    sign_b64 = headers_lower["exn-sign"]
    raw = base64.urlsafe_b64decode(data_b64 + "=" * (-len(data_b64) % 4))
    payload = json.loads(raw)
    assert payload["api_key"] == headers_lower["exn-api-key"] == TEST_VECTOR["api_key"]
    assert payload["method"] == method
    assert payload["path"] == path
    assert str(payload["timestamp"]) == headers_lower["exn-timestamp"]
    assert payload["sign_version"] == 1 and headers_lower["exn-sign-version"] == "1"
    assert payload["idempotency_key"] == headers_lower["exn-idempotency-key"]
    assert payload["body_hash"] == b64url(hashlib.sha256(body).digest())
    signature = base64.urlsafe_b64decode(sign_b64 + "=" * (-len(sign_b64) % 4))
    public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(TEST_VECTOR["private_key_hex"])[32:])
    public_key.verify(signature, raw)
    return payload


class ServerState:
    def __init__(self):
        self.requests: list[dict] = []
        self.responses: list[tuple] = []
        self.default = None
        self.base_url = ""


@pytest.fixture
def api_server():
    state = ServerState()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _handle(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            state.requests.append({
                "method": self.command,
                "path": self.path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
            })
            if state.responses:
                status, headers, payload = state.responses.pop(0)
            elif state.default is not None:
                status, headers, payload = state.default
            else:
                status, headers, payload = 200, {}, {"ok": True}
            if isinstance(payload, (dict, list)):
                data = json.dumps(payload).encode("utf-8")
                base_headers = {"Content-Type": "application/json"}
            elif isinstance(payload, (bytes, bytearray)):
                data = bytes(payload)
                base_headers = {"Content-Type": "application/octet-stream"}
            else:
                data = str(payload).encode("utf-8")
                base_headers = {"Content-Type": "text/plain"}
            base_headers.update(headers)
            self.send_response(status)
            for name, value in base_headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if data:
                self.wfile.write(data)

        do_GET = do_POST = do_HEAD = _handle

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    state.base_url = f"http://127.0.0.1:{httpd.server_port}"
    yield state
    httpd.shutdown()
    httpd.server_close()


def test_get_signs_request_and_parses_json(api_server):
    client = ExnessClient(make_config())
    assert client.request_json(api_server.base_url, "GET", "/v1/test?b=2&a=1") == {"ok": True}
    assert len(api_server.requests) == 1
    request = api_server.requests[0]
    assert request["method"] == "GET"
    assert request["path"] == "/v1/test?b=2&a=1"
    assert request["headers"]["user-agent"] == "SmartTrader/0.1"
    verify_request(request["headers"], "GET", request["path"], request["body"])


def test_empty_success_body_returns_empty_dict(api_server):
    api_server.responses.append((200, {}, b""))
    client = ExnessClient(make_config())
    assert client.request_json(api_server.base_url, "GET", "/empty") == {}


def test_retries_500_503_with_exponential_backoff(api_server):
    api_server.responses.extend([
        (503, {}, {"code": 2, "error_message": "SYSTEM_TEMPORARY_UNAVAILABLE"}),
        (500, {}, {"code": 3, "error_message": "SYSTEM_INTERNAL_ERROR"}),
        (200, {}, {"ok": True}),
    ])
    sleeps = []
    client = ExnessClient(make_config(), max_attempts=3, backoff_base=0.5, sleep=sleeps.append)
    assert client.request_json(api_server.base_url, "GET", "/v1/test") == {"ok": True}
    assert sleeps == [0.5, 1.0]
    assert len(api_server.requests) == 3
    for request in api_server.requests:
        verify_request(request["headers"], "GET", request["path"], request["body"])


def test_retry_exhaustion_raises_api_error(api_server):
    api_server.default = (503, {}, {
        "code": 2, "error_message": "SYSTEM_TEMPORARY_UNAVAILABLE", "description": "retry later",
    })
    sleeps = []
    client = ExnessClient(make_config(), max_attempts=3, backoff_base=0.25, sleep=sleeps.append)
    with pytest.raises(ApiError) as excinfo:
        client.request_json(api_server.base_url, "GET", "/v1/test")
    error = excinfo.value
    assert (error.status, error.code, error.message, error.description) == (
        503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE", "retry later")
    assert sleeps == [0.25, 0.5]
    assert len(api_server.requests) == 3


def test_429_not_retried_by_default_but_reports_retry_after(api_server):
    api_server.responses.append((429, {"Retry-After": "0.2"}, {
        "code": 3015, "error_message": "REQUEST_RATE_LIMIT", "description": "slow down",
    }))
    sleeps = []
    client = ExnessClient(make_config(), sleep=sleeps.append)
    with pytest.raises(ApiError) as excinfo:
        client.request_json(api_server.base_url, "GET", "/v1/test")
    assert excinfo.value.status == 429 and excinfo.value.code == 3015
    assert excinfo.value.retry_after == pytest.approx(0.2)
    assert sleeps == []
    assert len(api_server.requests) == 1


def test_429_retry_when_enabled_honors_retry_after(api_server):
    api_server.responses.append((429, {"Retry-After": "2"}, {"code": 1003, "error_message": "AUTH_RATE_LIMIT"}))
    api_server.responses.append((200, {}, {"ok": True}))
    sleeps = []
    client = ExnessClient(make_config(), backoff_base=0.1,
                          retry_statuses=frozenset({429, 500, 503}), sleep=sleeps.append)
    assert client.request_json(api_server.base_url, "GET", "/v1/test") == {"ok": True}
    assert sleeps == [2.0]
    assert len(api_server.requests) == 2


def test_retry_after_from_body_iso_time(api_server):
    future = (datetime.now(timezone.utc) + timedelta(seconds=1.5)).isoformat().replace("+00:00", "Z")
    api_server.responses.append((429, {}, {
        "code": 1003, "error_message": "AUTH_RATE_LIMIT", "retry_after": future,
    }))
    client = ExnessClient(make_config(), sleep=lambda _: None)
    with pytest.raises(ApiError) as excinfo:
        client.request_json(api_server.base_url, "GET", "/v1/test")
    assert excinfo.value.retry_after == pytest.approx(1.5, abs=0.6)


def test_non_retryable_4xx_raises_immediately(api_server):
    api_server.responses.append((404, {}, {
        "code": 2000, "error_message": "ACCOUNT_NOT_FOUND", "description": "no such account",
    }))
    sleeps = []
    client = ExnessClient(make_config(), sleep=sleeps.append)
    with pytest.raises(ApiError) as excinfo:
        client.request_json(api_server.base_url, "GET", "/v1/test")
    assert (excinfo.value.status, excinfo.value.code) == (404, 2000)
    assert sleeps == []
    assert len(api_server.requests) == 1


def test_post_without_idempotency_key_is_not_retried(api_server):
    api_server.responses.append((503, {}, {"code": 2, "error_message": "SYSTEM_TEMPORARY_UNAVAILABLE"}))
    api_server.responses.append((200, {}, {"ok": True}))
    sleeps = []
    client = ExnessClient(make_config(), sleep=sleeps.append)
    with pytest.raises(ApiError):
        client.request_json(api_server.base_url, "POST", "/v1/trading/accounts/123456/positions",
                            {"instrument": "EURUSD"})
    assert sleeps == []
    assert len(api_server.requests) == 1


def test_post_with_idempotency_key_is_retried_with_same_key(api_server):
    api_server.responses.append((503, {}, {"code": 2, "error_message": "SYSTEM_TEMPORARY_UNAVAILABLE"}))
    api_server.responses.append((200, {}, {"accepted": True}))
    sleeps = []
    client = ExnessClient(make_config(), backoff_base=0.01, sleep=sleeps.append)
    body = {"instrument": "EURUSD", "side": "buy", "volume": "0.01"}
    result = client.request_json(api_server.base_url, "POST", "/v1/trading/accounts/123456/positions",
                                 body, idempotency_key="idem-0001")
    assert result == {"accepted": True}
    assert len(api_server.requests) == 2 and len(sleeps) == 1
    for request in api_server.requests:
        assert request["headers"]["content-type"] == "application/json"
        payload = verify_request(request["headers"], "POST", request["path"], request["body"])
        assert payload["idempotency_key"] == "idem-0001"
        assert json.loads(request["body"]) == body


def test_network_failure_raises_transport_error():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    sleeps = []
    client = ExnessClient(make_config(), max_attempts=2, backoff_base=0.1, timeout=2, sleep=sleeps.append)
    with pytest.raises(TransportError):
        client.request_json(f"http://127.0.0.1:{port}", "GET", "/v1/test")
    assert sleeps == [0.1]


def test_invalid_json_on_success_raises_api_error(api_server):
    api_server.responses.append((200, {"Content-Type": "text/html"}, b"<html>oops</html>"))
    client = ExnessClient(make_config())
    with pytest.raises(ApiError) as excinfo:
        client.request_json(api_server.base_url, "GET", "/v1/test")
    assert excinfo.value.status == 200
    assert "JSON" in (excinfo.value.message or "")


def test_redirect_is_not_followed(api_server):
    api_server.responses.append((302, {"Location": "http://example.invalid/elsewhere"}, b""))
    client = ExnessClient(make_config())
    with pytest.raises(ApiError) as excinfo:
        client.request_json(api_server.base_url, "GET", "/v1/test")
    assert excinfo.value.status == 302
    assert len(api_server.requests) == 1
