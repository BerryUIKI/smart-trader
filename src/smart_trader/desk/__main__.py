"""Entry point: ``python -m smart_trader.desk`` starts the trading terminal."""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

import uvicorn

from ..exness.config import load_config
from ..exness.errors import ConfigError
from .app import create_app
from .config import load_desk_settings
from .service import DeskService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m smart_trader.desk",
        description=(
            "SmartTrader desk: account bar, watchlist quotes, H1/H4/D1 candles, live trading state "
            "and opt-in order entry (DESK_TRADING_ENABLED=1)"
        ),
    )
    parser.add_argument("--env-file", help="path to the .env file (default: ./.env)")
    parser.add_argument("--host", help="listen host (default: DESK_HOST or 127.0.0.1)")
    parser.add_argument("--port", type=int, help="listen port (default: DESK_PORT or 8000)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_file = Path(args.env_file).expanduser().resolve() if args.env_file else (Path.cwd() / ".env").resolve()
    try:
        config = load_config(env_file, None)
        settings = load_desk_settings(env_file, base_dir=env_file.parent)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    if args.host:
        settings = replace(settings, host=args.host)
    if args.port:
        settings = replace(settings, port=args.port)
    service = DeskService(config, settings)
    app = create_app(service)
    print(f"SmartTrader desk: http://{settings.host}:{settings.port}  "
          f"(account {config.account_id}, db {settings.db_path}, "
          f"trading {'enabled' if settings.trading_enabled else 'disabled'})")
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
