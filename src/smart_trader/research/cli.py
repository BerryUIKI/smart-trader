"""Command line entry point for SmartTrader quantitative research."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..exness import (
    AccessPointCache,
    ApiError,
    ConfigError,
    ExnessClient,
    TransportError,
    format_api_error,
    load_config,
    resolve_access_point,
)
from .backtest import PERIODS_PER_YEAR
from .data import (
    Bar,
    cache_path,
    candle_request_limits,
    fetch_candles_cached,
    format_time,
    load_bars,
    parse_time,
)
from .rolling import (
    build_rolling_folds,
    evaluate_rolling_candidates,
    render_rolling_report,
    select_rolling_by_family,
    summarize_candidate_folds,
    summarize_family_selections,
    write_rolling_grid_csv,
    write_rolling_reference_csv,
    write_rolling_selected_csv,
)
from .search import (
    SplitBounds,
    evaluate_candidates,
    render_report,
    select_by_family,
    write_summary_csv,
    write_symbol_csv,
)
from .strategies import Candidate, build_candidates, buy_and_hold_signals

DEFAULT_INSTRUMENTS = "EURUSD,GBPUSD,USDJPY,XAUUSD,USOIL,US30"
DEFAULT_START = "2022-12-01T00:00:00Z"
DEFAULT_TRAIN_END = "2024-12-01T00:00:00Z"
DEFAULT_VAL_END = "2025-12-01T00:00:00Z"


def _default_end() -> str:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


def _instrument_list(raw: str) -> list[str]:
    instruments = [item.strip().upper() for item in raw.split(",") if item.strip()]
    if not instruments:
        raise ConfigError("at least one instrument is required")
    return instruments


def _build_client(args: argparse.Namespace) -> tuple[object, ExnessClient, str]:
    env_file = Path(args.env_file).expanduser().resolve()
    config = load_config(env_file)
    client = ExnessClient(config)
    cache = AccessPointCache(Path(args.ap_cache).expanduser().resolve())
    access_point, _ = resolve_access_point(client, config, cache=cache, refresh=args.refresh_ap)
    return config, client, access_point


def _load_universe(args: argparse.Namespace) -> dict[str, list[Bar]]:
    instruments = _instrument_list(args.instruments)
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


def _cmd_fetch(args: argparse.Namespace) -> int:
    _load_universe(args)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    bars_by_symbol = _load_universe(args)
    if not bars_by_symbol:
        raise ConfigError("no data available for backtesting")

    bounds = SplitBounds(
        train_start=parse_time(args.start),
        train_end=parse_time(args.train_end),
        val_end=parse_time(args.val_end),
        test_end=parse_time(args.end),
    )
    if not (bounds.train_start < bounds.train_end < bounds.val_end < bounds.test_end):
        raise ConfigError("the time split must satisfy start < train_end < val_end < end")

    periods_per_year = float(PERIODS_PER_YEAR[args.timeframe])
    candidates = build_candidates()
    print(f"evaluating {len(candidates)} candidates x {len(bars_by_symbol)} instruments ...")
    evaluations = evaluate_candidates(
        bars_by_symbol, candidates, bounds, periods_per_year=periods_per_year,
    )
    selections = select_by_family(evaluations)
    benchmark_candidate = Candidate(
        "benchmark", "buy_and_hold", {}, buy_and_hold_signals,
    )
    benchmark = evaluate_candidates(
        bars_by_symbol, [benchmark_candidate], bounds, periods_per_year=periods_per_year,
    )[0].aggregates

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    write_summary_csv(evaluations, output_dir / "grid_summary.csv")
    write_symbol_csv(evaluations, output_dir / "grid_symbols.csv")
    report = render_report(
        evaluations=evaluations,
        selections=selections,
        bars_by_symbol=bars_by_symbol,
        bounds=bounds,
        timeframe=args.timeframe,
        data_source="Exness Trader API v1.0.2 (read-only bid/ask candles)",
        benchmark=benchmark,
    )
    report_path = output_dir / "strategy_report.md"
    report_path.write_text(report, encoding="utf-8")

    print("\nselected candidates:")
    for family, selection in selections.items():
        selected = selection.selected
        if selected is None:
            print(f"  {family}: no positive-train candidate")
            continue
        train = selected.aggregates["train"]
        validation = selected.aggregates["validation"]
        test = selected.aggregates["test"]
        print(
            f"  {family}: {selected.candidate.name} "
            f"train Sharpe={float(train['mean_sharpe']):.2f}, "
            f"val Sharpe={float(validation['mean_sharpe']):.2f}, "
            f"test Sharpe={float(test['mean_sharpe']):.2f}, "
            f"test return={float(test['mean_total_return']) * 100:.1f}%"
        )
    print(f"\noutputs: {output_dir}")
    return 0


def _cmd_rolling(args: argparse.Namespace) -> int:
    bars_by_symbol = _load_universe(args)
    if not bars_by_symbol:
        raise ConfigError("no data available for rolling validation")

    folds = build_rolling_folds(
        parse_time(args.start),
        parse_time(args.end),
        train_months=args.train_months,
        validation_months=args.validation_months,
        test_months=args.test_months,
        step_months=args.step_months,
        anchored=args.anchored,
    )
    if not folds:
        raise ConfigError(
            "no complete rolling folds fit inside the data range; adjust --start/--end "
            "or the train/validation/test window lengths"
        )

    step_months = args.test_months if args.step_months is None else args.step_months
    periods_per_year = float(PERIODS_PER_YEAR[args.timeframe])
    candidates = build_candidates()
    print(f"rolling folds: {len(folds)}; evaluating {len(candidates)} candidates x "
          f"{len(bars_by_symbol)} instruments ...")
    evaluations = evaluate_rolling_candidates(
        bars_by_symbol, candidates, folds, periods_per_year=periods_per_year,
    )
    selections = select_rolling_by_family(evaluations, folds)

    reference = None
    if args.reference:
        reference = next(
            (item for item in evaluations if item.candidate.label == args.reference), None,
        )
        if reference is None:
            raise ConfigError(f"reference strategy not found: {args.reference}")
    benchmark_candidate = Candidate("benchmark", "buy_and_hold", {}, buy_and_hold_signals)
    benchmark = evaluate_rolling_candidates(
        bars_by_symbol, [benchmark_candidate], folds, periods_per_year=periods_per_year,
    )[0]

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    write_rolling_grid_csv(evaluations, output_dir / "rolling_grid.csv")
    write_rolling_selected_csv(selections, output_dir / "rolling_selected.csv")
    write_rolling_reference_csv(reference, benchmark, output_dir / "rolling_reference.csv")
    report = render_rolling_report(
        evaluations=evaluations,
        selections=selections,
        folds=folds,
        bars_by_symbol=bars_by_symbol,
        timeframe=args.timeframe,
        data_source="Exness Trader API v1.0.2 (read-only bid/ask candles)",
        train_months=args.train_months,
        validation_months=args.validation_months,
        test_months=args.test_months,
        step_months=step_months,
        anchored=args.anchored,
        reference=reference,
        benchmark=benchmark,
    )
    (output_dir / "rolling_report.md").write_text(report, encoding="utf-8")

    print("\nfold test windows:")
    for fold in folds:
        print(f"  fold {fold.index}: [{format_time(fold.val_end)}, {format_time(fold.test_end)})")
    print("\nfamily test summary:")
    for family, summary in sorted(summarize_family_selections(selections).items()):
        print(
            f"  {family}: mean test Sharpe={float(summary['mean_test_sharpe']):.2f}, "
            f"positive test folds={int(summary['positive_test_folds'])}/{int(summary['folds_selected'])}"
            f" (selected {int(summary['folds_selected'])}/{int(summary['folds_total'])}), "
            f"mean test return={float(summary['mean_test_return']) * 100:.1f}%"
        )
    if reference is not None:
        summary = summarize_candidate_folds(reference)
        print(
            f"\nreference {reference.candidate.label}: mean test Sharpe="
            f"{float(summary['mean_test_sharpe']):.2f}, "
            f"positive test folds={int(summary['positive_test_folds'])}/{int(summary['folds_total'])}, "
            f"mean test return={float(summary['mean_test_return']) * 100:.1f}%"
        )
    print(f"\noutputs: {output_dir}")
    return 0


def _add_common_options(parser: argparse.ArgumentParser, *, suppress_defaults: bool = False) -> None:
    def default(value):
        return argparse.SUPPRESS if suppress_defaults else value

    parser.add_argument("--env-file", default=default(".env"), help="Exness credentials file")
    parser.add_argument("--ap-cache", default=default(".cache/access_point.json"), help="Access Point cache file")
    parser.add_argument("--cache-dir", default=default(".cache/candles"), help="candle cache directory")
    parser.add_argument("--instruments", default=default(DEFAULT_INSTRUMENTS), help="comma-separated instruments")
    parser.add_argument("--timeframe", default=default("H1"), help="candle timeframe, e.g. H1/M15")
    parser.add_argument("--start", default=default(DEFAULT_START), help="data start time (UTC ISO)")
    parser.add_argument("--end", default=default(_default_end()), help="data end time (UTC ISO)")
    parser.add_argument("--refresh", action="store_true", default=default(False),
                        help="ignore the existing candle cache and re-download")
    parser.add_argument("--refresh-ap", action="store_true", default=default(False),
                        help="rediscover the Access Point")
    parser.add_argument("--no-fetch", action="store_true", default=default(False),
                        help="read the local cache only; do not call the API")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="SmartTrader quantitative research: download Exness candles and evaluate strategies without lookahead",
    )
    _add_common_options(parser)

    subparsers = parser.add_subparsers(dest="command", required=True)
    fetch_parser = subparsers.add_parser("fetch", help="download and cache candles")
    _add_common_options(fetch_parser, suppress_defaults=True)
    fetch_parser.set_defaults(func=_cmd_fetch)

    run_parser = subparsers.add_parser("run", help="download data and run the strategy grid research")
    _add_common_options(run_parser, suppress_defaults=True)
    run_parser.add_argument("--train-end", default=DEFAULT_TRAIN_END, help="training set end time")
    run_parser.add_argument("--val-end", default=DEFAULT_VAL_END, help="validation set end time")
    run_parser.add_argument("--output-dir", default="research", help="output directory for the report and CSVs")
    run_parser.set_defaults(func=_cmd_run)

    rolling_parser = subparsers.add_parser(
        "rolling", help="run rolling walk-forward validation across multiple folds",
    )
    _add_common_options(rolling_parser, suppress_defaults=True)
    rolling_parser.add_argument("--train-months", type=int, default=18, help="training window length in months")
    rolling_parser.add_argument("--validation-months", type=int, default=6, help="validation window length in months")
    rolling_parser.add_argument("--test-months", type=int, default=6, help="test window length in months")
    rolling_parser.add_argument(
        "--step-months", type=int, default=None,
        help="fold step in months; defaults to --test-months",
    )
    rolling_parser.add_argument(
        "--anchored", action="store_true",
        help="grow training from the data start instead of using a fixed-length rolling window",
    )
    rolling_parser.add_argument(
        "--reference", default="trend_sma/sma_50_200",
        help="fixed candidate label to report across folds; pass an empty string to disable",
    )
    rolling_parser.add_argument(
        "--output-dir", default="research_rolling",
        help="output directory for the rolling report and CSVs",
    )
    rolling_parser.set_defaults(func=_cmd_rolling)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as error:
        print(f"Config error: {error}", file=sys.stderr)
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
