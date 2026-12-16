"""Ed25519 请求签名（EXN-* 请求头）与文档测试向量。"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .errors import ConfigError


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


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


# ---------------------------------------------------------------------------
# 文档测试向量（RFC 8032 测试用私钥；由官方文档签名示例给出）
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


@dataclass(frozen=True)
class VectorCheck:
    label: str
    data_ok: bool
    sign_ok: bool


def check_test_vector() -> list[VectorCheck]:
    """用文档测试向量校验签名实现（hex 与 PEM 两种私钥格式）。"""
    results = []
    for label, key_text in (("hex", TEST_VECTOR["private_key_hex"]), ("pem", TEST_VECTOR["private_key_pem"])):
        key = load_signing_key(key_text)
        headers = build_signed_headers(
            TEST_VECTOR["api_key"], key, "GET", TEST_VECTOR["path"], b"", "",
            timestamp_ms=TEST_VECTOR["timestamp"],
        )
        results.append(VectorCheck(
            label=label,
            data_ok=headers["EXN-DATA"] == TEST_VECTOR["expected_data"],
            sign_ok=headers["EXN-SIGN"] == TEST_VECTOR["expected_sign"],
        ))
    return results
