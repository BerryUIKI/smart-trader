import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.intelligence.config import DEFAULT_LLM_MODEL, load_intelligence_settings

ENV_NAMES = (
    "INTEL_ENABLED", "INTEL_DB_PATH", "INTEL_REPORT_DIR", "INTEL_MODEL_DIR",
    "INTEL_LOOKBACK_BARS", "INTEL_TIMEFRAME", "INTEL_LLM_ENABLED", "INTEL_LLM_MODEL",
    "INTEL_LLM_API_KEY", "INTEL_LLM_MAX_TOKENS", "INTEL_LLM_EFFORT",
    "ANTHROPIC_API_KEY",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_intelligence_settings_defaults(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    settings = load_intelligence_settings(env_file)
    assert settings.enabled is True
    assert settings.db_path == tmp_path / "data" / "intelligence.sqlite"
    assert settings.report_dir == tmp_path / "data" / "intel_reports"
    assert settings.model_dir == tmp_path / "data" / "models"
    assert settings.lookback_bars == 120
    assert settings.market_timeframe == "H1"
    assert settings.llm_enabled is False
    assert settings.llm_model == DEFAULT_LLM_MODEL == "claude-opus-5-6"
    assert settings.llm_api_key is None
    assert settings.llm_max_tokens == 4096
    assert settings.llm_effort == "medium"
    assert "secret" not in repr(settings)


def test_intelligence_settings_file_and_env_overrides(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "INTEL_ENABLED=off\n"
        "INTEL_DB_PATH=custom/intel.db\n"
        "INTEL_REPORT_DIR=reports/intel\n"
        "INTEL_MODEL_DIR=reports/models\n"
        "INTEL_LOOKBACK_BARS=240\n"
        "INTEL_TIMEFRAME=h4\n"
        "INTEL_LLM_ENABLED=yes\n"
        "INTEL_LLM_MODEL=claude-sonnet-5-6\n"
        "INTEL_LLM_API_KEY=file-secret\n"
        "INTEL_LLM_MAX_TOKENS=2048\n"
        "INTEL_LLM_EFFORT=high\n",
        encoding="utf-8",
    )
    settings = load_intelligence_settings(env_file)
    assert settings.enabled is False
    assert settings.db_path == tmp_path / "custom" / "intel.db"
    assert settings.report_dir == tmp_path / "reports" / "intel"
    assert settings.model_dir == tmp_path / "reports" / "models"
    assert settings.lookback_bars == 240
    assert settings.market_timeframe == "H4"
    assert settings.llm_enabled is True
    assert settings.llm_model == "claude-sonnet-5-6"
    assert settings.llm_api_key == "file-secret"
    assert settings.llm_max_tokens == 2048
    assert settings.llm_effort == "high"
    assert "file-secret" not in repr(settings)

    monkeypatch.setenv("INTEL_ENABLED", "1")
    monkeypatch.setenv("INTEL_DB_PATH", str(tmp_path / "absolute" / "intel.db"))
    monkeypatch.setenv("INTEL_LLM_EFFORT", "xhigh")
    overridden = load_intelligence_settings(env_file)
    assert overridden.enabled is True
    assert overridden.db_path == tmp_path / "absolute" / "intel.db"
    assert overridden.llm_effort == "xhigh"


def test_anthropic_key_fallback_is_used_without_logging(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("ANTHROPIC_API_KEY=env-secret\n", encoding="utf-8")
    settings = load_intelligence_settings(env_file)
    assert settings.llm_api_key == "env-secret"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "process-secret")
    monkeypatch.setenv("INTEL_LLM_API_KEY", "intel-secret")
    settings = load_intelligence_settings(env_file)
    assert settings.llm_api_key == "intel-secret"
    assert "intel-secret" not in repr(settings)
    assert "process-secret" not in repr(settings)


@pytest.mark.parametrize("text, expected", [
    ("INTEL_ENABLED=maybe\n", "INTEL_ENABLED"),
    ("INTEL_LOOKBACK_BARS=10\n", "INTEL_LOOKBACK_BARS"),
    ("INTEL_LOOKBACK_BARS=9999\n", "INTEL_LOOKBACK_BARS"),
    ("INTEL_TIMEFRAME=M7\n", "INTEL_TIMEFRAME"),
    ("INTEL_LLM_ENABLED=maybe\n", "INTEL_LLM_ENABLED"),
    ("INTEL_LLM_EFFORT=turbo\n", "INTEL_LLM_EFFORT"),
    ("INTEL_LLM_MODEL=bad model!\n", "INTEL_LLM_MODEL"),
    ("INTEL_LLM_MAX_TOKENS=10\n", "INTEL_LLM_MAX_TOKENS"),
    ("INTEL_LLM_MAX_TOKENS=99999\n", "INTEL_LLM_MAX_TOKENS"),
])
def test_intelligence_settings_invalid_values(tmp_path, text, expected):
    env_file = tmp_path / ".env"
    env_file.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=expected):
        load_intelligence_settings(env_file)
