"""Entry point: ``python -m smart_trader.live`` for isolated live-deployment operations."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from .config import LIVE_ENV_FILENAME, LiveProfile, load_live_profile
from .preflight import open_readonly_session, run_preflight, summarize_account
from .report import build_live_report
from .service import build_live_service
from .status import build_status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m smart_trader.live",
        description=(
            "SmartTrader isolated live-deployment profile: dedicated env/state paths, "
            "read-only preflight checks, staged risk caps, daily operations reports, and "
            "the live desk launcher. Live order entry requires DESK_TRADING_ENABLED=1 plus "
            "LIVE_TRADING_ACK=1 in the dedicated live env file."
        ),
    )
    parser.add_argument(
        "--env-file",
        help=f"path to the dedicated live env file (default: LIVE_ENV_FILE or ./.{LIVE_ENV_FILENAME})",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("status", help="print live profile isolation, safety, and observation status JSON")

    preflight = subparsers.add_parser(
        "preflight", help="run live readiness checks (local checks plus GET-only account checks)",
    )
    preflight.add_argument(
        "--offline", action="store_true",
        help="skip account API checks; run only local configuration/isolation/safety checks",
    )
    preflight.add_argument("--json", action="store_true", help="print the full preflight payload as JSON")

    report = subparsers.add_parser(
        "report", help="write the daily live-operations Markdown report under the isolated state directory",
    )
    report.add_argument(
        "--offline", action="store_true",
        help="do not fetch the read-only account snapshot; use local live state only",
    )
    report.add_argument("--json", action="store_true", help="print the full report payload as JSON")

    desk = subparsers.add_parser(
        "desk", help="start the live desk with isolated paths and stage-capped risk limits",
    )
    desk.add_argument("--host", help="listen host (default: DESK_HOST or 127.0.0.1)")
    desk.add_argument("--port", type=int, help="listen port (default: DESK_PORT or 8000)")
    return parser


def _resolve_env_file(args: argparse.Namespace) -> Path:
    raw = args.env_file or os.environ.get("LIVE_ENV_FILE") or str(Path.cwd() / LIVE_ENV_FILENAME)
    return Path(raw).expanduser().resolve()


def _print_preflight(result: dict) -> None:
    print(
        f"Live preflight: {'OK' if result['ok'] else 'FAILED'} "
        f"(env {result['env_file']}, state {result['state_dir']}, "
        f"stage {result['stage']['number']} {result['stage']['name']}, "
        f"account {result['account_id_masked']})"
    )
    for check in result.get("checks") or []:
        print(f"[{str(check.get('status')).upper():4}] {check.get('name')}: {check.get('detail')}")
    if result.get("account"):
        account = result["account"]
        print(
            f"account snapshot: equity={account.get('equity')} balance={account.get('balance')} "
            f"positions={account.get('position_count')} orders={account.get('order_count')}"
        )


def _cmd_preflight(profile: LiveProfile, args: argparse.Namespace) -> int:
    result = run_preflight(profile, check_account=not args.offline)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    else:
        _print_preflight(result)
    return 0 if result["ok"] else 2


def _cmd_report(profile: LiveProfile, args: argparse.Namespace) -> int:
    account_provider = None
    if not args.offline:
        session = open_readonly_session(profile)
        account_id = profile.config.account_id

        def account_provider() -> dict:
            details = session.get_json(f"/v1/configuration/accounts/{account_id}/account")
            snapshot = session.get_json(f"/v1/trading/accounts/{account_id}/snapshot")
            return summarize_account(details, snapshot)

    result = build_live_report(profile, account_provider=account_provider)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    else:
        print(result["content_md"].rstrip())
        print(f"\n[report saved: {result['path']}]")
        if result.get("account_error"):
            print(f"[account snapshot unavailable: {result['account_error']}]")
    return 0


def _cmd_desk(profile: LiveProfile, args: argparse.Namespace) -> int:
    import uvicorn

    from ..desk.app import create_app

    service = build_live_service(profile)
    host = args.host or service.settings.host
    port = args.port if args.port is not None else service.settings.port
    print(
        f"SmartTrader LIVE desk: http://{host}:{port} "
        f"(env {profile.live.env_file}, state {profile.live.state_dir}, "
        f"stage {profile.live.stage} {profile.live.stage_name}, "
        f"trading {'ARMED' if service.settings.trading_enabled else 'read-only'}, "
        f"risk caps stage {profile.live.stage})"
    )
    uvicorn.run(create_app(service), host=host, port=port, log_level="info")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_file = _resolve_env_file(args)
    try:
        profile = load_live_profile(env_file)
        if args.command == "status":
            print(json.dumps(build_status(profile), indent=2, ensure_ascii=False, default=str))
            return 0
        if args.command == "preflight":
            return _cmd_preflight(profile, args)
        if args.command == "report":
            return _cmd_report(profile, args)
        if args.command == "desk":
            return _cmd_desk(profile, args)
        raise ConfigError(f"unknown command: {args.command}")
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    except ApiError as error:
        print(f"API error: {format_api_error(error)}", file=sys.stderr)
        return 1
    except TransportError as error:
        print(f"Network error: {error}", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"Argument error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
