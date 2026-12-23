from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from smart_trader.exness.signing import TEST_VECTOR
from smart_trader.live.__main__ import build_parser, main


@pytest.fixture(autouse=True)
def _clean_live_environment(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("EXN_", "DESK_", "RISK_", "RUNNER_", "INTEL_", "LIVE_")):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def write_live_env(path: Path, **overrides) -> Path:
    values = {
        "EXN_API_KEY": "test-api-key",
        "EXN_PRIVATE_KEY": TEST_VECTOR["private_key_hex"],
        "EXN_ACCOUNT_ID": "123456789",
        "EXN_DISCOVERY_BASE_URL": "https://api.exness.com",
        "LIVE_STATE_DIR": "data/live",
    }
    values.update(overrides)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    return path


REAL_DETAILS = {
    "account_id": "123456789",
    "account_type": "Raw Spread",
    "is_demo": False,
    "settings": {
        "currency": "USD", "leverage": "200", "trade_mode": "enabled",
        "account_status": "active",
    },
}
SNAPSHOT = {
    "account_state": {"balance": "1000", "equity": "1010", "used_margin": "50"},
    "positions": [], "orders": [],
}


class FakeSession:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def connect(self, refresh=False):
        self.calls.append(("CONNECT",))
        return "https://ap.example"

    def get_json(self, path):
        self.calls.append(("GET", path))
        if self.error is not None:
            raise self.error
        if path.endswith("/account"):
            return REAL_DETAILS
        if path.endswith("/snapshot"):
            return SNAPSHOT
        raise AssertionError(path)


def test_status_json_and_default_live_env_file(tmp_path, capsys, monkeypatch):
    env_path = write_live_env(
        tmp_path / ".env.real", LIVE_STAGE="2", DESK_TRADING_ENABLED="0",
    )
    assert main(["--env-file", str(env_path), "status"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["profile"] == "live"
    assert payload["stage"]["number"] == 2 and payload["stage"]["name"] == "standard"
    assert payload["trading"]["read_only"] is True
    assert payload["trading"]["effective_enabled"] is False
    assert payload["risk"]["effective"]["max_positions"] == 2
    assert payload["risk"]["configured"]["max_positions"] == 5
    assert Path(payload["isolated_paths"]["desk_db"]) == (
        tmp_path / "data" / "live" / "desk.sqlite"
    ).resolve()
    assert payload["observation"]["stage"]["name"] == "standard"
    assert payload["runner"]["live_execution"] is False

    monkeypatch.setenv("LIVE_ENV_FILE", str(env_path))
    assert main(["status"]) == 0
    assert json.loads(capsys.readouterr().out)["stage"]["number"] == 2

    # Unknown path is reported as a configuration error rather than a traceback.
    assert main(["--env-file", str(tmp_path / "missing.env"), "status"]) == 2
    assert "Configuration error" in capsys.readouterr().err


def test_preflight_offline_human_and_json_outputs(tmp_path, capsys):
    env_path = write_live_env(
        tmp_path / "ok" / ".env.real",
        DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1",
    )
    assert main(["--env-file", str(env_path), "preflight", "--offline", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["account"] is None
    checks = {item["name"]: item for item in payload["checks"]}
    assert checks["trading_gate"]["status"] == "pass"
    assert checks["risk_limits"]["status"] == "warn"
    assert "account_connection" not in checks

    assert main(["--env-file", str(env_path), "preflight", "--offline"]) == 0
    out = capsys.readouterr().out
    assert "Live preflight: OK" in out
    assert "[PASS] env_file:" in out
    assert "[WARN] risk_limits:" in out

    unsafe_env = write_live_env(tmp_path / "bad" / ".env.real", RISK_ENABLED="0")
    assert main(["--env-file", str(unsafe_env), "preflight", "--offline"]) == 2
    out = capsys.readouterr().out
    assert "Live preflight: FAILED" in out
    assert "[FAIL] risk_gates:" in out


def test_preflight_online_uses_get_only_fake_session(tmp_path, capsys, monkeypatch):
    env_path = write_live_env(tmp_path / ".env.real")
    fake = FakeSession()
    monkeypatch.setattr(
        "smart_trader.live.preflight.open_readonly_session", lambda profile: fake,
    )
    assert main(["--env-file", str(env_path), "preflight", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["account"]["account_id_masked"] == "*****6789"
    assert payload["account"]["equity"] == "1010"
    assert fake.calls == [
        ("CONNECT",),
        ("GET", "/v1/configuration/accounts/123456789/account"),
        ("GET", "/v1/trading/accounts/123456789/snapshot"),
    ]


def test_report_offline_and_online_json(tmp_path, capsys, monkeypatch):
    env_path = write_live_env(tmp_path / "offline" / ".env.real")
    assert main(["--env-file", str(env_path), "report", "--offline"]) == 0
    out = capsys.readouterr().out
    assert "# SmartTrader Live Daily Report" in out
    assert "[report saved:" in out
    report_files = list((Path(env_path).parent / "data" / "live" / "reports").glob("live_*.md"))
    assert len(report_files) == 1

    assert main(["--env-file", str(env_path), "report", "--offline", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "live_daily_report"
    assert payload["account"] is None and payload["account_error"] is None
    assert Path(payload["path"]).exists()

    fake = FakeSession()
    monkeypatch.setattr(
        "smart_trader.live.__main__.open_readonly_session", lambda profile: fake,
    )
    assert main(["--env-file", str(env_path), "report", "--json"]) == 0
    online = json.loads(capsys.readouterr().out)
    assert online["account"]["account_id_masked"] == "*****6789"
    assert online["account_error"] is None
    assert "*****6789" in online["content_md"]
    assert "123456789" not in online["content_md"]
    assert fake.calls == [
        ("GET", "/v1/configuration/accounts/123456789/account"),
        ("GET", "/v1/trading/accounts/123456789/snapshot"),
    ]

    failing = FakeSession(error=RuntimeError("network down"))
    monkeypatch.setattr(
        "smart_trader.live.__main__.open_readonly_session", lambda profile: failing,
    )
    assert main(["--env-file", str(env_path), "report", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["account"] is None
    assert "RuntimeError: network down" in payload["account_error"]


def test_desk_parser_options():
    args = build_parser().parse_args(["desk", "--port", "8124", "--host", "127.0.0.1"])
    assert args.command == "desk"
    assert args.port == 8124 and args.host == "127.0.0.1"
