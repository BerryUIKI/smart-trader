import json
from pathlib import Path

import pytest

from smart_trader.exness.config import Config
from smart_trader.exness.discovery import AccessPointCache, resolve_access_point
from smart_trader.exness.errors import ApiError
from smart_trader.exness.signing import TEST_VECTOR, load_signing_key


class StubClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def request_json(self, base_url, method, path_with_query, body=None, idempotency_key=""):
        self.calls.append((base_url, method, path_with_query))
        return self._responses.pop(0)


def make_config(account_id="123456", discovery_base_url="https://api.exness.com"):
    return Config(
        api_key="k",
        private_key=load_signing_key(TEST_VECTOR["private_key_hex"]),
        account_id=account_id,
        discovery_base_url=discovery_base_url,
        env_file=Path(".env"),
    )


def test_resolve_discovers_and_caches(tmp_path):
    cache = AccessPointCache(tmp_path / ".cache" / "access_point.json")
    client = StubClient([{"access_point": "https://ap-abc.exness.com/"}])
    access_point, from_cache = resolve_access_point(client, make_config(), cache=cache)
    assert access_point == "https://ap-abc.exness.com"
    assert from_cache is False
    assert client.calls == [("https://api.exness.com", "GET", "/v1/trading/access-point?account_id=123456")]
    assert cache.load(make_config()) == "https://ap-abc.exness.com"

    client2 = StubClient([])
    access_point2, from_cache2 = resolve_access_point(client2, make_config(), cache=cache)
    assert access_point2 == "https://ap-abc.exness.com"
    assert from_cache2 is True
    assert client2.calls == []


def test_resolve_refresh_bypasses_cache(tmp_path):
    cache = AccessPointCache(tmp_path / "cache.json")
    cache.save(make_config(), "https://ap-old.exness.com")
    client = StubClient([{"access_point": "https://ap-new.exness.com"}])
    access_point, from_cache = resolve_access_point(client, make_config(), cache=cache, refresh=True)
    assert access_point == "https://ap-new.exness.com"
    assert from_cache is False
    assert len(client.calls) == 1
    assert cache.load(make_config()) == "https://ap-new.exness.com"


def test_cache_key_is_per_account_and_discovery_host(tmp_path):
    cache = AccessPointCache(tmp_path / "cache.json")
    cache.save(make_config(account_id="111"), "https://ap-111.exness.com")
    assert cache.load(make_config(account_id="111")) == "https://ap-111.exness.com"
    assert cache.load(make_config(account_id="222")) is None
    assert cache.load(make_config(account_id="111", discovery_base_url="https://other.example")) is None


def test_cache_corrupt_or_invalid_is_ignored(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text("{not json", encoding="utf-8")
    cache = AccessPointCache(path)
    assert cache.load(make_config()) is None
    client = StubClient([{"access_point": "https://ap-fresh.exness.com"}])
    access_point, from_cache = resolve_access_point(client, make_config(), cache=cache)
    assert access_point == "https://ap-fresh.exness.com" and from_cache is False

    path.write_text(json.dumps({
        "https://api.exness.com|123456": {"access_point": "http://evil.example"},
    }), encoding="utf-8")
    assert cache.load(make_config()) == "http://evil.example"
    client2 = StubClient([{"access_point": "https://ap-fresh.exness.com"}])
    access_point, from_cache = resolve_access_point(client2, make_config(), cache=cache)
    assert access_point == "https://ap-fresh.exness.com" and from_cache is False


def test_missing_access_point_raises_api_error(tmp_path):
    client = StubClient([{}])
    with pytest.raises(ApiError) as excinfo:
        resolve_access_point(client, make_config(), cache=AccessPointCache(tmp_path / "c.json"))
    assert "access_point" in (excinfo.value.message or "")


def test_cache_write_failure_is_ignored(tmp_path):
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x", encoding="utf-8")
    cache = AccessPointCache(blocker / "cache.json")
    client = StubClient([{"access_point": "https://ap-x.exness.com"}])
    access_point, from_cache = resolve_access_point(client, make_config(), cache=cache)
    assert access_point == "https://ap-x.exness.com" and from_cache is False
    assert cache.load(make_config()) is None
