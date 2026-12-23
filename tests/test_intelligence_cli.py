from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from smart_trader.data.store import Store
from smart_trader.intelligence.__main__ import main
from smart_trader.research.data import Bar, cache_path, save_bars


@pytest.fixture(autouse=True)
def _clean_settings_environment(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("INTEL_", "DESK_", "RISK_", "RUNNER_")) or key == "ANTHROPIC_API_KEY":
            monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def _make_bars(start: datetime, end: datetime, step_hours: int) -> list[Bar]:
    bars: list[Bar] = []
    step = timedelta(hours=step_hours)
    when = start
    index = 0
    price = 1.0800
    while when < end:
        trend = 0.0006 if (index // 24) % 2 == 0 else -0.0004
        close = price + trend + 0.0012 * ((index % 9) - 4) / 4.0
        open_price = price
        high = max(open_price, close) + 0.0004
        low = min(open_price, close) - 0.0004
        bars.append(Bar(
            time=when, open=open_price, high=high, low=low, close=close,
            volume=100.0 + index % 17, bid_open=open_price - 0.0001,
            ask_open=open_price + 0.0001,
        ))
        price = close
        when += step
        index += 1
    return bars


def _write_env(path, tmp_path, extra: str = "") -> str:
    path.write_text(
        "\n".join([
            f"INTEL_DB_PATH={tmp_path / 'intel.sqlite'}",
            f"INTEL_REPORT_DIR={tmp_path / 'reports'}",
            f"INTEL_MODEL_DIR={tmp_path / 'models'}",
            "INTEL_TIMEFRAME=H1",
            "INTEL_LLM_ENABLED=0",
            f"DESK_DB_PATH={tmp_path / 'desk.sqlite'}",
            "DESK_WATCHLIST=EURUSD",
            "DESK_TRADING_ENABLED=0",
            f"RISK_KILL_SWITCH_FILE={tmp_path / 'kill_switch.json'}",
            f"RUNNER_DB_PATH={tmp_path / 'runner.sqlite'}",
            extra,
        ]) + "\n",
        encoding="utf-8",
    )
    return str(path)


def test_status_brief_review_and_models_offline(tmp_path, capsys):
    env_path = _write_env(tmp_path / ".env", tmp_path)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(hours=120)
    bars = _make_bars(start, now, step_hours=1)
    store = Store(tmp_path / "desk.sqlite")
    store.upsert_candles("EURUSD", "H1", [
        {"ts": int(bar.time.timestamp()), "open": bar.open, "high": bar.high,
         "low": bar.low, "close": bar.close, "volume": bar.volume}
        for bar in bars
    ])

    assert main(["--env-file", env_path, "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["enabled"] is True
    assert status["advisory_only"] is True
    assert status["llm"]["enabled"] is False
    assert status["reports"]["total"] == 0
    assert status["models"] == []

    assert main(["--env-file", env_path, "models"]) == 0
    assert json.loads(capsys.readouterr().out) == []

    assert main(["--env-file", env_path, "brief", "--no-llm"]) == 0
    output = capsys.readouterr().out
    assert "# SmartTrader Daily Brief" in output
    assert "EURUSD" in output
    assert "Advisory only." in output
    assert "[report saved:" in output
    reports = list((tmp_path / "reports").glob("*_daily_brief.md"))
    assert len(reports) == 1

    assert main(["--env-file", env_path, "brief", "--no-llm", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "daily_brief"
    assert payload["mode"] == "deterministic"
    assert payload["context"]["markets"][0]["instrument"] == "EURUSD"

    assert main(["--env-file", env_path, "review", "--limit", "10", "--no-llm"]) == 0
    review_out = capsys.readouterr().out
    assert "# SmartTrader Trade Review" in review_out
    assert "[report saved:" in review_out
    assert len(list((tmp_path / "reports").glob("*_trade_review.md"))) == 1

    assert main(["--env-file", env_path, "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["reports"]["total"] == 3
    assert status["reports"]["daily_brief"] == 2
    assert status["reports"]["trade_review"] == 1


def test_disabled_and_missing_explicit_llm_report_errors(tmp_path, capsys):
    env_path = _write_env(tmp_path / "disabled.env", tmp_path, extra="INTEL_ENABLED=0")
    assert main(["--env-file", env_path, "brief", "--no-llm"]) == 2
    err = capsys.readouterr().err
    assert "Configuration error:" in err and "INTEL_ENABLED" in err

    env_path = _write_env(tmp_path / "enabled.env", tmp_path)
    assert main(["--env-file", env_path, "brief", "--json"]) == 0
    capsys.readouterr()
    assert main(["--env-file", env_path, "brief", "--timeframe", "M7"]) == 2
    assert "timeframe" in capsys.readouterr().err


def test_train_promotes_model_and_writes_reports(tmp_path, capsys):
    env_path = _write_env(tmp_path / ".env", tmp_path)
    cache_dir = tmp_path / "cache"
    bars = _make_bars(
        datetime(2022, 12, 1, tzinfo=timezone.utc),
        datetime(2023, 6, 1, tzinfo=timezone.utc),
        step_hours=4,
    )
    save_bars(cache_path(cache_dir, "EURUSD", "H4"), bars)
    output_dir = tmp_path / "out"
    model_dir = tmp_path / "models"
    args = [
        "--env-file", env_path, "train", "--no-fetch",
        "--cache-dir", str(cache_dir), "--instruments", "EURUSD", "--timeframe", "H4",
        "--start", "2022-12-01T00:00:00Z", "--end", "2023-06-01T00:00:00Z",
        "--train-end", "2023-03-01T00:00:00Z", "--val-end", "2023-04-15T00:00:00Z",
        "--output-dir", str(output_dir), "--model-dir", str(model_dir),
        "--epochs", "3", "--batch-size", "64", "--min-trades", "0",
        "--min-val-sharpe", "-1e9", "--min-test-sharpe", "-1e9",
        "--min-val-return", "-1", "--min-test-return", "-1",
    ]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "EURUSD: promoted" in out
    report = (output_dir / "ml_report.md").read_text(encoding="utf-8")
    assert "EURUSD" in report and "Promoted" in report
    with (output_dir / "ml_summary.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["instrument"] == "EURUSD"
    assert rows[0]["promoted"] == "True"
    model_path = model_dir / "EURUSD_H4_h1.json"
    assert model_path.exists()
    saved = json.loads(model_path.read_text(encoding="utf-8"))
    assert saved["schema"] == "smart-trader-logistic-v1"
    assert saved["instrument"] == "EURUSD" and saved["timeframe"] == "H4"
    assert saved["promotion"]["threshold"] == float(saved["confidence_threshold"])

    assert main(["--env-file", env_path, "models"]) == 0
    models = json.loads(capsys.readouterr().out)
    assert len(models) == 1
    assert models[0]["instrument"] == "EURUSD"
    assert models[0]["timeframe"] == "H4"
    assert models[0]["confidence_threshold"] == saved["confidence_threshold"]

    no_promote_dir = tmp_path / "model_registry_2"
    args_no_promote = list(args) + ["--no-promote"]
    args_no_promote[args_no_promote.index("--model-dir") + 1] = str(no_promote_dir)
    assert main(args_no_promote) == 0
    out = capsys.readouterr().out
    assert "accepted (not promoted)" in out
    assert list(no_promote_dir.glob("*.json")) == []


def test_walk_forward_cli_writes_reports_and_validates_range(tmp_path, capsys):
    env_path = _write_env(tmp_path / ".env", tmp_path)
    cache_dir = tmp_path / "cache"
    bars = _make_bars(
        datetime(2022, 12, 1, tzinfo=timezone.utc),
        datetime(2023, 7, 1, tzinfo=timezone.utc),
        step_hours=4,
    )
    save_bars(cache_path(cache_dir, "EURUSD", "H4"), bars)
    output_dir = tmp_path / "walk"
    result = main([
        "--env-file", env_path, "walk-forward", "--no-fetch",
        "--cache-dir", str(cache_dir), "--instruments", "EURUSD", "--timeframe", "H4",
        "--start", "2022-12-01T00:00:00Z", "--end", "2023-07-01T00:00:00Z",
        "--train-months", "1", "--validation-months", "1", "--test-months", "1",
        "--step-months", "1", "--output-dir", str(output_dir),
        "--epochs", "2", "--batch-size", "64", "--min-trades", "0",
        "--min-val-sharpe", "-1e9", "--min-test-sharpe", "-1e9",
        "--min-val-return", "-1", "--min-test-return", "-1",
    ])
    assert result == 0
    out = capsys.readouterr().out
    assert "EURUSD: folds=5" in out
    report = (output_dir / "ml_walk_forward_report.md").read_text(encoding="utf-8")
    assert "# SmartTrader ML Walk-Forward Report" in report
    assert "## Per-instrument summary" in report
    assert "| EURUSD | 1 |" in report
    with (output_dir / "ml_walk_forward.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 5
    assert {row["fold"] for row in rows} == {"1", "2", "3", "4", "5"}

    assert main([
        "--env-file", env_path, "walk-forward", "--no-fetch",
        "--cache-dir", str(cache_dir), "--instruments", "EURUSD", "--timeframe", "H4",
        "--start", "2022-12-01T00:00:00Z", "--end", "2023-01-15T00:00:00Z",
        "--train-months", "1", "--validation-months", "1", "--test-months", "1",
        "--output-dir", str(output_dir),
    ]) == 2
    assert "no complete rolling folds" in capsys.readouterr().err


def test_train_missing_cache_and_bad_thresholds(tmp_path, capsys):
    env_path = _write_env(tmp_path / ".env", tmp_path)
    base = [
        "--env-file", env_path, "train", "--no-fetch",
        "--cache-dir", str(tmp_path / "missing"), "--instruments", "EURUSD",
    ]
    assert main(base) == 2
    assert "not found in cache" in capsys.readouterr().err

    cache_dir = tmp_path / "cache"
    bars = _make_bars(
        datetime(2022, 12, 1, tzinfo=timezone.utc),
        datetime(2023, 2, 1, tzinfo=timezone.utc),
        step_hours=4,
    )
    save_bars(cache_path(cache_dir, "EURUSD", "H4"), bars)
    assert main([
        "--env-file", env_path, "train", "--no-fetch",
        "--cache-dir", str(cache_dir), "--instruments", "EURUSD", "--timeframe", "H4",
        "--confidence-thresholds", "1.5",
        "--start", "2022-12-01T00:00:00Z", "--end", "2023-02-01T00:00:00Z",
        "--train-end", "2022-12-20T00:00:00Z", "--val-end", "2023-01-10T00:00:00Z",
        "--output-dir", str(tmp_path / "out"),
    ]) == 2
    assert "confidence threshold" in capsys.readouterr().err
