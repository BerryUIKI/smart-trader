"""Shared candle-universe loading for research and intelligence CLIs."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..exness import (
    AccessPointCache,
    ExnessClient,
    load_config,
    resolve_access_point,
)
from ..exness.errors import ConfigError
from .data import (
    Bar,
    cache_path,
    candle_request_limits,
    fetch_candles_cached,
    load_bars,
)

DEFAULT_INSTRUMENTS = "EURUSD,GBPUSD,USDJPY,XAUUSD,USOIL,US30"


def instrument_list(raw: str) -> list[str]:
    instruments = [item.strip().upper() for item in raw.split(",") if item.strip()]
    if not instruments:
        raise ConfigError("at least one instrument is required")
    return instruments


def _build_client(args: argparse.Namespace):
    env_file = Path(args.env_file).expanduser().resolve()
    config = load_config(env_file)
    client = ExnessClient(config)
    cache = AccessPointCache(Path(args.ap_cache).expanduser().resolve())
    access_point, _ = resolve_access_point(
        client, config, cache=cache, refresh=args.refresh_ap,
    )
    return config, client, access_point


def load_universe(args: argparse.Namespace) -> dict[str, list[Bar]]:
    """Load cached or freshly fetched bid/ask candles for the requested instruments."""
    instruments = instrument_list(args.instruments)
    cache_dir = Path(args.cache_dir).expanduser().resolve()

    if args.no_fetch:
        result: dict[str, list[Bar]] = {}
        for instrument in instruments:
            path = cache_path(cache_dir, instrument, args.timeframe)
            bars = load_bars(path)
            if not bars:
                raise ConfigError(f"not found in cache: {instrument} {args.timeframe}: {path}")
            result[instrument] = bars
            print(f"{instrument}: {len(bars)} bars (cache)")
        return result

    config, client, access_point = _build_client(args)
    max_candles, min_interval = candle_request_limits(client, config, access_point)
    print(f"limits: max_candles={max_candles}, request_interval={min_interval:.2f}s")
    result = {}
    for instrument in instruments:
        bars = fetch_candles_cached(
            client, config, access_point, instrument, args.timeframe,
            args.start, args.end, cache_dir,
            refresh=args.refresh, max_candles=max_candles, min_interval=min_interval,
        )
        result[instrument] = bars
        print(f"{instrument}: {len(bars)} bars [{args.start} -> {args.end}]")
    return result
