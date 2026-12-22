"""Entry point: ``python -m smart_trader.runner`` runs and inspects the strategy runner."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from ..desk.config import load_desk_settings
from ..desk.service import DeskService
from ..exness.config import load_config
from ..exness.errors import ConfigError
from .config import load_runner_settings
from .runner import RunnerThread


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m smart_trader.runner",
        description=(
            "SmartTrader strategy runner: evaluate closed-bar signals, size positions, apply risk gates "
            "and execute on the local paper broker (default), in signal-only dry-run mode, or on the "
            "Exness demo account when RUNNER_MODE=demo and RUNNER_ENABLED=1"
        ),
    )
    parser.add_argument("--env-file", help="path to the .env file (default: ./.env)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    once = subparsers.add_parser("once", help="start feeds, wait for quotes, evaluate one pass and exit")
    once.add_argument("--wait-quotes", type=float, default=10.0,
                      help="seconds to wait for quotes of configured symbols before running (default 10)")

    subparsers.add_parser("loop", help="start feeds and evaluate the runner loop until interrupted")
    subparsers.add_parser("report", help="write the forward-test report and print it")
    subparsers.add_parser("status", help="print runner status as JSON")
    reset = subparsers.add_parser("reset", help="clear local paper account and runner state")
    reset.add_argument("--yes", action="store_true", help="confirm the reset")
    return parser


def _build_service(env_file: Path) -> tuple[DeskService, object]:
    config = load_config(env_file, None)
    desk_settings = load_desk_settings(env_file, base_dir=env_file.parent)
    runner_settings = load_runner_settings(env_file, base_dir=env_file.parent)
    service = DeskService(config, desk_settings, runner_settings=runner_settings)
    return service, runner_settings


def _wait_for_quotes(service: DeskService, symbols: set[str], timeout: float) -> bool:
    if not symbols or timeout <= 0:
        return not symbols
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        quotes = service.quotes_snapshot().get("quotes") or {}
        if symbols.issubset(quotes):
            return True
        time.sleep(0.5)
    return False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_file = Path(args.env_file).expanduser().resolve() if args.env_file else (Path.cwd() / ".env").resolve()
    try:
        service, runner_settings = _build_service(env_file)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "status":
        payload = service.runner_status()
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
        return 0

    if args.command == "report":
        result = service.runner_report()
        print(f"Report written to {result['path']}")
        print(result["markdown"])
        return 0

    if args.command == "reset":
        if not args.yes:
            print("Refusing to reset without --yes. This clears local paper/runner state only; "
                  "it does not close real or demo positions.", file=sys.stderr)
            return 2
        payload = service.runner_reset()
        print(json.dumps({"reset": True, "mode": payload.get("mode"), "paper": payload.get("paper")},
                         indent=2, ensure_ascii=False, default=str))
        return 0

    symbols = {spec.symbol for spec in runner_settings.strategies}
    if runner_settings.mode == "demo" and not runner_settings.enabled:
        print("Configuration error: Runner demo mode requires RUNNER_ENABLED=1", file=sys.stderr)
        return 2
    try:
        service.start(auto_runner=False)
    except Exception as error:  # noqa: BLE001 - report startup failures clearly
        print(f"Failed to start market-data feeds: {error}", file=sys.stderr)
        return 1
    try:
        if args.command == "once":
            if not _wait_for_quotes(service, symbols, args.wait_quotes):
                print("Warning: not all strategy symbols had quotes before the run.", file=sys.stderr)
            try:
                summary = service.runner_run()
            except ConfigError as error:
                print(f"Runner error: {error}", file=sys.stderr)
                return 2
            print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
            return 0
        thread = RunnerThread(service.runner, runner_settings.interval_s)
        thread.start()
        print(f"Strategy runner loop started (mode={runner_settings.mode}, "
              f"interval={runner_settings.interval_s:g}s, strategies={len(runner_settings.strategies)}). "
              "Press Ctrl+C to stop.")
        try:
            while thread.is_alive():
                thread.join(timeout=0.5)
        except KeyboardInterrupt:
            print("Stopping strategy runner...")
        finally:
            thread.stop()
        return 0
    finally:
        service.stop()


if __name__ == "__main__":
    raise SystemExit(main())
