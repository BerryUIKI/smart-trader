"""Rolling walk-forward evaluation and reporting.

Each fold has a train, validation, and test window. Candidate ranking and the
shortlist choice use only the train/validation windows of that fold; the test
window is evaluated once after selection and never used for tuning.
"""
from __future__ import annotations

import bisect
import calendar
import csv
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean, median
from typing import Iterable, Sequence

from .backtest import PERIODS_PER_YEAR, compute_metrics, run_backtest
from .data import Bar, format_time, parse_time
from .search import SPLIT_NAMES, SymbolResult, aggregate_metrics
from .strategies import Candidate

ROLLING_GRID_FIELDS = [
    "fold", "train_start", "train_end", "val_end", "test_end", "family",
    "strategy", "params", "split", "mean_sharpe", "median_sharpe",
    "mean_total_return", "mean_cagr", "mean_max_drawdown", "mean_calmar",
    "mean_win_rate", "mean_num_trades", "mean_exposure", "positive_symbols",
    "symbol_count",
]


@dataclass(frozen=True)
class Fold:
    index: int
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
class FoldCandidateEvaluation:
    fold: Fold
    symbol_results: list[SymbolResult]
    aggregates: dict[str, dict[str, float | int]]


@dataclass
class RollingCandidateEvaluation:
    candidate: Candidate
    fold_results: list[FoldCandidateEvaluation]


@dataclass
class FoldSelection:
    family: str
    fold: Fold
    selected: Candidate | None
    aggregates: dict[str, dict[str, float | int]] | None
    shortlist: list[str]


def add_months(value: datetime, months: int) -> datetime:
    """Calendar-month arithmetic while preserving timezone and clamping the day."""
    if months == 0:
        return value
    total = value.year * 12 + (value.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def build_rolling_folds(
    data_start: datetime | str,
    data_end: datetime | str,
    *,
    train_months: int = 18,
    validation_months: int = 6,
    test_months: int = 6,
    step_months: int | None = None,
    anchored: bool = False,
) -> list[Fold]:
    """Build complete train/validation/test folds that end by `data_end`.

    In rolling mode the training window has fixed length and slides by
    `step_months`. In anchored mode training always starts at `data_start`
    and grows by `step_months` each fold. Only folds with a complete test
    window inside the data are returned.
    """
    if train_months < 1 or validation_months < 1 or test_months < 1:
        raise ValueError("train, validation, and test months must all be >= 1")
    step = test_months if step_months is None else step_months
    if step < 1:
        raise ValueError("step_months must be >= 1")

    start = parse_time(data_start)
    end = parse_time(data_end)
    if end <= start:
        raise ValueError("data_end must be later than data_start")

    folds: list[Fold] = []
    offset = 0
    while offset < 1000:
        if anchored:
            train_start = start
            train_end = add_months(start, train_months + offset)
        else:
            train_start = add_months(start, offset)
            train_end = add_months(train_start, train_months)
        val_end = add_months(train_end, validation_months)
        test_end = add_months(val_end, test_months)
        if test_end > end:
            break
        folds.append(Fold(len(folds) + 1, train_start, train_end, val_end, test_end))
        offset += step
    return folds


def evaluate_rolling_candidates(
    bars_by_symbol: dict[str, Sequence[Bar]],
    candidates: Iterable[Candidate],
    folds: Sequence[Fold],
    *,
    periods_per_year: float = PERIODS_PER_YEAR["H1"],
) -> list[RollingCandidateEvaluation]:
    """Evaluate every candidate across every fold, reusing signals per instrument."""
    if not folds:
        return []
    times_by_symbol = {
        instrument: [bar.time for bar in bars]
        for instrument, bars in bars_by_symbol.items()
    }

    results: list[RollingCandidateEvaluation] = []
    for candidate in candidates:
        fold_symbol_rows: dict[int, list[SymbolResult]] = {
            fold.index: [] for fold in folds
        }
        for instrument, bars in bars_by_symbol.items():
            signals = candidate.signal_fn(bars)
            times = times_by_symbol[instrument]
            for fold in folds:
                metrics: dict[str, dict[str, float | int]] = {}
                for split_name, (start, end) in fold.periods().items():
                    lo = bisect.bisect_left(times, start)
                    hi = bisect.bisect_left(times, end)
                    result = run_backtest(
                        bars, signals, lo, hi, periods_per_year=periods_per_year,
                    )
                    metrics[split_name] = compute_metrics(result)
                fold_symbol_rows[fold.index].append(SymbolResult(instrument, metrics))

        fold_results: list[FoldCandidateEvaluation] = []
        for fold in folds:
            symbol_results = fold_symbol_rows[fold.index]
            aggregates = {
                split_name: aggregate_metrics(symbol_results, split_name)
                for split_name in SPLIT_NAMES
            }
            fold_results.append(FoldCandidateEvaluation(fold, symbol_results, aggregates))
        results.append(RollingCandidateEvaluation(candidate, fold_results))
    return results


def select_rolling_by_family(
    evaluations: Sequence[RollingCandidateEvaluation],
    folds: Sequence[Fold],
    *,
    shortlist_size: int = 3,
) -> dict[str, list[FoldSelection]]:
    """Apply the train-shortlist / validation-selection rule independently per fold."""
    selections: dict[str, list[FoldSelection]] = {}
    by_candidate_fold = {
        (evaluation.candidate.label, fold_result.fold.index): fold_result
        for evaluation in evaluations
        for fold_result in evaluation.fold_results
    }

    for fold in folds:
        grouped: dict[str, list[tuple[Candidate, FoldCandidateEvaluation]]] = {}
        for evaluation in evaluations:
            fold_result = by_candidate_fold.get((evaluation.candidate.label, fold.index))
            if fold_result is None:
                continue
            grouped.setdefault(evaluation.candidate.family, []).append(
                (evaluation.candidate, fold_result)
            )

        for family, items in sorted(grouped.items()):
            ranked = sorted(
                items,
                key=lambda item: (
                    float(item[1].aggregates["train"].get("mean_sharpe", 0.0)),
                    float(item[1].aggregates["train"].get("mean_total_return", 0.0)),
                    item[0].label,
                ),
                reverse=True,
            )
            shortlist = ranked[:shortlist_size]
            eligible = [
                item for item in shortlist
                if float(item[1].aggregates["train"].get("mean_sharpe", 0.0)) > 0.0
            ]
            selected = None
            if eligible:
                selected = max(
                    eligible,
                    key=lambda item: (
                        float(item[1].aggregates["validation"].get("mean_sharpe", 0.0)),
                        float(item[1].aggregates["train"].get("mean_sharpe", 0.0)),
                        item[0].label,
                    ),
                )
            selections.setdefault(family, []).append(FoldSelection(
                family=family,
                fold=fold,
                selected=selected[0] if selected is not None else None,
                aggregates=selected[1].aggregates if selected is not None else None,
                shortlist=[item[0].label for item in shortlist],
            ))
    return selections


def _positive_fraction(aggregate: dict[str, float | int]) -> float:
    count = int(aggregate.get("symbol_count", 0))
    if count <= 0:
        return 0.0
    return float(aggregate.get("positive_symbols", 0)) / count


def summarize_family_selections(
    selections: dict[str, list[FoldSelection]],
) -> dict[str, dict[str, float | int | dict[str, int]]]:
    summaries: dict[str, dict[str, float | int | dict[str, int]]] = {}
    for family, rows in selections.items():
        selected_rows = [
            row for row in rows if row.selected is not None and row.aggregates is not None
        ]
        total = len(rows)
        if not selected_rows:
            summaries[family] = {
                "folds_total": total,
                "folds_selected": 0,
                "positive_validation_folds": 0,
                "positive_test_folds": 0,
                "mean_validation_sharpe": 0.0,
                "mean_train_sharpe": 0.0,
                "mean_test_sharpe": 0.0,
                "median_test_sharpe": 0.0,
                "min_test_sharpe": 0.0,
                "mean_test_return": 0.0,
                "mean_test_max_drawdown": 0.0,
                "mean_positive_symbol_ratio": 0.0,
                "mean_test_trades": 0.0,
                "selection_counts": {},
            }
            continue

        test_aggs = [row.aggregates["test"] for row in selected_rows]  # type: ignore[index]
        val_aggs = [row.aggregates["validation"] for row in selected_rows]  # type: ignore[index]
        train_aggs = [row.aggregates["train"] for row in selected_rows]  # type: ignore[index]
        test_sharpes = [float(row.get("mean_sharpe", 0.0)) for row in test_aggs]
        summaries[family] = {
            "folds_total": total,
            "folds_selected": len(selected_rows),
            "positive_validation_folds": sum(
                1 for row in val_aggs if float(row.get("mean_sharpe", 0.0)) > 0.0
            ),
            "positive_test_folds": sum(
                1 for row in test_aggs if float(row.get("mean_total_return", 0.0)) > 0.0
            ),
            "mean_validation_sharpe": mean(
                float(row.get("mean_sharpe", 0.0)) for row in val_aggs
            ),
            "mean_train_sharpe": mean(
                float(row.get("mean_sharpe", 0.0)) for row in train_aggs
            ),
            "mean_test_sharpe": mean(test_sharpes),
            "median_test_sharpe": median(test_sharpes),
            "min_test_sharpe": min(test_sharpes),
            "mean_test_return": mean(
                float(row.get("mean_total_return", 0.0)) for row in test_aggs
            ),
            "mean_test_max_drawdown": mean(
                float(row.get("mean_max_drawdown", 0.0)) for row in test_aggs
            ),
            "mean_positive_symbol_ratio": mean(
                _positive_fraction(row) for row in test_aggs
            ),
            "mean_test_trades": mean(
                float(row.get("mean_num_trades", 0.0)) for row in test_aggs
            ),
            "selection_counts": dict(Counter(
                row.selected.name for row in selected_rows if row.selected is not None
            )),
        }
    return summaries


def summarize_candidate_folds(evaluation: RollingCandidateEvaluation) -> dict[str, float | int]:
    test_aggs = [result.aggregates["test"] for result in evaluation.fold_results]
    val_aggs = [result.aggregates["validation"] for result in evaluation.fold_results]
    if not test_aggs:
        return {
            "folds_total": 0, "positive_validation_folds": 0, "positive_test_folds": 0,
            "mean_validation_sharpe": 0.0, "mean_test_sharpe": 0.0,
            "median_test_sharpe": 0.0, "min_test_sharpe": 0.0,
            "mean_test_return": 0.0, "mean_test_max_drawdown": 0.0,
            "mean_positive_symbol_ratio": 0.0, "mean_test_trades": 0.0,
        }
    test_sharpes = [float(row.get("mean_sharpe", 0.0)) for row in test_aggs]
    return {
        "folds_total": len(test_aggs),
        "positive_validation_folds": sum(
            1 for row in val_aggs if float(row.get("mean_sharpe", 0.0)) > 0.0
        ),
        "positive_test_folds": sum(
            1 for row in test_aggs if float(row.get("mean_total_return", 0.0)) > 0.0
        ),
        "mean_validation_sharpe": mean(
            float(row.get("mean_sharpe", 0.0)) for row in val_aggs
        ),
        "mean_test_sharpe": mean(test_sharpes),
        "median_test_sharpe": median(test_sharpes),
        "min_test_sharpe": min(test_sharpes),
        "mean_test_return": mean(
            float(row.get("mean_total_return", 0.0)) for row in test_aggs
        ),
        "mean_test_max_drawdown": mean(
            float(row.get("mean_max_drawdown", 0.0)) for row in test_aggs
        ),
        "mean_positive_symbol_ratio": mean(
            _positive_fraction(row) for row in test_aggs
        ),
        "mean_test_trades": mean(
            float(row.get("mean_num_trades", 0.0)) for row in test_aggs
        ),
    }


def write_rolling_grid_csv(
    evaluations: Sequence[RollingCandidateEvaluation], path: Path,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=ROLLING_GRID_FIELDS)
        writer.writeheader()
        for evaluation in evaluations:
            for fold_result in evaluation.fold_results:
                fold = fold_result.fold
                for split_name in SPLIT_NAMES:
                    agg = fold_result.aggregates[split_name]
                    writer.writerow({
                        "fold": fold.index,
                        "train_start": format_time(fold.train_start),
                        "train_end": format_time(fold.train_end),
                        "val_end": format_time(fold.val_end),
                        "test_end": format_time(fold.test_end),
                        "family": evaluation.candidate.family,
                        "strategy": evaluation.candidate.name,
                        "params": str(evaluation.candidate.params),
                        "split": split_name,
                        **{
                            key: agg.get(key, 0.0)
                            for key in ROLLING_GRID_FIELDS[9:]
                        },
                    })


def write_rolling_selected_csv(
    selections: dict[str, list[FoldSelection]], path: Path,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "fold", "train_start", "train_end", "val_end", "test_end", "family",
        "strategy", "params", "train_sharpe", "validation_sharpe", "test_sharpe",
        "test_return", "test_max_drawdown", "test_positive_symbols",
        "test_symbol_count", "test_trades", "shortlist",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for family, rows in selections.items():
            for selection in rows:
                fold = selection.fold
                row = {
                    "fold": fold.index,
                    "train_start": format_time(fold.train_start),
                    "train_end": format_time(fold.train_end),
                    "val_end": format_time(fold.val_end),
                    "test_end": format_time(fold.test_end),
                    "family": family,
                    "strategy": "",
                    "params": "",
                    "train_sharpe": "",
                    "validation_sharpe": "",
                    "test_sharpe": "",
                    "test_return": "",
                    "test_max_drawdown": "",
                    "test_positive_symbols": "",
                    "test_symbol_count": "",
                    "test_trades": "",
                    "shortlist": ";".join(selection.shortlist),
                }
                if selection.selected is not None and selection.aggregates is not None:
                    train = selection.aggregates["train"]
                    validation = selection.aggregates["validation"]
                    test = selection.aggregates["test"]
                    row.update({
                        "strategy": selection.selected.name,
                        "params": str(selection.selected.params),
                        "train_sharpe": train.get("mean_sharpe", 0.0),
                        "validation_sharpe": validation.get("mean_sharpe", 0.0),
                        "test_sharpe": test.get("mean_sharpe", 0.0),
                        "test_return": test.get("mean_total_return", 0.0),
                        "test_max_drawdown": test.get("mean_max_drawdown", 0.0),
                        "test_positive_symbols": test.get("positive_symbols", 0),
                        "test_symbol_count": test.get("symbol_count", 0),
                        "test_trades": test.get("mean_num_trades", 0.0),
                    })
                writer.writerow(row)


def write_rolling_reference_csv(
    reference: RollingCandidateEvaluation | None,
    benchmark: RollingCandidateEvaluation | None,
    path: Path,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "label", "family", "strategy", "fold", "split", "mean_sharpe",
        "mean_total_return", "mean_max_drawdown", "positive_symbols",
        "symbol_count", "mean_num_trades",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for evaluation in (item for item in (reference, benchmark) if item is not None):
            for fold_result in evaluation.fold_results:
                for split_name in SPLIT_NAMES:
                    agg = fold_result.aggregates[split_name]
                    writer.writerow({
                        "label": evaluation.candidate.label,
                        "family": evaluation.candidate.family,
                        "strategy": evaluation.candidate.name,
                        "fold": fold_result.fold.index,
                        "split": split_name,
                        "mean_sharpe": agg.get("mean_sharpe", 0.0),
                        "mean_total_return": agg.get("mean_total_return", 0.0),
                        "mean_max_drawdown": agg.get("mean_max_drawdown", 0.0),
                        "positive_symbols": agg.get("positive_symbols", 0),
                        "symbol_count": agg.get("symbol_count", 0),
                        "mean_num_trades": agg.get("mean_num_trades", 0.0),
                    })


def _pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def _num(value: float, digits: int = 2) -> str:
    if value == float("inf"):
        return "inf"
    return f"{value:.{digits}f}"


def _params_text(params: dict[str, int | float]) -> str:
    return ", ".join(f"{key}={value}" for key, value in sorted(params.items()))


def _selection_count_text(counts: dict[str, int]) -> str:
    if not counts:
        return "none"
    return ", ".join(f"{name} x{count}" for name, count in sorted(counts.items()))


def render_rolling_report(
    *,
    evaluations: Sequence[RollingCandidateEvaluation],
    selections: dict[str, list[FoldSelection]],
    folds: Sequence[Fold],
    bars_by_symbol: dict[str, Sequence[Bar]],
    timeframe: str,
    data_source: str,
    train_months: int,
    validation_months: int,
    test_months: int,
    step_months: int,
    anchored: bool,
    reference: RollingCandidateEvaluation | None = None,
    benchmark: RollingCandidateEvaluation | None = None,
) -> str:
    all_bars = [bar for bars in bars_by_symbol.values() for bar in bars]
    actual_start = min((bar.time for bar in all_bars), default=folds[0].train_start if folds else None)
    actual_end = max((bar.time for bar in all_bars), default=folds[-1].test_end if folds else None)
    mode = "anchored" if anchored else "rolling (fixed-length training window)"
    summaries = summarize_family_selections(selections)

    lines: list[str] = [
        "# SmartTrader Rolling Walk-Forward Validation Report",
        "",
        "## Data and methodology",
        "",
        f"- Data source: {data_source}",
        f"- Instruments: {', '.join(bars_by_symbol)}",
        f"- Timeframe: {timeframe}; total bars: {len(all_bars)}; "
        f"actual range: {format_time(actual_start)} ~ {format_time(actual_end)}",
        f"- Folding mode: {mode}",
        f"- Windows: train={train_months} months, validation={validation_months} months, "
        f"test={test_months} months, step={step_months} months",
        f"- Complete folds: {len(folds)}; only folds whose full test window fits inside "
        "the available data are included.",
        "- Execution: signals are computed from the close price and filled at the next bar's "
        "open; there is no lookahead.",
        "- Costs: bid/ask spread at the bar open, charged as half the spread per unit of "
        "position change; commission, overnight swap, slippage, and liquidity impact are not "
        "modeled.",
        "- Returns are equal-weighted averages across instruments, not a portfolio equity curve; "
        "Sharpe and volatility use 252 trading sessions/year.",
        "",
        "### Fold windows",
        "",
        "| Fold | Train | Validation | Test |",
        "|---|---|---|---|",
    ]
    for fold in folds:
        lines.append(
            f"| {fold.index} | [{format_time(fold.train_start)}, {format_time(fold.train_end)}) | "
            f"[{format_time(fold.train_end)}, {format_time(fold.val_end)}) | "
            f"[{format_time(fold.val_end)}, {format_time(fold.test_end)}) |"
        )

    lines.extend([
        "",
        "### Selection rule",
        "",
        "Within each family and each fold, candidates are ranked by training cross-instrument "
        "mean Sharpe; the top 3 form the shortlist. Among shortlist candidates with positive "
        "training Sharpe, the highest validation mean Sharpe is selected. The test window is "
        "evaluated once after selection and is never used to choose or tune parameters. "
        "Parameters can therefore change from fold to fold.",
        "",
        "## Selected strategy by fold and family",
        "",
        "| Fold | Family | Strategy | Params | Train Sharpe | Val Sharpe | Test Sharpe | "
        "Test mean return | Test max drawdown | Test positive symbols | Test trades |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for family in sorted(selections):
        for selection in selections[family]:
            fold = selection.fold
            if selection.selected is None or selection.aggregates is None:
                lines.append(f"| {fold.index} | {family} | — | — | — | — | — | — | — | — | — |")
                continue
            train = selection.aggregates["train"]
            validation = selection.aggregates["validation"]
            test = selection.aggregates["test"]
            lines.append(
                f"| {fold.index} | {family} | {selection.selected.name} | "
                f"{_params_text(selection.selected.params)} | "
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
        "## Family stability across folds",
        "",
        "| Family | Folds selected | Positive validation folds | Positive test folds | "
        "Mean test Sharpe | Median test Sharpe | Mean test return | Mean test max drawdown | "
        "Mean positive symbols | Selection counts |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for family in sorted(summaries):
        summary = summaries[family]
        lines.append(
            f"| {family} | {int(summary['folds_selected'])}/{int(summary['folds_total'])} | "
            f"{int(summary['positive_validation_folds'])}/{int(summary['folds_selected'])} | "
            f"{int(summary['positive_test_folds'])}/{int(summary['folds_selected'])} | "
            f"{_num(float(summary['mean_test_sharpe']))} | "
            f"{_num(float(summary['median_test_sharpe']))} | "
            f"{_pct(float(summary['mean_test_return']))} | "
            f"{_pct(float(summary['mean_test_max_drawdown']))} | "
            f"{_pct(float(summary['mean_positive_symbol_ratio']))} | "
            f"{_selection_count_text(summary['selection_counts'])} |"
        )

    if reference is not None:
        ref_summary = summarize_candidate_folds(reference)
        lines.extend([
            "",
            f"## Fixed reference strategy: {reference.candidate.label}",
            "",
            "The reference is evaluated on every fold's test window without reselecting parameters "
            "so its stability can be compared with the per-fold selection rule.",
            "",
            "| Fold | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | "
            "Test max drawdown | Test positive symbols | Test trades |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for fold_result in reference.fold_results:
            train = fold_result.aggregates["train"]
            validation = fold_result.aggregates["validation"]
            test = fold_result.aggregates["test"]
            lines.append(
                f"| {fold_result.fold.index} | "
                f"{_num(float(train['mean_sharpe']))} | "
                f"{_num(float(validation['mean_sharpe']))} | "
                f"{_num(float(test['mean_sharpe']))} | "
                f"{_pct(float(test['mean_total_return']))} | "
                f"{_pct(float(test['mean_max_drawdown']))} | "
                f"{int(test['positive_symbols'])}/{int(test['symbol_count'])} | "
                f"{_num(float(test['mean_num_trades']), 1)} |"
            )
        lines.append(
            f"\nReference summary: mean test Sharpe {_num(float(ref_summary['mean_test_sharpe']))}, "
            f"positive test folds {int(ref_summary['positive_test_folds'])}/{int(ref_summary['folds_total'])}, "
            f"mean test return {_pct(float(ref_summary['mean_test_return']))}, "
            f"mean test max drawdown {_pct(float(ref_summary['mean_test_max_drawdown']))}, "
            f"mean positive symbols {_pct(float(ref_summary['mean_positive_symbol_ratio']))}."
        )

    if benchmark is not None:
        bench_summary = summarize_candidate_folds(benchmark)
        lines.extend([
            "",
            "## Buy-and-hold benchmark",
            "",
            "| Fold | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols |",
            "|---|---:|---:|---:|---:|",
        ])
        for fold_result in benchmark.fold_results:
            test = fold_result.aggregates["test"]
            lines.append(
                f"| {fold_result.fold.index} | "
                f"{_num(float(test['mean_sharpe']))} | "
                f"{_pct(float(test['mean_total_return']))} | "
                f"{_pct(float(test['mean_max_drawdown']))} | "
                f"{int(test['positive_symbols'])}/{int(test['symbol_count'])} |"
            )
        lines.append(
            f"\nBenchmark summary: mean test Sharpe {_num(float(bench_summary['mean_test_sharpe']))}, "
            f"positive test folds {int(bench_summary['positive_test_folds'])}/{int(bench_summary['folds_total'])}, "
            f"mean test return {_pct(float(bench_summary['mean_test_return']))}, "
            f"mean test max drawdown {_pct(float(bench_summary['mean_test_max_drawdown']))}."
        )

    lines.extend([
        "",
        "## Interpretation and risk boundaries",
        "",
        "- The rolling selection result is the actual deployable research estimate: parameters "
        "are chosen only from data available before each test window.",
        "- Parameters may change across folds; selection counts show how often each parameter "
        "set wins. A family with a positive mean across folds but unstable selection is weaker "
        "evidence than a consistently selected parameter set.",
        "- Fold windows partially reuse earlier data for later training windows; test windows are "
        "non-overlapping only when the step is at least the test length. Results are still "
        "subject to multiple testing across candidates, families, and instruments.",
        "- The backtest does not model overnight swap, commission, slippage, gaps, volatility-based "
        "position sizing, or portfolio correlation/drawdown limits. Treat these results as "
        "research signals, not a promise of returns or a basis for live trading.",
        "",
    ])
    return "\n".join(lines)
