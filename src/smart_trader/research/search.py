"""Walk-forward grid evaluation and markdown/CSV reporting for research runs."""
from __future__ import annotations

import bisect
import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean, median
from typing import Iterable, Sequence

from .backtest import BacktestResult, PERIODS_PER_YEAR, compute_metrics, run_backtest
from .data import Bar, format_time
from .strategies import Candidate, buy_and_hold_signals

SPLIT_NAMES = ("train", "validation", "test")
AGGREGATE_KEYS = (
    "total_return", "cagr", "sharpe", "sortino", "max_drawdown",
    "calmar", "win_rate", "num_trades", "exposure",
)


@dataclass(frozen=True)
class SplitBounds:
    train_start: datetime
    train_end: datetime
    val_end: datetime
    test_end: datetime

    def periods(self) -> dict[str, tuple[datetime, datetime]]:
        return {
            "train": (self.train_start, self.train_end),
            "validation": (self.train_end, self.val_end),
            "test": (self.val_end, self.test_end),
        }


@dataclass
class SymbolResult:
    instrument: str
    metrics: dict[str, dict[str, float | int]]


@dataclass
class CandidateEvaluation:
    candidate: Candidate
    symbol_results: list[SymbolResult]
    aggregates: dict[str, dict[str, float | int]]


@dataclass
class FamilySelection:
    family: str
    shortlist: list[CandidateEvaluation]
    selected: CandidateEvaluation | None


def evaluate_candidates(
    bars_by_symbol: dict[str, Sequence[Bar]],
    candidates: Iterable[Candidate],
    bounds: SplitBounds,
    *,
    periods_per_year: float = PERIODS_PER_YEAR["H1"],
) -> list[CandidateEvaluation]:
    periods = bounds.periods()
    evaluations: list[CandidateEvaluation] = []
    for candidate in candidates:
        symbol_results: list[SymbolResult] = []
        for instrument, bars in bars_by_symbol.items():
            times = [bar.time for bar in bars]
            signals = candidate.signal_fn(bars)
            metrics: dict[str, dict[str, float | int]] = {}
            for split_name, (start, end) in periods.items():
                lo = bisect.bisect_left(times, start)
                hi = bisect.bisect_left(times, end)
                result: BacktestResult = run_backtest(
                    bars, signals, lo, hi, periods_per_year=periods_per_year,
                )
                metrics[split_name] = compute_metrics(result)
            symbol_results.append(SymbolResult(instrument, metrics))
        aggregates = {
            split_name: aggregate_metrics(symbol_results, split_name)
            for split_name in SPLIT_NAMES
        }
        evaluations.append(CandidateEvaluation(candidate, symbol_results, aggregates))
    return evaluations


def aggregate_metrics(symbol_results: Sequence[SymbolResult], split_name: str) -> dict[str, float | int]:
    rows = [result.metrics[split_name] for result in symbol_results]
    if not rows:
        return {}
    aggregate: dict[str, float | int] = {}
    for key in AGGREGATE_KEYS:
        values = [float(row.get(key, 0.0)) for row in rows]
        aggregate[f"mean_{key}"] = mean(values)
    aggregate["median_sharpe"] = median([float(row.get("sharpe", 0.0)) for row in rows])
    aggregate["positive_symbols"] = sum(
        1 for row in rows if float(row.get("total_return", 0.0)) > 0.0
    )
    aggregate["symbol_count"] = len(rows)
    return aggregate


def select_by_family(
    evaluations: Sequence[CandidateEvaluation], *, shortlist_size: int = 3,
) -> dict[str, FamilySelection]:
    grouped: dict[str, list[CandidateEvaluation]] = {}
    for evaluation in evaluations:
        grouped.setdefault(evaluation.candidate.family, []).append(evaluation)

    selections: dict[str, FamilySelection] = {}
    for family, items in grouped.items():
        ranked_train = sorted(
            items,
            key=lambda item: (
                float(item.aggregates["train"].get("mean_sharpe", 0.0)),
                float(item.aggregates["train"].get("mean_total_return", 0.0)),
            ),
            reverse=True,
        )
        shortlist = ranked_train[:shortlist_size]
        eligible = [
            item for item in shortlist
            if float(item.aggregates["train"].get("mean_sharpe", 0.0)) > 0.0
        ]
        selected = None
        if eligible:
            selected = max(
                eligible,
                key=lambda item: (
                    float(item.aggregates["validation"].get("mean_sharpe", 0.0)),
                    float(item.aggregates["train"].get("mean_sharpe", 0.0)),
                ),
            )
        selections[family] = FamilySelection(family, shortlist, selected)
    return selections


def write_summary_csv(evaluations: Sequence[CandidateEvaluation], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "family", "strategy", "params", "split", "mean_sharpe", "median_sharpe",
        "mean_total_return", "mean_cagr", "mean_max_drawdown", "mean_calmar",
        "mean_win_rate", "mean_num_trades", "mean_exposure", "positive_symbols",
        "symbol_count",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for evaluation in evaluations:
            for split_name in SPLIT_NAMES:
                agg = evaluation.aggregates[split_name]
                writer.writerow({
                    "family": evaluation.candidate.family,
                    "strategy": evaluation.candidate.name,
                    "params": str(evaluation.candidate.params),
                    "split": split_name,
                    "mean_sharpe": agg.get("mean_sharpe", 0.0),
                    "median_sharpe": agg.get("median_sharpe", 0.0),
                    "mean_total_return": agg.get("mean_total_return", 0.0),
                    "mean_cagr": agg.get("mean_cagr", 0.0),
                    "mean_max_drawdown": agg.get("mean_max_drawdown", 0.0),
                    "mean_calmar": agg.get("mean_calmar", 0.0),
                    "mean_win_rate": agg.get("mean_win_rate", 0.0),
                    "mean_num_trades": agg.get("mean_num_trades", 0.0),
                    "mean_exposure": agg.get("mean_exposure", 0.0),
                    "positive_symbols": agg.get("positive_symbols", 0),
                    "symbol_count": agg.get("symbol_count", 0),
                })


def write_symbol_csv(evaluations: Sequence[CandidateEvaluation], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "family", "strategy", "params", "instrument", "split", "total_return",
        "cagr", "sharpe", "sortino", "max_drawdown", "win_rate", "profit_factor",
        "num_trades", "exposure", "avg_trade_return",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for evaluation in evaluations:
            for symbol_result in evaluation.symbol_results:
                for split_name in SPLIT_NAMES:
                    metrics = symbol_result.metrics[split_name]
                    writer.writerow({
                        "family": evaluation.candidate.family,
                        "strategy": evaluation.candidate.name,
                        "params": str(evaluation.candidate.params),
                        "instrument": symbol_result.instrument,
                        "split": split_name,
                        **{key: metrics.get(key, 0.0) for key in fieldnames[5:]},
                    })


def _pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def _num(value: float, digits: int = 2) -> str:
    if value == float("inf"):
        return "∞"
    return f"{value:.{digits}f}"


def _params_text(params: dict[str, int | float]) -> str:
    return ", ".join(f"{key}={value}" for key, value in sorted(params.items()))


def render_report(
    *,
    evaluations: Sequence[CandidateEvaluation],
    selections: dict[str, FamilySelection],
    bars_by_symbol: dict[str, Sequence[Bar]],
    bounds: SplitBounds,
    timeframe: str,
    data_source: str,
    benchmark: dict[str, dict[str, float | int]] | None = None,
) -> str:
    all_bars = [bar for bars in bars_by_symbol.values() for bar in bars]
    actual_start = min((bar.time for bar in all_bars), default=bounds.train_start)
    actual_end = max((bar.time for bar in all_bars), default=bounds.test_end)

    lines: list[str] = [
        "# SmartTrader Quantitative Strategy Research Report",
        "",
        "## Data and backtest conventions",
        "",
        f"- Data source: {data_source}",
        f"- Instruments: {', '.join(bars_by_symbol)}",
        f"- Timeframe: {timeframe}; total bars: {len(all_bars)}; "
        f"actual range: {format_time(actual_start)} ~ {format_time(actual_end)}",
        f"- Train: [{format_time(bounds.train_start)}, {format_time(bounds.train_end)})",
        f"- Validation: [{format_time(bounds.train_end)}, {format_time(bounds.val_end)})",
        f"- Test: [{format_time(bounds.val_end)}, {format_time(bounds.test_end)})",
        "- Execution: signals are computed from the close price and filled at the next bar's open; "
        "there is no lookahead.",
        "- Costs: uses the bid/ask spread at the bar open; a change in position pays half the spread "
        "per unit of position change; commission, overnight swap, slippage, and liquidity impact "
        "are not modeled.",
        "- Annualization: Sharpe and volatility use 252 trading periods per year; returns are "
        "equal-weighted averages across instruments, not a portfolio equity curve.",
        "",
        f"Bars per instrument: {', '.join(f'{name}={len(bars)}' for name, bars in bars_by_symbol.items())}",
        "",
        "## Candidate strategies and selection rule",
        "",
        "Candidate families: SMA and MACD trend following, Donchian channel breakout, "
        "Bollinger and stochastic mean reversion, RSI mean reversion, and time-series momentum.",
        "Within each family, candidates are ranked on the training set by cross-instrument mean "
        "Sharpe and the top 3 form the shortlist; on the validation set (using only candidates "
        "shortlisted during training) one candidate is chosen by mean Sharpe; the test set is used "
        "only for final out-of-sample evaluation and never for tuning.",
        "",
        "## Best candidate per family",
        "",
        "| Family | Strategy | Params | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | "
        "Test max drawdown | Test positive symbols | Test trades |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for family, selection in selections.items():
        selected = selection.selected
        if selected is None:
            lines.append(f"| {family} | — | — | — | — | — | — | — | — | — |")
            continue
        train = selected.aggregates["train"]
        validation = selected.aggregates["validation"]
        test = selected.aggregates["test"]
        lines.append(
            f"| {family} | {selected.candidate.name} | "
            f"{_params_text(selected.candidate.params)} | "
            f"{_num(float(train['mean_sharpe']))} | "
            f"{_num(float(validation['mean_sharpe']))} | "
            f"{_num(float(test['mean_sharpe']))} | "
            f"{_pct(float(test['mean_total_return']))} | "
            f"{_pct(float(test['mean_max_drawdown']))} | "
            f"{int(test['positive_symbols'])}/{int(test['symbol_count'])} | "
            f"{_num(float(test['mean_num_trades']), 1)} |"
        )

    if benchmark is not None:
        train = benchmark["train"]
        validation = benchmark["validation"]
        test = benchmark["test"]
        lines.append(
            f"| Benchmark | buy_and_hold | — | "
            f"{_num(float(train['mean_sharpe']))} | "
            f"{_num(float(validation['mean_sharpe']))} | "
            f"{_num(float(test['mean_sharpe']))} | "
            f"{_pct(float(test['mean_total_return']))} | "
            f"{_pct(float(test['mean_max_drawdown']))} | "
            f"{int(test['positive_symbols'])}/{int(test['symbol_count'])} | "
            f"{_num(float(test['mean_num_trades']), 1)} |"
        )

    lines.extend([
        "",
        "## Out-of-sample detail for selected strategies (test set)",
        "",
    ])
    for family, selection in selections.items():
        selected = selection.selected
        if selected is None:
            continue
        lines.extend([
            f"### {family} / {selected.candidate.name}",
            "",
            "| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ])
        for symbol_result in selected.symbol_results:
            metrics = symbol_result.metrics["test"]
            lines.append(
                f"| {symbol_result.instrument} | "
                f"{_pct(float(metrics['total_return']))} | "
                f"{_num(float(metrics['sharpe']))} | "
                f"{_pct(float(metrics['max_drawdown']))} | "
                f"{_pct(float(metrics['win_rate']))} | "
                f"{int(metrics['num_trades'])} | "
                f"{_pct(float(metrics['exposure']))} |"
            )
        lines.append("")

    lines.extend([
        "## Interpretation and risk boundaries",
        "",
        "- The train/validation/test split reflects time-extrapolation ability under fixed "
        "parameters; within a family only the validation set compares candidates and the test set "
        "does not take part in selection, but comparing many strategies, parameters, and "
        "instruments at once still introduces multiple-testing bias.",
        "- Evaluation currently covers single instruments with a fixed 1x notional position and "
        "does not model volatility-dependent spreads, overnight swap, slippage, gaps, broker "
        "matching, or real capital constraints; promising results must be validated forward on a "
        "demo account or with small capital.",
        "- Available H1+ history, market hours, and weekend gaps affect the metrics; crypto "
        "instruments trade on different schedules from FX/indices/commodities, so applying the "
        "same annualization factor is only an approximation.",
        "- The conclusions in this report are research signals, not a promise of returns; any "
        "candidate needs a longer out-of-sample window, rolling retraining, and cost-sensitivity "
        "analysis before live trading.",
        "",
    ])
    return "\n".join(lines)
