from pathlib import Path

import pytest

from smart_trader.exness.config import Config
from smart_trader.exness.discovery import AccessPointCache
from smart_trader.exness.errors import TransportError
from smart_trader.exness.session import ExnessSession
from smart_trader.exness.signing import TEST_VECTOR, load_signing_key


def make_config() -> Config:
    return Config(
        api_key="k",
        private_key=load_signing_key(TEST_VECTOR["private_key_hex"]),
        account_id="123456",
        discovery_base_url="https://api.exness.com",
        env_file=Path(".env"),
    )


class StubClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request_json(self, base_url, method, path_with_query, body=None, idempotency_key=""):
        self.calls.append((base_url, method, path_with_query))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_session_connects_and_gets_json():
    client = StubClient([{"access_point": "https://ap-a.exness.com"}, {"ok": 1}])
    session = ExnessSession(client, make_config())
    assert session.get_json("/v1/x") == {"ok": 1}
    assert client.calls == [
        ("https://api.exness.com", "GET", "/v1/trading/access-point?account_id=123456"),
        ("https://ap-a.exness.com", "GET", "/v1/x"),
    ]


def test_session_rediscovers_once_when_cached_access_point_fails(tmp_path):
    config = make_config()
    cache = AccessPointCache(tmp_path / "cache.json")
    cache.save(config, "https://ap-old.exness.com")
    client = StubClient([
        TransportError("connection refused"),
        {"access_point": "https://ap-new.exness.com"},
        {"ok": 2},
    ])
    session = ExnessSession(client, config, cache)
    assert session.get_json("/v1/x") == {"ok": 2}
    assert session.access_point == "https://ap-new.exness.com"
    assert session.from_cache is False
    assert client.calls == [
        ("https://ap-old.exness.com", "GET", "/v1/x"),
        ("https://api.exness.com", "GET", "/v1/trading/access-point?account_id=123456"),
        ("https://ap-new.exness.com", "GET", "/v1/x"),
    ]
    assert cache.load(config) == "https://ap-new.exness.com"


def test_session_does_not_rediscover_when_access_point_was_fresh():
    client = StubClient([
        {"access_point": "https://ap-a.exness.com"},
        TransportError("connection refused"),
    ])
    session = ExnessSession(client, make_config())
    with pytest.raises(TransportError):
        session.get_json("/v1/x")
    assert len(client.calls) == 2
