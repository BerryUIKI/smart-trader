import json

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.runner import __main__ as runner_cli
from smart_trader.runner.config import RunnerSettings


class FakeService:
    def __init__(self):
        self.calls = []
        self.started = False
        self.stopped = False

    def start(self, *, auto_runner=True):
        self.started = True
        self.calls.append(("start", auto_runner))

    def stop(self):
        self.stopped = True
        self.calls.append(("stop",))

    def quotes_snapshot(self):
        return {"quotes": {"EURUSD": {"bid": 1.1, "ask": 1.1002}}}

    def runner_status(self):
        self.calls.append(("runner_status",))
        return {"mode": "paper", "enabled": False, "strategies": []}

    def runner_run(self):
        self.calls.append(("runner_run",))
        return {"mode": "paper", "evaluated": 1, "actions": [], "closed": [], "errors": []}

    def runner_report(self):
        self.calls.append(("runner_report",))
        return {"path": "report.md", "markdown": "# Report"}

    def runner_reset(self):
        self.calls.append(("runner_reset",))
        return {"mode": "paper", "paper": {"stats": {"trades": 0}}}


@pytest.fixture
def fake_cli(monkeypatch):
    service = FakeService()
    settings = RunnerSettings(interval_s=0.01, strategies=())
    monkeypatch.setattr(runner_cli, "_build_service", lambda env_file: (service, settings))
    return service


def test_cli_status_and_report(fake_cli, capsys):
    assert runner_cli.main(["status"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "paper"
    assert fake_cli.calls == [("runner_status",)]

    assert runner_cli.main(["report"]) == 0
    output = capsys.readouterr().out
    assert "Report written to report.md" in output
    assert "# Report" in output
    assert fake_cli.calls[-1] == ("runner_report",)


def test_cli_reset_requires_confirmation(fake_cli, capsys):
    assert runner_cli.main(["reset"]) == 2
    assert "Refusing to reset without --yes" in capsys.readouterr().err
    assert ("runner_reset",) not in fake_cli.calls

    assert runner_cli.main(["reset", "--yes"]) == 0
    assert json.loads(capsys.readouterr().out)["reset"] is True
    assert fake_cli.calls[-1] == ("runner_reset",)


def test_cli_once_starts_feeds_runs_and_stops(fake_cli, capsys):
    assert runner_cli.main(["once", "--wait-quotes", "0"]) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["evaluated"] == 1
    assert ("start", False) in fake_cli.calls
    assert fake_cli.started and fake_cli.stopped
    assert ("runner_run",) in fake_cli.calls


def test_cli_configuration_error(monkeypatch, capsys):
    def fail(env_file):
        raise ConfigError("RUNNER_MODE must be one of paper, demo, signal")

    monkeypatch.setattr(runner_cli, "_build_service", fail)
    assert runner_cli.main(["status"]) == 2
    assert "Configuration error" in capsys.readouterr().err


def test_cli_requires_subcommand():
    with pytest.raises(SystemExit) as excinfo:
        runner_cli.main([])
    assert excinfo.value.code == 2


def test_cli_demo_mode_requires_enabled(monkeypatch, capsys):
    service = FakeService()
    settings = RunnerSettings(enabled=False, mode="demo", interval_s=0.01, strategies=())
    monkeypatch.setattr(runner_cli, "_build_service", lambda env_file: (service, settings))
    assert runner_cli.main(["once", "--wait-quotes", "0"]) == 2
    assert "RUNNER_ENABLED=1" in capsys.readouterr().err
    assert service.calls == []
    assert not service.started
