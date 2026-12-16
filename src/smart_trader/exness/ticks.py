"""ticks WebSocket 订阅（websockets 同步客户端）。"""
from __future__ import annotations

import json
import time
from typing import Callable
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .signing import build_signed_headers
from .transport import USER_AGENT

WS_SUBPROTOCOL = "exness-ws-protocol"


def ws_url(access_point: str, path: str) -> str:
    parts = urlsplit(access_point)
    scheme = "ws" if parts.scheme == "http" else "wss"
    return f"{scheme}://{parts.netloc}{path}"


def run_ticks(access_point: str, path: str, *, api_key: str, private_key: Ed25519PrivateKey,
              instrument: str, seconds: float, subscription_id: str | None = None,
              on_connected: Callable[[str], None] | None = None,
              on_tick: Callable[[dict], None] | None = None,
              on_other: Callable[[str], None] | None = None,
              on_closed: Callable[[str], None] | None = None,
              user_agent: str = USER_AGENT) -> int:
    """连接 Exness ticks WebSocket 并订阅 instrument seconds 秒，返回收到的 tick 条数。

    - 缺 websockets 依赖抛 ImportError；连接/握手失败抛底层异常。
    - 连接中途被服务端关闭时调用 on_closed 并结束，不抛异常。
    - handshake 按 GET 请求签名，path 与转发给服务器的完全一致。
    """
    from websockets.exceptions import ConnectionClosed
    from websockets.sync.client import connect as ws_connect

    uri = ws_url(access_point, path)
    headers = build_signed_headers(api_key, private_key, "GET", path)
    connection_cm = ws_connect(
        uri,
        additional_headers=headers,
        subprotocols=[WS_SUBPROTOCOL],
        user_agent_header=user_agent,
        open_timeout=10,
        close_timeout=3,
        max_size=2 ** 20,
    )
    ticks = 0
    # websockets 17 的 connect() 需要作为上下文管理器使用（退出时自动关闭连接）
    with connection_cm as connection:
        if on_connected is not None:
            on_connected(uri)
        subscription = {
            "id": subscription_id or f"smarttrader-ticks-{int(time.time())}",
            "subscribe": {
                "event": "ticks",
                "instruments": [instrument],
                "send-last-ticks-on-subscribe": True,
            },
        }
        connection.send(json.dumps(subscription))
        deadline = time.monotonic() + seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                raw = connection.recv(timeout=remaining)
            except TimeoutError:
                break
            except ConnectionClosed as error:
                if on_closed is not None:
                    on_closed(str(error))
                break
            text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw
            try:
                message = json.loads(text)
            except ValueError:
                message = None
            if isinstance(message, dict) and "bid" in message and "ask" in message:
                ticks += 1
                if on_tick is not None:
                    on_tick(message)
            else:
                if on_other is not None:
                    on_other(text)
                if isinstance(message, dict) and message.get("error_message"):
                    break
    return ticks
