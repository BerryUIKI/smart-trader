from __future__ import annotations

import csv
import json
import math
import random
from datetime import datetime, timedelta, timezone

import pytest

from smart_trader.intelligence.features import (
    FEATURE_NAMES,
    build_feature_rows,
    label_for_index,
    training_samples,
)
from smart_trader.intelligence.ml import (
    LogisticModel,
    ModelRegistry,
    evaluate_model,
    generate_signals,
    render_ml_report,
    render_walk_forward_report,
    select_confidence_threshold,
    train_and_evaluate,
    train_model,
    walk_forward,
    write_ml_summary_csv,
    write_walk_forward_csv,
)
from smart_trader.research.data import Bar
from smart_trader.research.rolling import build_rolling_folds
from smart_trader.research.search import SplitBounds

START = datetime(2022, 12, 1, tzinfo=timezone.utc)


def make_bars(count=260, *, step_hours=4, seed=7, spread=0.00004) -> list[Bar]:
    rng = random.Random(seed)
    price = 100.0
    bars: list[Bar] = []
    momentum = 0.0
    for i in range(count):
        momentum = 0.75 * momentum + rng.gauss(0.0, 0.0015)
        open_price = price
        close_price = max(1.0, price * (1.0 + momentum))
        high = max(open_price, close_price) * (1.0 + abs(rng.gauss(0.0, 0.0008)))
        low = min(open_price, close_price) * (1.0 - abs(rng.gauss(0.0, 0.0008)))
        mid = (open_price + close_price) / 2.0
        bars.append(Bar(
            time=START + timedelta(hours=step_hours * i),
            open=mid,
            high=high,
            low=low,
            close=close_price,
            volume=1000.0 + abs(rng.gauss(0.0, 200.0)),
            bid_open=mid * (1.0 - spread / 2.0),
            ask_open=mid * (1.0 + spread / 2.0),
        ))
        price = close_price
    return bars


def test_features_are_causal_and_correctly_sized():
    bars = make_bars(140)
    full = build_feature_rows(bars)
    assert len(full) == len(bars)
    assert all(row is None for row in full[:49])
    assert all(row is not None and len(row) == len(FEATURE_NAMES) for row in full[50:])
    for index in (55, 80, 120):
        prefix_rows = build_feature_rows(bars[:index + 1])
        assert prefix_rows[index] == full[index]


def test_labels_and_training_samples_stay_inside_the_window():
    bars = make_bars(120)
    rows = build_feature_rows(bars)
    assert label_for_index(bars, 110, horizon=1) in (-1, 0, 1)
    assert label_for_index(bars, 119, horizon=1) is None
    samples = training_samples(bars, 0, 90, horizon=2, feature_rows=rows)
    assert samples
    last_index_with_row = max(i for i in range(90) if rows[i] is not None)
    # A horizon-2 label from index 88 reads bar 90, outside the window; index 87 is the last valid one.
    assert len(samples) <= last_index_with_row - 49
    expected = [
        i for i in range(90)
        if rows[i] is not None and i + 2 < 90
    ]
    assert len(samples) == len(expected)
    assert len(samples[0][0]) == len(FEATURE_NAMES)


def test_train_model_learns_and_serializes_roundtrip():
    bars = make_bars(300, seed=11)
    rows = build_feature_rows(bars)
    model, metadata = train_model(
        bars, 0, 220, horizon=1, label_threshold_bps=1.0, epochs=40,
        learning_rate=0.5, batch_size=64, l2=0.001, feature_rows=rows, now=123.0,
    )
    assert metadata["samples"] > 100
    assert metadata["trained_at"] == 123.0
    assert 0.2 <= metadata["train_log_loss"] <= 1.5
    assert model.feature_names == FEATURE_NAMES
    assert len(model.weights) == 3 and len(model.weights[0]) == len(FEATURE_NAMES)
    probabilities = model.predict_proba(rows[200])
    assert math.isclose(sum(probabilities), 1.0, rel_tol=1e-9)
    assert model.predict(rows[200], 0.0) in (-1, 0, 1)

    restored = LogisticModel.from_dict(json.loads(json.dumps(model.to_dict())))
    assert restored == model
    with pytest.raises(ValueError):
        LogisticModel.from_dict({"schema": "wrong"})
    with pytest.raises(ValueError):
        model.predict_proba([1.0, 2.0])
    with pytest.raises(ValueError, match="Not enough training samples"):
        train_model(bars, 0, 30, feature_rows=rows)


def test_train_model_rejects_not_enough_samples():
    bars = make_bars(60)
    with pytest.raises(ValueError):
        train_model(bars, 0, 60, min_samples=100)


def test_signals_threshold_selection_and_evaluation():
    bars = make_bars(280, seed=3)
    rows = build_feature_rows(bars)
    model, _ = train_model(
        bars, 0, 200, label_threshold_bps=1.0, epochs=25, batch_size=64,
        feature_rows=rows, now=50.0,
    )
    signals = generate_signals(bars, model, feature_rows=rows, confidence_threshold=0.4)
    assert len(signals) == len(bars)
    assert all(value in (-1.0, 0.0, 1.0) for value in signals)
    assert all(value == 0.0 for value in signals[:49])

    evaluation = evaluate_model(
        bars, model, 200, 280, periods_per_year=252.0 * 6, feature_rows=rows,
        confidence_threshold=0.4,
    )
    assert "sharpe" in evaluation["metrics"]
    assert evaluation["metrics"]["signal_bars"] >= 0
    assert evaluation["metrics"]["classification_accuracy"] is None or (
        0.0 <= evaluation["metrics"]["classification_accuracy"] <= 1.0
    )

    selection = select_confidence_threshold(
        bars, model, 200, 280, periods_per_year=252.0 * 6,
        thresholds=[0.4, 0.5, 0.6], min_trades=0, feature_rows=rows,
    )
    assert selection["threshold"] in (0.4, 0.5, 0.6)
    assert len(selection["grid"]) == 3
    assert selection["metrics"] == next(
        item["metrics"] for item in selection["grid"] if item["threshold"] == selection["threshold"]
    )


def test_train_and_evaluate_gating_and_promotion(tmp_path):
    bars = make_bars(320, seed=5)
    bounds = SplitBounds(
        train_start=bars[0].time,
        train_end=bars[200].time,
        val_end=bars[245].time,
        test_end=bars[-1].time + timedelta(hours=4),
    )
    relaxed = train_and_evaluate(
        bars, bounds, periods_per_year=252.0 * 6, label_threshold_bps=1.0,
        confidence_thresholds=(0.34, 0.45), min_trades=0, min_val_sharpe=-1e9,
        min_test_sharpe=-1e9, min_val_return=-1.0, min_test_return=-1.0,
        epochs=8, batch_size=64, now=100.0,
    )
    assert relaxed["accepted"] is True
    assert relaxed["rejection_reasons"] == []
    assert relaxed["threshold"] in (0.34, 0.45)
    assert relaxed["training"]["samples"] > 50
    assert relaxed["index_bounds"]["train"] == [0, 200]

    strict = train_and_evaluate(
        bars, bounds, periods_per_year=252.0 * 6, label_threshold_bps=1.0,
        confidence_thresholds=(0.34, 0.45), min_trades=100_000, epochs=3,
        batch_size=64, now=100.0,
    )
    assert strict["accepted"] is False
    assert any("trades" in reason for reason in strict["rejection_reasons"])

    registry = ModelRegistry(tmp_path / "models")
    path = registry.save(
        "eurusd", "H4", relaxed["model"],
        promotion={"validation": relaxed["validation_metrics"], "test": relaxed["test_metrics"]},
        now=200.0,
    )
    assert path.name == "EURUSD_H4_h1.json"
    loaded = registry.load("EURUSD", "H4")
    assert loaded == relaxed["model"]
    listed = registry.list_models()
    assert len(listed) == 1
    assert listed[0]["instrument"] == "EURUSD"
    assert listed[0]["timeframe"] == "H4"
    assert listed[0]["promotion"]["test"] == relaxed["test_metrics"]
    assert registry.load("EURUSD", "H1") is None
    with pytest.raises(ValueError):
        registry.save("../bad", "H4", relaxed["model"])


def test_walk_forward_and_reports(tmp_path):
    bars = make_bars(1900, seed=13)
    folds = build_rolling_folds(bars[0].time, bars[-1].time, train_months=2,
                                validation_months=1, test_months=1, step_months=1)
    assert len(folds) >= 2
    result = walk_forward(
        bars, folds, periods_per_year=252.0 * 6, label_threshold_bps=1.0,
        confidence_thresholds=(0.34,), min_trades=0, min_val_sharpe=-1e9,
        min_test_sharpe=-1e9, min_val_return=-1.0, min_test_return=-1.0,
        epochs=4, batch_size=128, now=300.0,
    )
    assert result["summary"]["folds"] == len(folds)
    assert result["summary"]["completed"] >= 1
    assert all(fold["test_metrics"] is not None for fold in result["folds"] if not fold["error"])

    combined = [{"instrument": "EURUSD", "timeframe": "H4", **result}]
    wf_report = render_walk_forward_report(
        combined, timeframe="H4", data_source="synthetic",
        generated_at="2026-12-23T00:00:00Z", horizon=1, label_threshold_bps=1.0,
    )
    assert "SmartTrader ML Walk-Forward Report" in wf_report
    assert "Per-instrument summary" in wf_report
    wf_csv = tmp_path / "wf.csv"
    write_walk_forward_csv(combined, wf_csv)
    with wf_csv.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(result["folds"])
    assert rows[0]["instrument"] == "EURUSD"

    # Fixed-split report/CSV using a quick gated evaluation.
    bounds = SplitBounds(
        train_start=bars[0].time, train_end=bars[600].time,
        val_end=bars[900].time, test_end=bars[-1].time + timedelta(hours=4),
    )
    evaluated = train_and_evaluate(
        bars, bounds, periods_per_year=252.0 * 6, label_threshold_bps=1.0,
        confidence_thresholds=(0.34,), min_trades=0, min_val_sharpe=-1e9,
        min_test_sharpe=-1e9, min_val_return=-1.0, min_test_return=-1.0,
        epochs=3, batch_size=128, now=400.0,
    )
    evaluated.update({"instrument": "EURUSD", "timeframe": "H4", "promoted": False})
    report = render_ml_report(
        [evaluated], timeframe="H4", data_source="synthetic", bounds=bounds,
        generated_at="2026-12-23T00:00:00Z", horizon=1, label_threshold_bps=1.0,
    )
    assert "SmartTrader ML Research Report" in report
    assert "Promotion gate" in report
    assert "EURUSD" in report
    csv_path = tmp_path / "ml.csv"
    write_ml_summary_csv([evaluated], csv_path)
    with csv_path.open(encoding="utf-8") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert len(csv_rows) == 1
    assert csv_rows[0]["instrument"] == "EURUSD"
