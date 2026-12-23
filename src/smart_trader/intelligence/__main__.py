"""Entry point: ``python -m smart_trader.intelligence`` for briefs, reviews, and ML research."""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from ..data.store import Store
from ..desk.config import load_desk_settings
from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from ..research.backtest import PERIODS_PER_YEAR
from ..research.data import cache_path, format_time, load_bars, parse_time
from ..research.rolling import build_rolling_folds
from ..research.search import SplitBounds
from ..research.universe import DEFAULT_INSTRUMENTS, load_universe
from ..risk.audit import RiskAuditLog
from ..risk.config import load_risk_settings
from ..runner.config import load_runner_settings
from ..runner.paper import PaperBroker
from ..runner.store import RunnerStore
from ..trading.audit import TradingAuditLog
from ..trading.history import TradingHistoryStore
from .config import load_intelligence_settings
from .ml import (
    ModelRegistry,
    render_ml_report,
    render_walk_forward_report,
    train_and_evaluate,
    walk_forward,
    write_ml_summary_csv,
    write_walk_forward_csv,
)
from .service import IntelligenceService

DEFAULT_START = "2022-12-01T00:00:00Z"
DEFAULT_TRAIN_END = "2024-12-01T00:00:00Z"
DEFAULT_VAL_END = "2025-12-01T00:00:00Z"


def _default_end() -> str:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m smart_trader.intelligence",
        description=(
            "SmartTrader read-only intelligence: deterministic daily briefs and trade reviews "
            "(optional Claude narrative), plus offline ML research and model promotion. "
            "Nothing in this command can place, modify, or cancel orders."
        ),
    )
    parser.add_argument("--env-file", help="path to the .env file (default: ./.env)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status", help="print intelligence configuration and report/model status")
    subparsers.add_parser("models", help="print promoted ML models from the local registry")

    brief = subparsers.add_parser("brief", help="generate and store a daily brief (deterministic or LLM)")
    brief.add_argument("--timeframe", default=None, help="market-context timeframe (default: INTEL_TIMEFRAME)")
    brief.add_argument("--no-llm", action="store_true", help="force the deterministic report even if LLM is enabled")
    brief.add_argument("--json", action="store_true", help="print the full report payload as JSON")

    review = subparsers.add_parser("review", help="generate and store a trade review (deterministic or LLM)")
    review.add_argument("--limit", type=int, default=50, help="number of recent records per source (1-500)")
    review.add_argument("--timeframe", default=None, help="market-context timeframe (default: INTEL_TIMEFRAME)")
    review.add_argument("--no-llm", action="store_true", help="force the deterministic report even if LLM is enabled")
    review.add_argument("--json", action="store_true", help="print the full report payload as JSON")

    train = subparsers.add_parser(
        "train", help="train per-instrument softmax models and promote only models that pass the gates",
    )
    _add_ml_options(train)
    train.add_argument("--env-file", default=argparse.SUPPRESS, help="Exness credentials file for fetching")
    train.add_argument("--ap-cache", default=".cache/access_point.json", help="Access Point cache file")
    train.add_argument("--cache-dir", default=".cache/candles", help="candle cache directory")
    train.add_argument("--instruments", default=DEFAULT_INSTRUMENTS, help="comma-separated instruments")
    train.add_argument("--timeframe", default="H4", help="candle timeframe")
    train.add_argument("--start", default=DEFAULT_START, help="data start time (UTC ISO)")
    train.add_argument("--end", default=_default_end(), help="data end time (UTC ISO)")
    train.add_argument("--train-end", default=DEFAULT_TRAIN_END, help="training window end time (UTC ISO)")
    train.add_argument("--val-end", default=DEFAULT_VAL_END, help="validation window end time (UTC ISO)")
    train.add_argument("--refresh", action="store_true", help="ignore existing candle cache and re-download")
    train.add_argument("--refresh-ap", action="store_true", help="rediscover the Access Point")
    train.add_argument("--no-fetch", action="store_true", help="read the local cache only; do not call the API")
    train.add_argument("--output-dir", default="research_ml", help="output directory for ml_report.md and ml_summary.csv")
    train.add_argument("--model-dir", default=None, help="model registry directory (default: INTEL_MODEL_DIR)")
    train.add_argument(
        "--no-promote", action="store_true",
        help="evaluate and report only; do not write accepted models to the registry",
    )

    walk = subparsers.add_parser(
        "walk-forward", help="evaluate per-fold retraining across rolling walk-forward windows",
    )
    _add_ml_options(walk)
    walk.add_argument("--env-file", default=argparse.SUPPRESS, help="Exness credentials file for fetching")
    walk.add_argument("--ap-cache", default=".cache/access_point.json", help="Access Point cache file")
    walk.add_argument("--cache-dir", default=".cache/candles", help="candle cache directory")
    walk.add_argument("--instruments", default=DEFAULT_INSTRUMENTS, help="comma-separated instruments")
    walk.add_argument("--timeframe", default="H4", help="candle timeframe")
    walk.add_argument("--start", default=DEFAULT_START, help="data start time (UTC ISO)")
    walk.add_argument("--end", default=_default_end(), help="data end time (UTC ISO)")
    walk.add_argument("--refresh", action="store_true", help="ignore existing candle cache and re-download")
    walk.add_argument("--refresh-ap", action="store_true", help="rediscover the Access Point")
    walk.add_argument("--no-fetch", action="store_true", help="read the local cache only; do not call the API")
    walk.add_argument("--train-months", type=int, default=18, help="training window length in months")
    walk.add_argument("--validation-months", type=int, default=6, help="validation window length in months")
    walk.add_argument("--test-months", type=int, default=6, help="test window length in months")
    walk.add_argument("--step-months", type=int, default=None, help="fold step in months; defaults to --test-months")
    walk.add_argument("--anchored", action="store_true", help="grow training from data start instead of rolling")
    walk.add_argument(
        "--output-dir", default="research_ml_walk_forward",
        help="output directory for ml_walk_forward_report.md and ml_walk_forward.csv",
    )
    return parser


def _add_ml_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--horizon", type=int, default=1, help="forward horizon in bars for labels (default 1)")
    parser.add_argument(
        "--label-threshold-bps", type=float, default=5.0,
        help="neutral band in bps for the forward-return label (default 5)",
    )
    parser.add_argument(
        "--confidence-thresholds", default="0.4,0.5,0.6",
        help="comma-separated confidence thresholds evaluated on validation",
    )
    parser.add_argument("--epochs", type=int, default=60, help="training epochs (default 60)")
    parser.add_argument("--learning-rate", type=float, default=0.5, help="learning rate (default 0.5)")
    parser.add_argument("--batch-size", type=int, default=256, help="mini-batch size (default 256)")
    parser.add_argument("--l2", type=float, default=0.001, help="L2 regularization (default 0.001)")
    parser.add_argument("--min-trades", type=int, default=5, help="minimum trades in validation and test")
    parser.add_argument("--min-val-sharpe", type=float, default=0.0, help="minimum validation Sharpe gate")
    parser.add_argument("--min-test-sharpe", type=float, default=0.0, help="minimum test Sharpe gate")
    parser.add_argument("--min-val-return", type=float, default=0.0, help="minimum validation return gate")
    parser.add_argument("--min-test-return", type=float, default=0.0, help="minimum test return gate")


def _env_path(args: argparse.Namespace) -> Path:
    raw = getattr(args, "env_file", None)
    return Path(raw).expanduser().resolve() if raw else (Path.cwd() / ".env").resolve()


def _offline_candles_provider(desk_store: Store | None, cache_dir: Path):
    def provider(instrument: str, timeframe: str, limit: int):
        if desk_store is not None:
            rows = desk_store.get_candles(instrument, timeframe, limit=limit)
            if rows:
                return rows
        path = cache_path(cache_dir, instrument, timeframe)
        if path.exists():
            return load_bars(path)[-limit:]
        return []
    return provider


def _kill_switch_provider(kill_switch_file: Path):
    def provider() -> dict:
        active = kill_switch_file.exists()
        reason = None
        if active:
            try:
                data = json.loads(kill_switch_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    reason = data.get("reason")
            except (OSError, ValueError):
                reason = None
        return {"kill_switch": {"active": active, "reason": reason}}
    return provider


def _build_offline_service(env_file: Path) -> IntelligenceService:
    intel_settings = load_intelligence_settings(env_file, base_dir=env_file.parent)
    desk_settings = load_desk_settings(env_file, base_dir=env_file.parent)
    risk_settings = load_risk_settings(env_file, base_dir=env_file.parent)
    runner_settings = load_runner_settings(env_file, base_dir=env_file.parent)
    base_dir = env_file.parent

    desk_store = Store(desk_settings.db_path) if desk_settings.db_path.exists() else None
    if desk_store is not None:
        trading_audit = TradingAuditLog(desk_settings.db_path)
        risk_audit = RiskAuditLog(desk_settings.db_path)
        history_store = TradingHistoryStore(desk_settings.db_path)
    else:
        trading_audit = risk_audit = history_store = None
    runner_store = RunnerStore(runner_settings.db_path) if runner_settings.db_path.exists() else None
    paper = None
    if runner_settings.db_path.exists():
        paper = PaperBroker(
            runner_settings.db_path,
            initial_balance=runner_settings.initial_balance,
            currency=runner_settings.paper_currency,
            leverage=runner_settings.paper_leverage,
            catalog=None,
            quotes_provider=lambda: {},
        )
    return IntelligenceService(
        intel_settings,
        trading_audit=trading_audit,
        risk_audit=risk_audit,
        runner_store=runner_store,
        history_store=history_store,
        paper=paper,
        candles_provider=_offline_candles_provider(desk_store, base_dir / ".cache" / "candles"),
        watchlist=desk_settings.watchlist,
        risk_status_provider=_kill_switch_provider(risk_settings.kill_switch_file),
    )


def _thresholds(raw: str) -> list[float]:
    values = []
    for item in raw.split(","):
        text = item.strip()
        if not text:
            continue
        try:
            value = float(text)
        except ValueError:
            raise ConfigError(f"invalid confidence threshold: {text!r}") from None
        if not 0.0 <= value <= 1.0:
            raise ConfigError(f"confidence threshold must be between 0 and 1, got {text!r}")
        values.append(value)
    if not values:
        raise ConfigError("at least one confidence threshold is required")
    return values


def _print_report(result: dict, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return
    print(f"{result.get('content_md', '')}".rstrip())
    mode = result.get("mode")
    model = result.get("model")
    suffix = f", model={model}" if model else ""
    print(f"\n[report saved: {result.get('path')} · kind={result.get('kind')} · mode={mode}{suffix}]")
    if result.get("llm_error"):
        print(f"[LLM fallback: {result['llm_error']}]")


def _load_ml_universe(args: argparse.Namespace) -> dict:
    timeframe = str(args.timeframe).upper()
    if timeframe not in PERIODS_PER_YEAR:
        raise ConfigError(
            f"--timeframe must be one of {', '.join(sorted(PERIODS_PER_YEAR))}, got {args.timeframe!r}"
        )
    args.timeframe = timeframe
    return load_universe(args)


def _cmd_train(args: argparse.Namespace, env_file: Path) -> int:
    phases = _load_ml_universe(args)
    if not phases:
        raise ConfigError("no data available for ML training")
    bounds = SplitBounds(
        train_start=parse_time(args.start),
        train_end=parse_time(args.train_end),
        val_end=parse_time(args.val_end),
        test_end=parse_time(args.end),
    )
    if not (bounds.train_start < bounds.train_end < bounds.val_end < bounds.test_end):
        raise ConfigError("the time split must satisfy start < train_end < val_end < end")
    settings = load_intelligence_settings(env_file, base_dir=env_file.parent)
    model_dir = Path(args.model_dir).expanduser().resolve() if args.model_dir else settings.model_dir
    registry = ModelRegistry(model_dir)
    thresholds = _thresholds(args.confidence_thresholds)
    periods_per_year = float(PERIODS_PER_YEAR[args.timeframe.upper()])
    now_ts = time.time()
    results: list[dict] = []
    for instrument, bars in phases.items():
        entry: dict = {"instrument": instrument, "timeframe": args.timeframe, "promoted": False}
        try:
            evaluated = train_and_evaluate(
                bars, bounds,
                periods_per_year=periods_per_year, horizon=args.horizon,
                label_threshold_bps=args.label_threshold_bps,
                confidence_thresholds=thresholds, min_trades=args.min_trades,
                min_val_sharpe=args.min_val_sharpe, min_test_sharpe=args.min_test_sharpe,
                min_val_return=args.min_val_return, min_test_return=args.min_test_return,
                epochs=args.epochs, learning_rate=args.learning_rate,
                batch_size=args.batch_size, l2=args.l2, now=now_ts,
            )
        except ValueError as error:
            entry.update({
                "error": str(error), "accepted": False, "promoted": False,
                "rejection_reasons": [], "validation_metrics": None, "test_metrics": None,
                "training": None, "threshold": None,
            })
        else:
            entry.update({
                "error": None,
                "accepted": evaluated["accepted"],
                "threshold": evaluated["threshold"],
                "training": evaluated["training"],
                "train_metrics": evaluated["train_metrics"],
                "validation_metrics": evaluated["validation_metrics"],
                "test_metrics": evaluated["test_metrics"],
                "rejection_reasons": evaluated["rejection_reasons"],
            })
            if evaluated["accepted"] and not args.no_promote:
                promotion = {
                    "validation": evaluated["validation_metrics"],
                    "test": evaluated["test_metrics"],
                    "threshold": evaluated["threshold"],
                    "label_threshold_bps": args.label_threshold_bps,
                    "horizon": args.horizon,
                }
                path = registry.save(
                    instrument, args.timeframe, evaluated["model"],
                    promotion=promotion, now=now_ts,
                )
                entry["promoted"] = True
                entry["model_path"] = str(path)
            else:
                entry["promoted"] = False
        results.append(entry)
        status = "promoted" if entry.get("promoted") else (
            "accepted (not promoted)" if entry.get("accepted") else "rejected"
        )
        print(
            f"{instrument}: {status}"
            + (f" — {entry['error']}" if entry.get("error") else "")
            + (
                f" — threshold={entry.get('threshold')}, "
                f"test Sharpe={float((entry.get('test_metrics') or {}).get('sharpe', 0.0) or 0.0):.2f}, "
                f"test return={float((entry.get('test_metrics') or {}).get('total_return', 0.0) or 0.0) * 100:.1f}%"
                if entry.get("test_metrics") else ""
            )
        )

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    report = render_ml_report(
        results, timeframe=args.timeframe,
        data_source="Exness bid/ask candles (local cache/fetch)",
        bounds=bounds, generated_at=datetime.fromtimestamp(now_ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        horizon=args.horizon, label_threshold_bps=args.label_threshold_bps,
    )
    report_path = output_dir / "ml_report.md"
    report_path.write_text(report, encoding="utf-8")
    write_ml_summary_csv(results, output_dir / "ml_summary.csv")
    print(f"\noutputs: {output_dir}")
    print(f"models: {model_dir}")
    return 0


def _cmd_walk_forward(args: argparse.Namespace, env_file: Path) -> int:
    phases = _load_ml_universe(args)
    if not phases:
        raise ConfigError("no data available for ML walk-forward")
    folds = build_rolling_folds(
        parse_time(args.start), parse_time(args.end),
        train_months=args.train_months, validation_months=args.validation_months,
        test_months=args.test_months, step_months=args.step_months,
        anchored=args.anchored,
    )
    if not folds:
        raise ConfigError(
            "no complete rolling folds fit inside the data range; adjust --start/--end "
            "or the train/validation/test window lengths"
        )
    thresholds = _thresholds(args.confidence_thresholds)
    periods_per_year = float(PERIODS_PER_YEAR[args.timeframe.upper()])
    now_ts = time.time()
    results: list[dict] = []
    for instrument, bars in phases.items():
        try:
            evaluated = walk_forward(
                bars, folds,
                periods_per_year=periods_per_year, horizon=args.horizon,
                label_threshold_bps=args.label_threshold_bps,
                confidence_thresholds=thresholds, min_trades=args.min_trades,
                min_val_sharpe=args.min_val_sharpe, min_test_sharpe=args.min_test_sharpe,
                min_val_return=args.min_val_return, min_test_return=args.min_test_return,
                epochs=args.epochs, learning_rate=args.learning_rate,
                batch_size=args.batch_size, l2=args.l2, now=now_ts,
            )
        except ValueError as error:
            evaluated = {
                "folds": [], "summary": {
                    "folds": 0, "completed": 0, "accepted": 0, "positive_test_folds": 0,
                    "mean_test_sharpe": 0.0, "mean_test_return": 0.0, "total_test_trades": 0,
                },
                "error": str(error),
            }
        result = {"instrument": instrument, "timeframe": args.timeframe, **evaluated}
        results.append(result)
        summary = result.get("summary") or {}
        print(
            f"{instrument}: folds={summary.get('folds', 0)}, completed={summary.get('completed', 0)}, "
            f"accepted={summary.get('accepted', 0)}, positive test folds="
            f"{summary.get('positive_test_folds', 0)}, mean test Sharpe="
            f"{float(summary.get('mean_test_sharpe', 0.0) or 0.0):.2f}"
            + (f" — {result['error']}" if result.get("error") else "")
        )
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    report = render_walk_forward_report(
        results, timeframe=args.timeframe,
        data_source="Exness bid/ask candles (local cache/fetch)",
        generated_at=datetime.fromtimestamp(now_ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        horizon=args.horizon, label_threshold_bps=args.label_threshold_bps,
    )
    (output_dir / "ml_walk_forward_report.md").write_text(report, encoding="utf-8")
    write_walk_forward_csv(results, output_dir / "ml_walk_forward.csv")
    print(f"\noutputs: {output_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_file = _env_path(args)
    try:
        if args.command in ("status", "models", "brief", "review"):
            service = _build_offline_service(env_file)
            if args.command == "status":
                print(json.dumps(service.status(), indent=2, ensure_ascii=False, default=str))
                return 0
            if args.command == "models":
                print(json.dumps(service.status().get("models", []), indent=2, ensure_ascii=False, default=str))
                return 0
            use_llm = False if args.no_llm else None
            if args.command == "brief":
                result = service.daily_brief(use_llm=use_llm, timeframe=args.timeframe)
            else:
                result = service.trade_review(limit=args.limit, use_llm=use_llm, timeframe=args.timeframe)
            _print_report(result, as_json=args.json)
            return 0
        if args.command == "train":
            return _cmd_train(args, env_file)
        if args.command == "walk-forward":
            return _cmd_walk_forward(args, env_file)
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
