#!/usr/bin/env python3
"""Minimal Exness Trading API verification (smoke script) for SmartTrader.

The protocol layer lives in src/smart_trader/exness/; this file only holds the CLI entry point
and printing.

Flow:
  1. Use the credentials from .env to send a signed GET /v1/trading/access-point?account_id=...
     to the Gateway and discover the account's Access Point (cached in .cache/access_point.json
     to avoid repeated discovery)
  2. Read account details to confirm signing / host / permissions work
  3. Fetch recent closed candles: GET /v1/market-data/accounts/{id}/candles
  4. Connect to the ticks WebSocket and subscribe to live bid/ask for a few seconds

Usage:
  python exness_minimal.py                         # reads .env next to the script
  python exness_minimal.py --instrument XAUUSD --timeframe M5 --candles 10 --ticks-seconds 5
  python exness_minimal.py --skip-ticks            # REST only
  python exness_minimal.py --refresh-ap            # ignore the cached Access Point and rediscover
  python exness_minimal.py --self-test             # validate signing with the documented vector, offline
  python exness_minimal.py --env-file D:/path/to/.env
  python exness_minimal.py --cache-file D:/path/to/access_point.json

Dependencies: cryptography (required), websockets (ticks only).
"""
from __future__ import annotations

import argparse
import sys
import urllib.parse
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = SCRIPT_DIR / ".env"
DEFAULT_CACHE_FILE = SCRIPT_DIR / ".cache" / "access_point.json"
_SRC_DIR = SCRIPT_DIR / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

try:
    from smart_trader.exness import (
        AccessPointCache,
        ApiError,
        ConfigError,
        ExnessClient,
        TransportError,
        candle_range,
        check_test_vector,
        find_max_candles,
        format_api_error,
        load_config,
        resolve_access_point,
        run_ticks,
    )
except ImportError as _import_error:  # pragma: no cover
    if getattr(_import_error, "name", "") == "cryptography":
        print("Missing dependency cryptography; run: python -m pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(2)
    raise


def run_self_test() -> int:
    ok = True
    for result in check_test_vector():
        print(f"self-test [{result.label}]: EXN-DATA {'OK' if result.data_ok else 'MISMATCH'}, "
              f"EXN-SIGN {'OK' if result.sign_ok else 'MISMATCH'}")
        ok = ok and result.data_ok and result.sign_ok
    print("signing implementation matches the documented test vector"
          if ok else "signing implementation does NOT match the documented test vector")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Minimal Exness Trading API verification (Access Point -> account -> candles -> ticks)")
    parser.add_argument("--env-file", help="path to the .env file; defaults to .env next to the script")
    parser.add_argument("--instrument", help="instrument; defaults to EXN_INSTRUMENT or EURUSD")
    parser.add_argument("--timeframe", help="candle timeframe; defaults to EXN_TIMEFRAME or M15")
    parser.add_argument("--candles", type=int,
                        help="number of closed candles to request; defaults to EXN_CANDLES_COUNT or 20")
    parser.add_argument("--ticks-seconds", type=float,
                        help="seconds to subscribe to ticks; defaults to EXN_TICKS_SECONDS or 10")
    parser.add_argument("--skip-ticks", action="store_true", help="skip the ticks WebSocket")
    parser.add_argument("--refresh-ap", action="store_true",
                        help="ignore the cached Access Point and call the discovery endpoint again")
    parser.add_argument("--cache-file",
                        help="Access Point cache file; defaults to .cache/access_point.json next to the script")
    parser.add_argument("--self-test", action="store_true",
                        help="only validate the signing implementation against the documented test vector (offline)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_test()

    env_file = Path(args.env_file).expanduser().resolve() if args.env_file else DEFAULT_ENV_FILE
    if not env_file.exists() and not args.env_file:
        print(f"Note: {env_file} not found; reading configuration from environment variables only.",
              file=sys.stderr)
    try:
        config = load_config(env_file, args)
    except ConfigError as error:
        print(f"Config error: {error}", file=sys.stderr)
        return 2

    cache_path = Path(args.cache_file).expanduser().resolve() if args.cache_file else DEFAULT_CACHE_FILE
    cache = AccessPointCache(cache_path)
    client = ExnessClient(config)
    try:
        print(f"[1/4] Resolving Access Point (Gateway: {config.discovery_base_url})")
        access_point, from_cache = resolve_access_point(client, config, cache=cache, refresh=args.refresh_ap)
        print(f"      Access Point: {access_point}"
              + (" (from cache; use --refresh-ap to rediscover)" if from_cache else ""))

        print("[2/4] Reading account details")
        account_path = f"/v1/configuration/accounts/{config.account_id}/account"
        try:
            account = client.request_json(access_point, "GET", account_path)
        except TransportError:
            if not from_cache:
                raise
            print("      cached Access Point is unreachable, rediscovering ...")
            access_point, from_cache = resolve_access_point(client, config, cache=cache, refresh=True)
            print(f"      Access Point: {access_point}")
            account = client.request_json(access_point, "GET", account_path)
        settings = account.get("settings") or {}
        print(f"      account_id={account.get('account_id')}  type={account.get('account_type')}  "
              f"is_demo={account.get('is_demo')}")
        print(f"      currency={settings.get('currency')}  leverage={settings.get('leverage')}  "
              f"trade_mode={settings.get('trade_mode')}  account_status={settings.get('account_status')}  "
              f"execution_mode={settings.get('execution_mode')}")

        print(f"[3/4] Market data: {config.instrument} {config.timeframe} (bid, recent closed candles)")
        instrument_q = urllib.parse.quote(config.instrument, safe="")
        conditions = client.request_json(
            access_point, "GET",
            f"/v1/configuration/accounts/{config.account_id}/instruments/{instrument_q}/conditions",
        )
        print(f"      point_digits={conditions.get('point_digits')}  volume_min={conditions.get('volume_min')}  "
              f"volume_max={conditions.get('volume_max')}  volume_step={conditions.get('volume_step')}  "
              f"trade_mode={conditions.get('trade_mode')}")

        count = config.candle_count
        try:
            limits = client.request_json(
                access_point, "GET", f"/v1/configuration/accounts/{config.account_id}/limits")
            max_candles = find_max_candles(limits)
            if max_candles and count > max_candles:
                print(f"      /limits reports max_candles_per_request={max_candles}; "
                      f"{count} candles capped to that limit")
                count = max_candles
        except ApiError as error:
            print(f"      (failed to read /limits, skipping the cap check: {format_api_error(error)})")

        from_iso, to_iso = candle_range(config.timeframe, count)
        query = urllib.parse.urlencode({
            "instrument": config.instrument,
            "timeframe": config.timeframe,
            "price_type": "bid",
            "from": from_iso,
            "to": to_iso,
        })
        candles_path = f"/v1/market-data/accounts/{config.account_id}/candles?{query}"
        data = client.request_json(access_point, "GET", candles_path)
        candles = data.get("candles") or []
        print(f"      [{from_iso}, {to_iso}) returned {len(candles)} candles")
        for candle in candles:
            print(f"      {candle.get('time')}  O={candle.get('open')}  H={candle.get('high')}  "
                  f"L={candle.get('low')}  C={candle.get('close')}  V={candle.get('volume')}")

        print(f"[4/4] Live ticks: {config.instrument}, subscribing for {config.ticks_seconds:g}s")
        if args.skip_ticks:
            print("      skipped via --skip-ticks")
        else:
            ticks_path = f"/v1/server-events/accounts/{config.account_id}/ws/ticks"
            other_prints = 0

            def show_other(text: str) -> None:
                nonlocal other_prints
                other_prints += 1
                if other_prints <= 5:
                    print(f"      [other message] {text[:300]}")

            try:
                received = run_ticks(
                    access_point, ticks_path,
                    api_key=config.api_key, private_key=config.private_key,
                    instrument=config.instrument, seconds=config.ticks_seconds,
                    on_connected=lambda uri: print(f"      connected to {uri}"),
                    on_tick=lambda tick: print(
                        f"      {tick.get('timestamp', '')}  {tick.get('instrument', '')}  "
                        f"bid={tick.get('bid')}  ask={tick.get('ask')}"),
                    on_other=show_other,
                    on_closed=lambda message: print(f"      connection closed: {message}"),
                )
            except ImportError:
                print("      websockets is not installed; skipping ticks "
                      "(run python -m pip install websockets and retry)")
                received = None
            except Exception as error:  # noqa: BLE001 - smoke script reports the cause directly
                print(f"      WebSocket connection failed: {type(error).__name__}: {error}")
                received = None
            if received is not None:
                print(f"      received {received} ticks")
        print("Done")
        return 0
    except ApiError as error:
        print(f"API error: {format_api_error(error)}", file=sys.stderr)
        return 1
    except ConfigError as error:
        print(f"Unexpected response: {error}", file=sys.stderr)
        return 1
    except TransportError as error:
        print(f"Network error: {error} (check the network/proxy, and whether EXN_DISCOVERY_BASE_URL "
              "is the Gateway host from the DNS widget)", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
