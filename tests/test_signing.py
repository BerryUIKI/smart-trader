import base64
import hashlib
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from smart_trader.exness.errors import ConfigError
from smart_trader.exness.signing import (
    TEST_VECTOR,
    b64url,
    build_signed_headers,
    check_test_vector,
    load_signing_key,
)

PAYLOAD_FIELDS = ["api_key", "idempotency_key", "timestamp", "sign_version", "method", "path", "body_hash"]


def _decode_data(headers):
    data = headers["EXN-DATA"]
    raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    return raw, json.loads(raw)


def _decode_sign(headers):
    sign = headers["EXN-SIGN"]
    return base64.urlsafe_b64decode(sign + "=" * (-len(sign) % 4))


@pytest.mark.parametrize("key_field", ["private_key_hex", "private_key_pem"])
def test_official_vector_matches(key_field):
    key = load_signing_key(TEST_VECTOR[key_field])
    headers = build_signed_headers(
        TEST_VECTOR["api_key"], key, "GET", TEST_VECTOR["path"], b"", "",
        timestamp_ms=TEST_VECTOR["timestamp"],
    )
    assert headers["EXN-API-KEY"] == TEST_VECTOR["api_key"]
    assert headers["EXN-IDEMPOTENCY-KEY"] == ""
    assert headers["EXN-TIMESTAMP"] == str(TEST_VECTOR["timestamp"])
    assert headers["EXN-SIGN-VERSION"] == "1"
    assert headers["EXN-DATA"] == TEST_VECTOR["expected_data"]
    assert headers["EXN-SIGN"] == TEST_VECTOR["expected_sign"]
    assert "=" not in headers["EXN-DATA"] and "=" not in headers["EXN-SIGN"]


def test_check_test_vector_all_ok():
    results = check_test_vector()
    assert [result.label for result in results] == ["hex", "pem"]
    assert all(result.data_ok and result.sign_ok for result in results)


def test_empty_body_hash_and_field_order():
    key = load_signing_key(TEST_VECTOR["private_key_hex"])
    headers = build_signed_headers("k", key, "get", "/v1/x?b=2&a=1", timestamp_ms=1)
    payload = _decode_data(headers)[1]
    assert payload["body_hash"] == "47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU"
    assert payload["method"] == "GET"
    assert payload["path"] == "/v1/x?b=2&a=1"  # path and query are signed as-is, not reordered
    assert payload["sign_version"] == 1
    assert list(payload) == PAYLOAD_FIELDS


def test_mutation_headers_include_body_hash_and_idempotency():
    key = load_signing_key(TEST_VECTOR["private_key_hex"])
    body = b'{"instrument":"EURUSD","side":"buy","volume":"0.10"}'
    headers = build_signed_headers("k", key, "post", "/v1/trading/accounts/1/positions", body, "idem-123",
                                   timestamp_ms=5)
    raw, payload = _decode_data(headers)
    assert headers["EXN-IDEMPOTENCY-KEY"] == "idem-123"
    assert payload["idempotency_key"] == "idem-123"
    assert payload["method"] == "POST"
    assert payload["body_hash"] == b64url(hashlib.sha256(body).digest())
    # The signature verifies against the corresponding public key
    public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(TEST_VECTOR["private_key_hex"])[32:])
    public_key.verify(_decode_sign(headers), raw)


def test_load_signing_key_rejects_mismatched_public_half():
    good = TEST_VECTOR["private_key_hex"]
    replacement = "0" if good[64] != "0" else "1"
    bad = good[:64] + replacement + good[65:]
    with pytest.raises(ConfigError, match="public key"):
        load_signing_key(bad)


@pytest.mark.parametrize("text", [
    "",
    "abc",
    "-----BEGIN PRIVATE KEY-----\nnot-base64\n-----END PRIVATE KEY-----",
])
def test_load_signing_key_rejects_bad_input(text):
    with pytest.raises(ConfigError):
        load_signing_key(text)
