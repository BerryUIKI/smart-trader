"""Offline ML research pipeline: causal features, softmax logistic models, and walk-forward tests.

Everything here is standard-library-only. A model is promoted to the model registry
only when its validation and out-of-sample test gates both pass; rejected candidates
are reported but never saved. Costs match the research backtest (bid/ask spread at
the next bar open; swap, commission, and extra slippage are not modeled).
"""
from __future__ import annotations

import bisect
import csv
import json
import math
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean
from typing import Sequence

from ..research.backtest import BacktestResult, compute_metrics, run_backtest
from ..research.data import Bar, format_time
from .features import (
    CLASSES,
    FEATURE_NAMES,
    build_feature_rows,
    label_for_index,
    training_samples,
)

MODEL_SCHEMA = "smart-trader-logistic-v1"
_NAME_RE = re.compile(r"^[A-Z0-9._-]{1,32}$")
_TIMEFRAME_RE = re.compile(r"^[A-Z0-9]{1,4}$")


def _softmax(logits: Sequence[float]) -> list[float]:
    highest = max(logits)
    exps = [math.exp(value - highest) for value in logits]
    total = sum(exps)
    return [value / total for value in exps]


@dataclass(frozen=True)
class LogisticModel:
    """Multinomial logistic classifier with standardized features."""

    feature_names: tuple[str, ...]
    classes: tuple[int, ...]
    means: tuple[float, ...]
    stds: tuple[float, ...]
    weights: tuple[tuple[float, ...], ...]
    biases: tuple[float, ...]
    horizon: int = 1
    label_threshold_bps: float = 5.0
    confidence_threshold: float = 0.5

    def __post_init__(self) -> None:
        width = len(self.feature_names)
        if tuple(self.feature_names) != FEATURE_NAMES:
            raise ValueError("model feature names do not match the current feature schema")
        if tuple(self.classes) != CLASSES:
            raise ValueError("model classes must be (-1, 0, 1)")
        if len(self.means) != width or len(self.stds) != width:
            raise ValueError("model scaler length does not match feature count")
        if len(self.weights) != len(CLASSES) or any(len(row) != width for row in self.weights):
            raise ValueError("model weights shape does not match features/classes")
        if len(self.biases) != len(CLASSES):
            raise ValueError("model bias length does not match classes")
        if self.horizon < 1:
            raise ValueError("horizon must be >= 1")
        if not 0.0 <= self.confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0 and 1")

    def predict_proba(self, features: Sequence[float]) -> list[float]:
        if len(features) != len(self.feature_names):
            raise ValueError(
                f"expected {len(self.feature_names)} features, got {len(features)}"
            )
        normalized = [
            (float(value) - self.means[j]) / self.stds[j]
            for j, value in enumerate(features)
        ]
        logits = [
            self.biases[k] + sum(
                weight * value for weight, value in zip(self.weights[k], normalized)
            )
            for k in range(len(self.classes))
        ]
        return _softmax(logits)

    def predict(self, features: Sequence[float], confidence_threshold: float | None = None) -> int:
        threshold = self.confidence_threshold if confidence_threshold is None else float(confidence_threshold)
        probabilities = self.predict_proba(features)
        best = max(range(len(probabilities)), key=lambda k: probabilities[k])
        if probabilities[best] < threshold:
            return 0
        return int(self.classes[best])

    def to_dict(self) -> dict:
        return {
            "schema": MODEL_SCHEMA,
            "feature_names": list(self.feature_names),
            "classes": list(self.classes),
            "means": list(self.means),
            "stds": list(self.stds),
            "weights": [list(row) for row in self.weights],
            "biases": list(self.biases),
            "horizon": self.horizon,
            "label_threshold_bps": self.label_threshold_bps,
            "confidence_threshold": self.confidence_threshold,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LogisticModel":
        if not isinstance(data, dict) or data.get("schema") != MODEL_SCHEMA:
            raise ValueError("unsupported model schema")
        try:
            return cls(
                feature_names=tuple(str(item) for item in data["feature_names"]),
                classes=tuple(int(item) for item in data["classes"]),
                means=tuple(float(item) for item in data["means"]),
                stds=tuple(float(item) for item in data["stds"]),
                weights=tuple(tuple(float(item) for item in row) for row in data["weights"]),
                biases=tuple(float(item) for item in data["biases"]),
                horizon=int(data.get("horizon", 1)),
                label_threshold_bps=float(data.get("label_threshold_bps", 5.0)),
                confidence_threshold=float(data.get("confidence_threshold", 0.5)),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"invalid model data: {error}") from None


def train_model(
    bars: Sequence[Bar],
    start_idx: int,
    end_idx: int,
    *,
    horizon: int = 1,
    label_threshold_bps: float = 5.0,
    confidence_threshold: float = 0.5,
    epochs: int = 60,
    learning_rate: float = 0.5,
    batch_size: int = 256,
    l2: float = 0.001,
    min_samples: int = 30,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
    now: float | None = None,
) -> tuple[LogisticModel, dict]:
    if epochs < 1 or learning_rate <= 0.0 or batch_size < 1 or l2 < 0.0:
        raise ValueError("invalid training hyperparameters")
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    samples = training_samples(
        bars, start_idx, end_idx,
        horizon=horizon, label_threshold_bps=label_threshold_bps, feature_rows=rows,
    )
    if len(samples) < min_samples:
        raise ValueError(
            f"Not enough training samples: {len(samples)} < {min_samples} "
            f"(need at least {max(50, min_samples)} warm-up bars before the training window)"
        )

    width = len(FEATURE_NAMES)
    count = len(samples)
    means = [
        sum(sample[0][j] for sample in samples) / count for j in range(width)
    ]
    stds: list[float] = []
    for j in range(width):
        variance = sum((sample[0][j] - means[j]) ** 2 for sample in samples) / count
        std = math.sqrt(max(0.0, variance))
        stds.append(std if std > 1e-12 else 1.0)

    xs = [
        [(sample[0][j] - means[j]) / stds[j] for j in range(width)]
        for sample in samples
    ]
    class_index = {label: k for k, label in enumerate(CLASSES)}
    ys = [class_index[sample[1]] for sample in samples]

    weights = [[0.0] * width for _ in CLASSES]
    biases = [0.0] * len(CLASSES)
    class_count = len(CLASSES)

    for _ in range(int(epochs)):
        for batch_start in range(0, count, int(batch_size)):
            batch_x = xs[batch_start:batch_start + int(batch_size)]
            batch_y = ys[batch_start:batch_start + int(batch_size)]
            size = len(batch_x)
            if size == 0:
                continue
            grad_w = [[0.0] * width for _ in range(class_count)]
            grad_b = [0.0] * class_count
            for vector, target in zip(batch_x, batch_y):
                logits = [
                    biases[k] + sum(weights[k][j] * vector[j] for j in range(width))
                    for k in range(class_count)
                ]
                probabilities = _softmax(logits)
                for k in range(class_count):
                    diff = probabilities[k] - (1.0 if k == target else 0.0)
                    grad_b[k] += diff
                    row = grad_w[k]
                    for j in range(width):
                        row[j] += diff * vector[j]
            for k in range(class_count):
                biases[k] -= learning_rate * (grad_b[k] / size)
                weight_row = weights[k]
                gradient_row = grad_w[k]
                for j in range(width):
                    weight_row[j] -= learning_rate * (
                        gradient_row[j] / size + l2 * weight_row[j]
                    )

    losses: list[float] = []
    for vector, target in zip(xs, ys):
        logits = [
            biases[k] + sum(weights[k][j] * vector[j] for j in range(width))
            for k in range(class_count)
        ]
        probabilities = _softmax(logits)
        losses.append(-math.log(max(probabilities[target], 1e-12)))
    metadata = {
        "samples": count,
        "class_counts": {
            str(label): ys.count(class_index[label]) for label in CLASSES
        },
        "train_log_loss": sum(losses) / len(losses),
        "epochs": int(epochs),
        "learning_rate": float(learning_rate),
        "batch_size": int(batch_size),
        "l2": float(l2),
        "trained_at": time.time() if now is None else now,
    }
    model = LogisticModel(
        feature_names=FEATURE_NAMES,
        classes=CLASSES,
        means=tuple(means),
        stds=tuple(stds),
        weights=tuple(tuple(row) for row in weights),
        biases=tuple(biases),
        horizon=horizon,
        label_threshold_bps=float(label_threshold_bps),
        confidence_threshold=float(confidence_threshold),
    )
    return model, metadata


def generate_signals(
    bars: Sequence[Bar],
    model: LogisticModel,
    *,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
    confidence_threshold: float | None = None,
) -> list[float]:
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    threshold = (
        model.confidence_threshold
        if confidence_threshold is None
        else float(confidence_threshold)
    )
    signals: list[float] = []
    for i in range(len(bars)):
        row = rows[i] if i < len(rows) else None
        signals.append(0.0 if row is None else float(model.predict(row, threshold)))
    return signals


def evaluate_model(
    bars: Sequence[Bar],
    model: LogisticModel,
    start_idx: int,
    end_idx: int,
    *,
    periods_per_year: float,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
    confidence_threshold: float | None = None,
) -> dict:
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    threshold = (
        model.confidence_threshold
        if confidence_threshold is None
        else float(confidence_threshold)
    )
    signals = generate_signals(
        bars, model, feature_rows=rows, confidence_threshold=threshold,
    )
    result: BacktestResult = run_backtest(
        bars, signals, start_idx, end_idx, periods_per_year=periods_per_year,
    )
    metrics: dict[str, float | int | None] = dict(compute_metrics(result))
    correct = 0
    labeled = 0
    for i in range(max(0, int(start_idx)), min(len(bars), int(end_idx))):
        if i + model.horizon >= len(bars) or i >= len(rows):
            continue
        row = rows[i]
        if row is None:
            continue
        label = label_for_index(
            bars, i, horizon=model.horizon, label_threshold_bps=model.label_threshold_bps,
        )
        if label is None:
            continue
        labeled += 1
        if model.predict(row, 0.0) == label:
            correct += 1
    metrics["classification_accuracy"] = (correct / labeled) if labeled else None
    metrics["signal_bars"] = sum(
        1 for value in signals[max(0, int(start_idx)):min(len(bars), int(end_idx))]
        if value != 0.0
    )
    return {"metrics": metrics, "signals": signals}


def select_confidence_threshold(
    bars: Sequence[Bar],
    model: LogisticModel,
    start_idx: int,
    end_idx: int,
    *,
    periods_per_year: float,
    thresholds: Sequence[float],
    min_trades: int,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
) -> dict:
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    unique = sorted({float(value) for value in thresholds if 0.0 <= float(value) <= 1.0})
    if not unique:
        raise ValueError("at least one confidence threshold between 0 and 1 is required")
    grid: list[dict] = []
    for threshold in unique:
        evaluated = evaluate_model(
            bars, model, start_idx, end_idx,
            periods_per_year=periods_per_year, feature_rows=rows,
            confidence_threshold=threshold,
        )
        grid.append({"threshold": threshold, "metrics": evaluated["metrics"]})
    eligible = [
        item for item in grid
        if int(item["metrics"].get("num_trades", 0) or 0) >= min_trades
    ] or grid
    best = max(
        eligible,
        key=lambda item: (
            float(item["metrics"].get("sharpe", 0.0) or 0.0),
            float(item["metrics"].get("total_return", 0.0) or 0.0),
            -float(item["threshold"]),
        ),
    )
    return {"threshold": float(best["threshold"]), "metrics": best["metrics"], "grid": grid}


def _acceptance_reasons(
    validation_metrics: dict,
    test_metrics: dict,
    *,
    min_trades: int,
    min_val_sharpe: float,
    min_test_sharpe: float,
    min_val_return: float,
    min_test_return: float,
) -> list[str]:
    reasons: list[str] = []
    if int(validation_metrics.get("num_trades", 0) or 0) < min_trades:
        reasons.append(
            f"validation trades {int(validation_metrics.get('num_trades', 0) or 0)} < {min_trades}"
        )
    if float(validation_metrics.get("sharpe", 0.0) or 0.0) <= min_val_sharpe:
        reasons.append(
            f"validation Sharpe {float(validation_metrics.get('sharpe', 0.0) or 0.0):.2f} "
            f"<= {min_val_sharpe:.2f}"
        )
    if float(validation_metrics.get("total_return", 0.0) or 0.0) <= min_val_return:
        reasons.append(
            f"validation return {float(validation_metrics.get('total_return', 0.0) or 0.0) * 100:.1f}% "
            f"<= {min_val_return * 100:.1f}%"
        )
    if int(test_metrics.get("num_trades", 0) or 0) < min_trades:
        reasons.append(
            f"test trades {int(test_metrics.get('num_trades', 0) or 0)} < {min_trades}"
        )
    if float(test_metrics.get("sharpe", 0.0) or 0.0) <= min_test_sharpe:
        reasons.append(
            f"test Sharpe {float(test_metrics.get('sharpe', 0.0) or 0.0):.2f} "
            f"<= {min_test_sharpe:.2f}"
        )
    if float(test_metrics.get("total_return", 0.0) or 0.0) <= min_test_return:
        reasons.append(
            f"test return {float(test_metrics.get('total_return', 0.0) or 0.0) * 100:.1f}% "
            f"<= {min_test_return * 100:.1f}%"
        )
    return reasons


def train_and_evaluate(
    bars: Sequence[Bar],
    bounds,
    *,
    periods_per_year: float,
    horizon: int = 1,
    label_threshold_bps: float = 5.0,
    confidence_thresholds: Sequence[float] = (0.4, 0.5, 0.6),
    min_trades: int = 5,
    min_val_sharpe: float = 0.0,
    min_test_sharpe: float = 0.0,
    min_val_return: float = 0.0,
    min_test_return: float = 0.0,
    epochs: int = 60,
    learning_rate: float = 0.5,
    batch_size: int = 256,
    l2: float = 0.001,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
    now: float | None = None,
) -> dict:
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    times = [bar.time for bar in bars]
    train_lo = bisect.bisect_left(times, bounds.train_start)
    train_hi = bisect.bisect_left(times, bounds.train_end)
    val_lo = train_hi
    val_hi = bisect.bisect_left(times, bounds.val_end)
    test_lo = val_hi
    test_hi = bisect.bisect_left(times, bounds.test_end)
    if not (train_hi > train_lo and val_hi > val_lo and test_hi > test_lo):
        raise ValueError("train, validation, and test windows must each contain bars")

    base_model, training = train_model(
        bars, train_lo, train_hi,
        horizon=horizon, label_threshold_bps=label_threshold_bps,
        epochs=epochs, learning_rate=learning_rate, batch_size=batch_size, l2=l2,
        feature_rows=rows, now=now,
    )
    selection = select_confidence_threshold(
        bars, base_model, val_lo, val_hi,
        periods_per_year=periods_per_year, thresholds=confidence_thresholds,
        min_trades=min_trades, feature_rows=rows,
    )
    threshold = float(selection["threshold"])
    model = replace(base_model, confidence_threshold=threshold)
    validation_metrics = selection["metrics"]
    test_metrics = evaluate_model(
        bars, model, test_lo, test_hi,
        periods_per_year=periods_per_year, feature_rows=rows,
        confidence_threshold=threshold,
    )["metrics"]
    train_metrics = evaluate_model(
        bars, model, train_lo, train_hi,
        periods_per_year=periods_per_year, feature_rows=rows,
        confidence_threshold=threshold,
    )["metrics"]
    reasons = _acceptance_reasons(
        validation_metrics, test_metrics,
        min_trades=min_trades, min_val_sharpe=min_val_sharpe,
        min_test_sharpe=min_test_sharpe, min_val_return=min_val_return,
        min_test_return=min_test_return,
    )
    return {
        "model": model,
        "threshold": threshold,
        "threshold_grid": selection["grid"],
        "training": training,
        "train_metrics": train_metrics,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "accepted": not reasons,
        "rejection_reasons": reasons,
        "index_bounds": {
            "train": [train_lo, train_hi],
            "validation": [val_lo, val_hi],
            "test": [test_lo, test_hi],
        },
    }


def walk_forward(
    bars: Sequence[Bar],
    folds: Sequence,
    *,
    periods_per_year: float,
    horizon: int = 1,
    label_threshold_bps: float = 5.0,
    confidence_thresholds: Sequence[float] = (0.4, 0.5, 0.6),
    min_trades: int = 5,
    min_val_sharpe: float = 0.0,
    min_test_sharpe: float = 0.0,
    min_val_return: float = 0.0,
    min_test_return: float = 0.0,
    epochs: int = 60,
    learning_rate: float = 0.5,
    batch_size: int = 256,
    l2: float = 0.001,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
    now: float | None = None,
) -> dict:
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    fold_results: list[dict] = []
    for fold in folds:
        entry = {
            "fold": int(fold.index),
            "train_start": format_time(fold.train_start),
            "train_end": format_time(fold.train_end),
            "val_end": format_time(fold.val_end),
            "test_end": format_time(fold.test_end),
        }
        try:
            evaluated = train_and_evaluate(
                bars, fold,
                periods_per_year=periods_per_year, horizon=horizon,
                label_threshold_bps=label_threshold_bps,
                confidence_thresholds=confidence_thresholds, min_trades=min_trades,
                min_val_sharpe=min_val_sharpe, min_test_sharpe=min_test_sharpe,
                min_val_return=min_val_return, min_test_return=min_test_return,
                epochs=epochs, learning_rate=learning_rate, batch_size=batch_size,
                l2=l2, feature_rows=rows, now=now,
            )
        except ValueError as error:
            entry.update({
                "accepted": False,
                "error": str(error),
                "rejection_reasons": [],
                "threshold": None,
                "training": None,
                "validation_metrics": None,
                "test_metrics": None,
            })
        else:
            entry.update({
                "accepted": evaluated["accepted"],
                "error": None,
                "threshold": evaluated["threshold"],
                "training": evaluated["training"],
                "validation_metrics": evaluated["validation_metrics"],
                "test_metrics": evaluated["test_metrics"],
                "rejection_reasons": evaluated["rejection_reasons"],
            })
        fold_results.append(entry)

    completed = [item for item in fold_results if not item.get("error")]
    test_rows = [item["test_metrics"] for item in completed if item.get("test_metrics")]
    summary = {
        "folds": len(fold_results),
        "completed": len(completed),
        "accepted": sum(1 for item in completed if item["accepted"]),
        "positive_test_folds": sum(
            1 for metrics in test_rows if float(metrics.get("total_return", 0.0) or 0.0) > 0.0
        ),
        "mean_test_sharpe": (
            mean(float(metrics.get("sharpe", 0.0) or 0.0) for metrics in test_rows)
            if test_rows else 0.0
        ),
        "mean_test_return": (
            mean(float(metrics.get("total_return", 0.0) or 0.0) for metrics in test_rows)
            if test_rows else 0.0
        ),
        "total_test_trades": sum(
            int(metrics.get("num_trades", 0) or 0) for metrics in test_rows
        ),
    }
    return {"folds": fold_results, "summary": summary}


class ModelRegistry:
    """Promoted model files stored as JSON. Only passing models should be saved here."""

    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    @staticmethod
    def _validate_names(instrument: str, timeframe: str) -> tuple[str, str]:
        symbol = str(instrument).upper()
        tf = str(timeframe).upper()
        if not _NAME_RE.fullmatch(symbol):
            raise ValueError(f"invalid instrument name: {instrument!r}")
        if not _TIMEFRAME_RE.fullmatch(tf):
            raise ValueError(f"invalid timeframe: {timeframe!r}")
        return symbol, tf

    def path_for(self, instrument: str, timeframe: str, horizon: int = 1) -> Path:
        symbol, tf = self._validate_names(instrument, timeframe)
        return self.directory / f"{symbol}_{tf}_h{int(horizon)}.json"

    def save(
        self,
        instrument: str,
        timeframe: str,
        model: LogisticModel,
        *,
        promotion: dict | None = None,
        now: float | None = None,
    ) -> Path:
        symbol, tf = self._validate_names(instrument, timeframe)
        path = self.path_for(symbol, tf, model.horizon)
        self.directory.mkdir(parents=True, exist_ok=True)
        now_ts = time.time() if now is None else now
        payload = model.to_dict()
        payload.update({
            "instrument": symbol,
            "timeframe": tf,
            "promoted_at": now_ts,
            "promotion": json.loads(json.dumps(promotion or {}, default=str)),
        })
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        temp.replace(path)
        return path

    @staticmethod
    def _read(path: Path) -> dict:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("model file must contain a JSON object")
        return data

    def load(self, instrument: str, timeframe: str, horizon: int = 1) -> LogisticModel | None:
        path = self.path_for(instrument, timeframe, horizon)
        if not path.exists():
            return None
        return LogisticModel.from_dict(self._read(path))

    def entry(self, instrument: str, timeframe: str, horizon: int = 1) -> dict | None:
        path = self.path_for(instrument, timeframe, horizon)
        if not path.exists():
            return None
        return self._read(path)

    def list_models(self) -> list[dict]:
        if not self.directory.exists():
            return []
        models: list[dict] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                data = self._read(path)
                model = LogisticModel.from_dict(data)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            promotion = data.get("promotion") if isinstance(data.get("promotion"), dict) else {}
            models.append({
                "instrument": data.get("instrument"),
                "timeframe": data.get("timeframe"),
                "horizon": model.horizon,
                "confidence_threshold": model.confidence_threshold,
                "label_threshold_bps": model.label_threshold_bps,
                "promoted_at": data.get("promoted_at"),
                "path": str(path),
                "promotion": promotion,
            })
        models.sort(key=lambda item: (
            str(item.get("instrument") or ""), str(item.get("timeframe") or ""),
            int(item.get("horizon") or 0),
        ))
        return models


def _pct(value, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{float(value) * 100:.{digits}f}%"


def _num(value, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}"


def _reasons_text(reasons: Sequence[str] | None) -> str:
    return "; ".join(reasons or []) or "—"


ML_SUMMARY_FIELDS = [
    "instrument", "timeframe", "threshold", "train_samples", "train_sharpe",
    "val_sharpe", "val_total_return", "val_trades", "test_sharpe",
    "test_total_return", "test_max_drawdown", "test_trades",
    "classification_accuracy", "accepted", "promoted", "rejection_reasons", "error",
]

ML_WALK_FORWARD_FIELDS = [
    "instrument", "timeframe", "fold", "train_end", "val_end", "test_end",
    "threshold", "train_samples", "val_sharpe", "val_total_return", "val_trades",
    "test_sharpe", "test_total_return", "test_max_drawdown", "test_trades",
    "accepted", "rejection_reasons", "error",
]


def write_ml_summary_csv(results: Sequence[dict], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=ML_SUMMARY_FIELDS)
        writer.writeheader()
        for result in results:
            validation = result.get("validation_metrics") or {}
            test = result.get("test_metrics") or {}
            training = result.get("training") or {}
            writer.writerow({
                "instrument": result.get("instrument"),
                "timeframe": result.get("timeframe"),
                "threshold": result.get("threshold"),
                "train_samples": training.get("samples"),
                "train_sharpe": (result.get("train_metrics") or {}).get("sharpe"),
                "val_sharpe": validation.get("sharpe"),
                "val_total_return": validation.get("total_return"),
                "val_trades": validation.get("num_trades"),
                "test_sharpe": test.get("sharpe"),
                "test_total_return": test.get("total_return"),
                "test_max_drawdown": test.get("max_drawdown"),
                "test_trades": test.get("num_trades"),
                "classification_accuracy": test.get("classification_accuracy"),
                "accepted": result.get("accepted"),
                "promoted": result.get("promoted", False),
                "rejection_reasons": _reasons_text(result.get("rejection_reasons")),
                "error": result.get("error"),
            })


def write_walk_forward_csv(results: Sequence[dict], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=ML_WALK_FORWARD_FIELDS)
        writer.writeheader()
        for result in results:
            for fold in result.get("folds") or []:
                validation = fold.get("validation_metrics") or {}
                test = fold.get("test_metrics") or {}
                training = fold.get("training") or {}
                writer.writerow({
                    "instrument": result.get("instrument"),
                    "timeframe": result.get("timeframe"),
                    "fold": fold.get("fold"),
                    "train_end": fold.get("train_end"),
                    "val_end": fold.get("val_end"),
                    "test_end": fold.get("test_end"),
                    "threshold": fold.get("threshold"),
                    "train_samples": training.get("samples"),
                    "val_sharpe": validation.get("sharpe"),
                    "val_total_return": validation.get("total_return"),
                    "val_trades": validation.get("num_trades"),
                    "test_sharpe": test.get("sharpe"),
                    "test_total_return": test.get("total_return"),
                    "test_max_drawdown": test.get("max_drawdown"),
                    "test_trades": test.get("num_trades"),
                    "accepted": fold.get("accepted"),
                    "rejection_reasons": _reasons_text(fold.get("rejection_reasons")),
                    "error": fold.get("error"),
                })


def _conventions_section(
    *, timeframe: str, data_source: str, horizon: int, label_threshold_bps: float,
) -> list[str]:
    return [
        "## Data, features, and model conventions",
        "",
        f"- Data source: {data_source}",
        f"- Timeframe: {timeframe}; features: {', '.join(FEATURE_NAMES)}",
        "- Features use only bars up to and including the decision bar; the research "
        "backtest executes each signal at the next bar open, so there is no lookahead.",
        f"- Label: sign of the forward close-to-close return over {horizon} bar(s), "
        f"with a neutral band of ±{label_threshold_bps:g} bps; samples whose label extends "
        "past the training window are excluded from training.",
        "- Model: per-instrument three-class softmax logistic regression on standardized "
        "features, trained deterministically in pure Python with L2 regularization. "
        "The confidence threshold is selected on the validation window and the test "
        "window is evaluated once.",
        "- Costs: bid/ask spread at the next bar open; swap, commission, and slippage "
        "beyond the quoted spread are not modeled.",
        "- Promotion gate: validation and test must each reach the minimum trade count, "
        "Sharpe, and total-return thresholds; only passing models are written to the "
        "model registry.",
        "",
    ]


def render_ml_report(
    results: Sequence[dict],
    *,
    timeframe: str,
    data_source: str,
    bounds,
    generated_at: str,
    horizon: int = 1,
    label_threshold_bps: float = 5.0,
) -> str:
    lines = [
        "# SmartTrader ML Research Report",
        "",
        f"Generated at {generated_at}.",
        "",
    ]
    lines.extend(_conventions_section(
        timeframe=timeframe, data_source=data_source, horizon=horizon,
        label_threshold_bps=label_threshold_bps,
    ))
    lines.extend([
        "## Split windows",
        "",
        f"- Train: [{format_time(bounds.train_start)}, {format_time(bounds.train_end)})",
        f"- Validation: [{format_time(bounds.train_end)}, {format_time(bounds.val_end)})",
        f"- Test: [{format_time(bounds.val_end)}, {format_time(bounds.test_end)})",
        "",
        "## Fixed-split results",
        "",
        "| Instrument | Samples | Threshold | Train Sharpe | Val Sharpe | Val return | "
        "Val trades | Test Sharpe | Test return | Test max DD | Test trades | Accuracy | "
        "Accepted | Promoted | Reasons |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
    ])
    for result in results:
        training = result.get("training") or {}
        train_metrics = result.get("train_metrics") or {}
        validation = result.get("validation_metrics") or {}
        test = result.get("test_metrics") or {}
        lines.append(
            f"| {result.get('instrument')} | {training.get('samples', '—')} | "
            f"{_num(result.get('threshold'), 2)} | {_num(train_metrics.get('sharpe'))} | "
            f"{_num(validation.get('sharpe'))} | {_pct(validation.get('total_return'))} | "
            f"{validation.get('num_trades', '—')} | {_num(test.get('sharpe'))} | "
            f"{_pct(test.get('total_return'))} | {_pct(test.get('max_drawdown'))} | "
            f"{test.get('num_trades', '—')} | {_pct(test.get('classification_accuracy'))} | "
            f"{'yes' if result.get('accepted') else 'no'} | "
            f"{'yes' if result.get('promoted') else 'no'} | "
            f"{result.get('error') or _reasons_text(result.get('rejection_reasons'))} |"
        )
    promoted = [result for result in results if result.get("promoted")]
    lines.extend(["", "## Promoted models", ""])
    if promoted:
        for result in promoted:
            lines.append(f"- {result.get('instrument')} {result.get('timeframe')}: {result.get('model_path')}")
    else:
        lines.append("- No model passed the promotion gate in this run.")
    lines.extend([
        "",
        "## Notes and limitations",
        "",
        "- These are research signals, not investment advice or a promise of returns.",
        "- The test window is only one out-of-sample period; use rolling walk-forward "
        "validation and demo forward testing before trusting a model.",
        "- Backtests omit swap, commission, liquidity impact, and slippage beyond the "
        "quoted spread; results on short histories or few trades are noisy.",
        "",
    ])
    return "\n".join(lines)


def render_walk_forward_report(
    results: Sequence[dict],
    *,
    timeframe: str,
    data_source: str,
    generated_at: str,
    horizon: int = 1,
    label_threshold_bps: float = 5.0,
) -> str:
    lines = [
        "# SmartTrader ML Walk-Forward Report",
        "",
        f"Generated at {generated_at}.",
        "",
    ]
    lines.extend(_conventions_section(
        timeframe=timeframe, data_source=data_source, horizon=horizon,
        label_threshold_bps=label_threshold_bps,
    ))
    lines.extend([
        "## Per-instrument summary",
        "",
        "| Instrument | Folds | Completed | Accepted | Positive test folds | "
        "Mean test Sharpe | Mean test return | Total test trades |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for result in results:
        summary = result.get("summary") or {}
        lines.append(
            f"| {result.get('instrument')} | {summary.get('folds', 0)} | "
            f"{summary.get('completed', 0)} | {summary.get('accepted', 0)} | "
            f"{summary.get('positive_test_folds', 0)} | "
            f"{_num(summary.get('mean_test_sharpe'))} | "
            f"{_pct(summary.get('mean_test_return'))} | "
            f"{summary.get('total_test_trades', 0)} |"
        )
    lines.extend([
        "",
        "## Fold detail",
        "",
        "| Instrument | Fold | Test window | Threshold | Val Sharpe | Test Sharpe | "
        "Test return | Test max DD | Test trades | Accepted | Reasons |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ])
    for result in results:
        for fold in result.get("folds") or []:
            validation = fold.get("validation_metrics") or {}
            test = fold.get("test_metrics") or {}
            lines.append(
                f"| {result.get('instrument')} | {fold.get('fold')} | "
                f"{fold.get('val_end')} → {fold.get('test_end')} | "
                f"{_num(fold.get('threshold'), 2)} | {_num(validation.get('sharpe'))} | "
                f"{_num(test.get('sharpe'))} | {_pct(test.get('total_return'))} | "
                f"{_pct(test.get('max_drawdown'))} | {test.get('num_trades', '—')} | "
                f"{'yes' if fold.get('accepted') else 'no'} | "
                f"{fold.get('error') or _reasons_text(fold.get('rejection_reasons'))} |"
            )
    lines.extend([
        "",
        "## Notes and limitations",
        "",
        "- Each fold trains a fresh model on that fold's training window only, selects "
        "the confidence threshold on its validation window, and evaluates the test "
        "window once.",
        "- Walk-forward results show stability across regimes; they are research "
        "evidence, not investment advice, and omit swap, commission, and extra slippage.",
        "",
    ])
    return "\n".join(lines)
