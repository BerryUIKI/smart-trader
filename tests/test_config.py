import argparse

import pytest

from smart_trader.exness.config import load_config, load_env_file, normalize_base_url
from smart_trader.exness.errors import ConfigError
from smart_trader.exness.signing import TEST_VECTOR

ENV_NAMES = [
    "EXN_API_KEY", "EXN_PRIVATE_KEY", "EXN_PRIVATE_KEY_FILE", "EXN_ACCOUNT_ID",
    "EXN_DISCOVERY_BASE_URL", "EXN_INSTRUMENT", "EXN_TIMEFRAME", "EXN_CANDLES_COUNT", "EXN_TICKS_SECONDS",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def write_env(tmp_path, **values):
    path = tmp_path / ".env"
    path.write_text("\n".join(f"{key}={value}" for key, value in values.items()) + "\n", encoding="utf-8")
    return path


def base_values(**overrides):
    values = {
        "EXN_API_KEY": "exnsk-test",
        "EXN_PRIVATE_KEY": TEST_VECTOR["private_key_hex"],
        "EXN_ACCOUNT_ID": "123456",
        "EXN_DISCOVERY_BASE_URL": "https://api.exness.com",
    }
    values.update(overrides)
    return values


def test_load_env_file_parsing(tmp_path):
    path = tmp_path / ".env"
    path.write_text(
        "﻿# comment\n"
        "EXN_API_KEY=abc\n"
        "export EXN_ACCOUNT_ID = 42\n"
        'QUOTED="line1\\nline2"\n'
        "SINGLE='x'\n"
        "NO_EQUALS_LINE\n"
        "\n",
        encoding="utf-8",
    )
    values = load_env_file(path)
    assert values["EXN_API_KEY"] == "abc"
    assert values["EXN_ACCOUNT_ID"] == "42"
    assert values["QUOTED"] == "line1\nline2"
    assert values["SINGLE"] == "x"
    assert "NO_EQUALS_LINE" not in values


def test_load_env_file_missing_returns_empty(tmp_path):
    assert load_env_file(tmp_path / "missing.env") == {}


@pytest.mark.parametrize("value, expected", [
    ("https://api.exness.com", "https://api.exness.com"),
    ("https://api.exness.com/", "https://api.exness.com"),
    (" http://localhost:8080/ ", "http://localhost:8080"),
    ("http://127.0.0.1:9000", "http://127.0.0.1:9000"),
])
def test_normalize_base_url_valid(value, expected):
    assert normalize_base_url(value, "X") == expected


@pytest.mark.parametrize("value", [
    "http://api.exness.com",
    "https://api.exness.com/v1",
    "https://api.exness.com?x=1",
    "https://user:pass@api.exness.com",
    "ftp://api.exness.com",
    "api.exness.com",
    "",
])
def test_normalize_base_url_invalid(value):
    with pytest.raises(ConfigError):
        normalize_base_url(value, "X")


def test_load_config_from_file_and_defaults(tmp_path):
    env_path = write_env(tmp_path, **base_values())
    config = load_config(env_path, None)
    assert config.api_key == "exnsk-test"
    assert config.account_id == "123456"
    assert config.discovery_base_url == "https://api.exness.com"
    assert config.instrument == "EURUSD"
    assert config.timeframe == "M15"
    assert config.candle_count == 20
    assert config.ticks_seconds == 10.0
    assert config.env_file == env_path
    assert config.private_key is not None


def test_load_config_repr_hides_secrets(tmp_path):
    env_path = write_env(tmp_path, **base_values())
    text = repr(load_config(env_path, None))
    assert "exnsk-test" not in text
    assert TEST_VECTOR["private_key_hex"] not in text


def test_load_config_args_and_env_override(tmp_path, monkeypatch):
    env_path = write_env(tmp_path, **base_values(
        EXN_INSTRUMENT="GBPUSD", EXN_TIMEFRAME="H1", EXN_CANDLES_COUNT="7", EXN_TICKS_SECONDS="2.5",
    ))
    args = argparse.Namespace(instrument="xauusd", timeframe=None, candles=5, ticks_seconds=None)
    config = load_config(env_path, args)
    assert config.instrument == "XAUUSD"
    assert config.timeframe == "H1"
    assert config.candle_count == 5
    assert config.ticks_seconds == 2.5

    monkeypatch.setenv("EXN_API_KEY", "from-env")
    assert load_config(env_path, None).api_key == "from-env"


def test_load_config_private_key_file_relative_to_env(tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "private.pem").write_text(TEST_VECTOR["private_key_pem"], encoding="utf-8")
    values = base_values()
    values.pop("EXN_PRIVATE_KEY")
    values["EXN_PRIVATE_KEY_FILE"] = "keys/private.pem"
    env_path = write_env(tmp_path, **values)
    config = load_config(env_path, None)
    assert config.private_key is not None


def test_load_config_missing_fields(tmp_path):
    env_path = write_env(tmp_path, EXN_API_KEY="", EXN_DISCOVERY_BASE_URL="https://api.exness.com")
    with pytest.raises(ConfigError) as excinfo:
        load_config(env_path, None)
    message = str(excinfo.value)
    assert "EXN_API_KEY" in message
    assert "EXN_ACCOUNT_ID" in message
    assert "EXN_PRIVATE_KEY" in message


@pytest.mark.parametrize("overrides", [
    {"EXN_ACCOUNT_ID": "0"},
    {"EXN_ACCOUNT_ID": "abc"},
    {"EXN_ACCOUNT_ID": str(2**64)},
    {"EXN_INSTRUMENT": "eur usd"},
    {"EXN_TIMEFRAME": "M7"},
    {"EXN_CANDLES_COUNT": "0"},
    {"EXN_CANDLES_COUNT": "abc"},
    {"EXN_TICKS_SECONDS": "0"},
])
def test_load_config_rejects_invalid(tmp_path, overrides):
    env_path = write_env(tmp_path, **base_values(**overrides))
    with pytest.raises(ConfigError):
        load_config(env_path, None)
