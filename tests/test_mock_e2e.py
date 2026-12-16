"""End-to-end mock test: start a local REST + WebSocket mock and run the real exness_minimal.py.

The mock server verifies every request's EXN-* signature (including the WebSocket handshake)
with a test public key, and covers: /limits candle-cap clamping, access_point cache hits, and
the 404 error path for an unknown account.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

PROJECT = Path(__file__).resolve().parents[1]
ACCOUNT_ID = "123456"
API_KEY = "exnsk-mock-key"

_SEED = bytes(range(32))
_PRIVATE = Ed25519PrivateKey.from_private_bytes(_SEED)
_PUBLIC = _PRIVATE.public_key()
_PUBLIC_RAW = _PUBLIC.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
PRIVATE_HEX = _SEED.hex() + _PUBLIC_RAW.hex()


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def verify_headers(headers, method: str, path: str, body: bytes) -> str | None:
    """Return None when the signature is valid, otherwise an error description."""
    api_key = headers.get("EXN-API-KEY")
    idem = headers.get("EXN-IDEMPOTENCY-KEY")
    ts = headers.get("EXN-TIMESTAMP")
    ver = headers.get("EXN-SIGN-VERSION")
    data_b64 = headers.get("EXN-DATA")
    sign_b64 = headers.get("EXN-SIGN")
    if None in (api_key, idem, ts, ver, data_b64, sign_b64):
        return (f"missing header(s): api={api_key!r} idem={idem!r} ts={ts!r} ver={ver!r} "
                f"data={data_b64 is not None} sign={sign_b64 is not None}")
    if "=" in data_b64 or "=" in sign_b64:
        return "padding in base64url"
    try:
        payload_bytes = base64.urlsafe_b64decode(data_b64 + "=" * (-len(data_b64) % 4))
        signature = base64.urlsafe_b64decode(sign_b64 + "=" * (-len(sign_b64) % 4))
        payload = json.loads(payload_bytes)
    except Exception as error:  # noqa: BLE001
        return f"decode error: {error}"
    if payload.get("api_key") != api_key or api_key != API_KEY:
        return f"api_key mismatch: {payload.get('api_key')!r} vs {api_key!r}"
    if str(payload.get("timestamp")) != str(ts):
        return "timestamp mismatch"
    if payload.get("sign_version") != 1 or str(ver) != "1":
        return "sign_version mismatch"
    if payload.get("method") != method:
        return f"method mismatch: {payload.get('method')} vs {method}"
    if payload.get("path") != path:
        return f"path mismatch: {payload.get('path')!r} vs {path!r}"
    if payload.get("idempotency_key") != idem:
        return f"idempotency mismatch: {payload.get('idempotency_key')!r} vs {idem!r}"
    if payload.get("body_hash") != b64url(hashlib.sha256(body).digest()):
        return "body_hash mismatch"
    try:
        _PUBLIC.verify(signature, payload_bytes)
    except Exception as error:  # noqa: BLE001
        return f"signature invalid: {error}"
    return None


class State:
    def __init__(self):
        self.seen: list[tuple[str, str, str | None]] = []
        self.problems: list[str] = []
        self.ws_ok = False


def make_handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, status, obj):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            error = verify_headers(self.headers, "GET", self.path, body)
            state.seen.append(("GET", self.path, error))
            if error:
                self._send(401, {"code": 1001, "error_message": "AUTH_INVALID_SIGNATURE", "detail": error})
                return
            parts = urlsplit(self.path)
            path = parts.path
            query = parse_qs(parts.query)
            if path == f"/v1/server-events/accounts/{ACCOUNT_ID}/ws/ticks":
                self._handle_websocket()
                return
            if path == "/v1/trading/access-point":
                if query.get("account_id") != [ACCOUNT_ID]:
                    self._send(404, {"code": 2000, "error_message": "ACCOUNT_NOT_FOUND"})
                    return
                self._send(200, {"access_point": f"http://127.0.0.1:{self.server.server_port}",
                                 "account_id": ACCOUNT_ID})
            elif path == f"/v1/configuration/accounts/{ACCOUNT_ID}/account":
                self._send(200, {
                    "account_id": ACCOUNT_ID, "stream_id": "Standard", "account_type": "Standard",
                    "account_name": "Mock", "create_date": "2024-03-14T11:46:30+00:00", "is_demo": True,
                    "settings": {"currency": "USD", "leverage": "200", "margin_call_level": "60",
                                 "stopout_level": "0", "trade_mode": "enabled",
                                 "account_status": "active", "execution_mode": "market"},
                })
            elif path == f"/v1/configuration/accounts/{ACCOUNT_ID}/instruments/EURUSD/conditions":
                self._send(200, {
                    "instrument": "EURUSD", "description": "Euro vs US Dollar", "point_digits": 5,
                    "calc_mode": "forex", "exec_mode": "market", "margin_percent": "1",
                    "contract_size": "100000", "volume_min": "0.01", "volume_max": "200",
                    "volume_step": "0.01", "trade_mode": "enabled",
                })
            elif path == f"/v1/configuration/accounts/{ACCOUNT_ID}/limits":
                self._send(200, {"limits": {
                    "rest": {
                        "global_account_rate": {"limit": 100, "window_seconds": 60},
                        "methods": [
                            {"api_operation_id": "openPosition", "http_method": "POST",
                             "path": "/v1/trading/accounts/{account_id}/positions",
                             "rate_limit": {"limit": 5, "window_seconds": 60}},
                            {"api_operation_id": "getCandleHistory", "http_method": "GET",
                             "path": "/v1/market-data/accounts/{account_id}/candles",
                             "rate_limit": {"limit": 10, "window_seconds": 60},
                             "limits": {"max_candles_per_request": 5}},
                        ],
                    },
                    "websocket": {"global_account_limits": {}, "endpoints": []},
                }})
            elif path == f"/v1/market-data/accounts/{ACCOUNT_ID}/candles":
                try:
                    assert query["instrument"] == ["EURUSD"]
                    assert query["timeframe"] == ["M15"]
                    assert query["price_type"] == ["bid"]
                    start = datetime.strptime(query["from"][0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                    end = datetime.strptime(query["to"][0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                except Exception as error:  # noqa: BLE001
                    self._send(400, {"code": 3001, "error_message": "REQUEST_INVALID_PARAMETERS",
                                     "detail": str(error)})
                    return
                candles = []
                step = timedelta(minutes=15)
                t = start
                while t < end:
                    base = 1.05 + len(candles) * 0.0001
                    candles.append({
                        "time": t.strftime("%Y-%m-%dT%H:%M:%S+00:00"),
                        "open": round(base, 5), "high": round(base + 0.0005, 5),
                        "low": round(base - 0.0005, 5), "close": round(base + 0.0002, 5),
                        "volume": 100 + len(candles),
                    })
                    t += step
                self._send(200, {"candles": candles})
            else:
                self._send(404, {"code": 3014, "error_message": "REQUEST_OPERATION_NOT_FOUND"})

        def _handle_websocket(self):
            key = self.headers.get("Sec-WebSocket-Key")
            offered = [p.strip() for p in (self.headers.get("Sec-WebSocket-Protocol") or "").split(",") if p.strip()]
            if "exness-ws-protocol" not in offered:
                state.problems.append(f"ws: client did not offer subprotocol: {offered!r}")
            accept = base64.b64encode(
                hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
            ).decode()
            self.wfile.write((
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n"
                "Sec-WebSocket-Protocol: exness-ws-protocol\r\n\r\n"
            ).encode())
            self.wfile.flush()
            self.close_connection = True
            self.connection.settimeout(10)

            def read_frame():
                hdr = self.rfile.read(2)
                if len(hdr) < 2:
                    return None, b""
                b1, b2 = hdr[0], hdr[1]
                opcode = b1 & 0x0F
                length = b2 & 0x7F
                if length == 126:
                    length = int.from_bytes(self.rfile.read(2), "big")
                elif length == 127:
                    length = int.from_bytes(self.rfile.read(8), "big")
                mask = self.rfile.read(4) if (b2 & 0x80) else b""
                data = self.rfile.read(length) if length else b""
                if mask:
                    data = bytes(d ^ mask[i % 4] for i, d in enumerate(data))
                return opcode, data

            def send_frame(opcode, payload):
                header = bytes([0x80 | opcode])
                n = len(payload)
                if n < 126:
                    header += bytes([n])
                elif n < 65536:
                    header += bytes([126]) + n.to_bytes(2, "big")
                else:
                    header += bytes([127]) + n.to_bytes(8, "big")
                self.wfile.write(header + payload)
                self.wfile.flush()

            try:
                opcode, data = read_frame()
                if opcode != 1:
                    state.problems.append(f"ws: first frame opcode={opcode}")
                    return
                subscription = json.loads(data)
                if (subscription.get("subscribe", {}).get("event") != "ticks"
                        or subscription.get("subscribe", {}).get("instruments") != ["EURUSD"]):
                    state.problems.append(f"ws: bad subscription {subscription!r}")
                    return
                state.ws_ok = True
                for i in range(3):
                    send_frame(1, json.dumps({
                        "instrument": "EURUSD", "bid": 1.0512 + i * 0.0001, "ask": 1.0513 + i * 0.0001,
                        "timestamp": f"2026-12-16T14:00:0{i}+00:00",
                    }).encode())
                    time.sleep(0.05)
                while True:
                    op, payload = read_frame()
                    if op is None or op == 8:
                        break
                    if op == 9:
                        send_frame(10, payload)
            except Exception as error:  # noqa: BLE001
                state.problems.append(f"ws: {type(error).__name__}: {error}")

    return Handler


def test_exness_minimal_against_mock(tmp_path):
    state = State()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        env_path = tmp_path / ".env"
        env_path.write_text("\n".join([
            f"EXN_API_KEY={API_KEY}",
            f"EXN_PRIVATE_KEY={PRIVATE_HEX}",
            f"EXN_ACCOUNT_ID={ACCOUNT_ID}",
            f"EXN_DISCOVERY_BASE_URL=http://127.0.0.1:{httpd.server_port}",
            "EXN_INSTRUMENT=EURUSD",
            "EXN_TIMEFRAME=M15",
            "EXN_CANDLES_COUNT=8",
            "EXN_TICKS_SECONDS=1.2",
        ]) + "\n", encoding="utf-8")
        cache_path = tmp_path / "cache" / "access_point.json"
        env = os.environ.copy()
        for key in ("EXN_API_KEY", "EXN_PRIVATE_KEY", "EXN_PRIVATE_KEY_FILE", "EXN_ACCOUNT_ID",
                    "EXN_DISCOVERY_BASE_URL", "EXN_INSTRUMENT", "EXN_TIMEFRAME",
                    "EXN_CANDLES_COUNT", "EXN_TICKS_SECONDS"):
            env.pop(key, None)
        script = PROJECT / "exness_minimal.py"

        def run(*extra, env_file=env_path):
            return subprocess.run(
                [sys.executable, str(script), "--env-file", str(env_file),
                 "--cache-file", str(cache_path), *extra],
                cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
            )

        first = run()
        assert first.returncode == 0, first.stdout + first.stderr
        assert "returned 5 candles" in first.stdout          # /limits caps 8 candles to 5
        assert "received 3 ticks" in first.stdout
        assert all(error is None for _, _, error in state.seen), [s for s in state.seen if s[2]]
        assert state.ws_ok and not state.problems, state.problems
        assert any(path.startswith("/v1/trading/access-point?") for _, path, _ in state.seen)
        assert cache_path.exists()

        # Second run hits the cache: the discovery endpoint is not called again
        before = len(state.seen)
        second = run("--skip-ticks", "--candles", "3")
        assert second.returncode == 0, second.stdout + second.stderr
        assert "returned 3 candles" in second.stdout
        assert not any(path.startswith("/v1/trading/access-point") for _, path, _ in state.seen[before:])
        assert all(error is None for _, _, error in state.seen)

        # Error path: unknown account -> discovery returns 404 ACCOUNT_NOT_FOUND -> exit code 1
        env_bad = tmp_path / ".env.bad"
        env_bad.write_text(
            env_path.read_text(encoding="utf-8").replace("EXN_ACCOUNT_ID=123456", "EXN_ACCOUNT_ID=999"),
            encoding="utf-8",
        )
        bad = run("--skip-ticks", env_file=env_bad)
        assert bad.returncode == 1
        assert "HTTP 404" in bad.stderr and "ACCOUNT_NOT_FOUND" in bad.stderr
        assert "Hint:" in bad.stderr
    finally:
        httpd.shutdown()
        httpd.server_close()
