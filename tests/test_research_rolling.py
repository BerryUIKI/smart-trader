from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone

from smart_trader.research.data import Bar, parse_time
from smart_trader.research.rolling import (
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
from smart_trader.research.strategies import Candidate


def _bars() -> list[Bar]:
    start = datetime(2022, 12, 1, tzinfo=timezone.utc)
    price = 100.0
    bars: list[Bar] = []
    for day in range((datetime(2026, 12, 16, tzinfo=timezone.utc) - start).days + 1):
        open_price = price
        close_price = price * 1.0004
        mid = (open_price + close_price) / 2.0
        bars.append(Bar(
            time=start + timedelta(days=day),
            open=mid,
            high=close_price,
            low=open_price,
            close=close_price,
            volume=1.0,
            bid_open=open_price - 0.01,
            ask_open=open_price + 0.01,
        ))
        price = close_price
    return bars


def _constant(value: float):
    return lambda bars: [value] * len(bars)


def test_build_rolling_folds_generates_non_overlapping_test_windows() -> None:
    folds = build_rolling_folds(
        parse_time("2022-12-01T00:00:00Z"),
        parse_time("2026-12-16T00:00:00Z"),
    )
    assert [fold.index for fold in folds] == [1, 2, 3, 4]
    assert folds[0].train_start == parse_time("2022-12-01T00:00:00Z")
    assert folds[0].train_end == parse_time("2024-06-01T00:00:00Z")
    assert folds[0].val_end == parse_time("2024-12-01T00:00:00Z")
    assert folds[0].test_end == parse_time("2025-06-01T00:00:00Z")
    assert folds[3].train_start == parse_time("2024-06-01T00:00:00Z")
    assert folds[3].test_end == parse_time("2026-12-01T00:00:00Z")
    for current, following in zip(folds, folds[1:]):
        assert current.test_end == following.val_end


def test_anchored_folds_grow_training_window() -> None:
    start = parse_time("2022-12-01T00:00:00Z")
    folds = build_rolling_folds(start, parse_time("2026-12-16T00:00:00Z"), anchored=True)
    assert len(folds) == 4
    assert all(fold.train_start == start for fold in folds)
    assert [fold.train_end for fold in folds] == [
        parse_time("2024-06-01T00:00:00Z"),
        parse_time("2024-12-01T00:00:00Z"),
        parse_time("2025-06-01T00:00:00Z"),
        parse_time("2025-12-01T00:00:00Z"),
    ]


def test_build_rolling_folds_rejects_invalid_settings() -> None:
    start = parse_time("2022-12-01T00:00:00Z")
    end = parse_time("2026-12-16T00:00:00Z")
    try:
        build_rolling_folds(start, end, train_months=0)
    except ValueError as error:
        assert "train" in str(error)
    else:
        raise AssertionError("expected ValueError for zero training months")
    try:
        build_rolling_folds(end, start)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for reversed data range")


def test_rolling_evaluation_selection_and_report(tmp_path) -> None:
    bars_by_symbol = {"TEST": _bars()}
    folds = build_rolling_folds("2022-12-01T00:00:00Z", "2026-12-16T00:00:00Z")
    good = Candidate("trend_sma", "good", {"slow": 200}, _constant(1.0))
    flat = Candidate("trend_sma", "flat", {}, _constant(0.0))
    bad = Candidate("trend_sma", "bad", {}, _constant(-1.0))
    evaluations = evaluate_rolling_candidates(
        bars_by_symbol, [good, flat, bad], folds, periods_per_year=252.0,
    )
    selections = select_rolling_by_family(evaluations, folds)
    assert len(selections["trend_sma"]) == len(folds)
    assert all(row.selected is not None and row.selected.name == "good"
               for row in selections["trend_sma"])
    summaries = summarize_family_selections(selections)
    summary = summaries["trend_sma"]
    assert summary["folds_selected"] == len(folds)
    assert summary["positive_test_folds"] == len(folds)
    assert summary["selection_counts"] == {"good": len(folds)}

    good_eval = next(item for item in evaluations if item.candidate.name == "good")
    candidate_summary = summarize_candidate_folds(good_eval)
    assert candidate_summary["positive_test_folds"] == len(folds)
    assert candidate_summary["mean_test_sharpe"] > 0.0

    report = render_rolling_report(
        evaluations=evaluations,
        selections=selections,
        folds=folds,
        bars_by_symbol=bars_by_symbol,
        timeframe="D1",
        data_source="test source",
        train_months=18,
        validation_months=6,
        test_months=6,
        step_months=6,
        anchored=False,
        reference=good_eval,
        benchmark=evaluations[1],
    )
    assert "Rolling Walk-Forward Validation Report" in report
    assert "Fixed reference strategy: trend_sma/good" in report
    assert "Buy-and-hold benchmark" in report
    assert "good x4" in report

    grid_path = tmp_path / "rolling_grid.csv"
    selected_path = tmp_path / "rolling_selected.csv"
    reference_path = tmp_path / "rolling_reference.csv"
    write_rolling_grid_csv(evaluations, grid_path)
    write_rolling_selected_csv(selections, selected_path)
    write_rolling_reference_csv(good_eval, evaluations[1], reference_path)
    with grid_path.open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 3 * len(folds) * 3
    with selected_path.open(encoding="utf-8") as handle:
        selected_rows = list(csv.DictReader(handle))
        assert len(selected_rows) == len(folds)
        assert all(row["strategy"] == "good" for row in selected_rows)
    with reference_path.open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 2 * len(folds) * 3
