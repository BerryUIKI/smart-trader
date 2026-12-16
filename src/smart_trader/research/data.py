"""Historical candle download and local cache for strategy research."""
from __future__ import annotations

import csv
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from ..exness import (
    ApiError,
    Config,
    ExnessClient,
    TIMEFRAME_SECONDS,
    find_max_candles,
)

CSV_FIELDS = ["time", "open", "high", "low", "close", "volume", "bid_open", "ask_open"]


@dataclass(frozen=True, slots=True)
class Bar:
    """One closed candle. OHLC is the mid price; bid_open/ask_open drive execution costs."""

    time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    bid_open: float
    ask_open: float


def parse_time(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def align_down(value: datetime, step_seconds: int) -> datetime:
    value = parse_time(value)
    stamp = int(value.timestamp())
    return datetime.fromtimestamp(stamp - (stamp % step_seconds), timezone.utc)


def cache_path(cache_dir: Path, instrument: str, timeframe: str) -> Path:
    return Path(cache_dir) / f"{instrument}_{timeframe}.csv"


def load_bars(path: Path) -> list[Bar]:
    path = Path(path)
    if not path.exists():
        return []
    bars: list[Bar] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            try:
                bars.append(Bar(
                    time=parse_time(row["time"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row.get("volume") or 0.0),
                    bid_open=float(row.get("bid_open", row["open"])),
                    ask_open=float(row.get("ask_open", row["open"])),
                ))
            except (KeyError, TypeError, ValueError):
                continue
    bars.sort(key=lambda bar: bar.time)
    return bars


def save_bars(path: Path, bars: list[Bar]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for bar in sorted(bars, key=lambda item: item.time):
            writer.writerow({
                "time": format_time(bar.time),
                "open": repr(bar.open),
                "high": repr(bar.high),
                "low": repr(bar.low),
                "close": repr(bar.close),
                "volume": repr(bar.volume),
                "bid_open": repr(bar.bid_open),
                "ask_open": repr(bar.ask_open),
            })
    temp.replace(path)


@dataclass
class RateLimiter:
    """Minimum interval between calls, driven by the account's effective /limits values."""

    min_interval: float = 0.55
    _last: float = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        delay = self.min_interval - (now - self._last)
        if delay > 0:
            time.sleep(delay)
        self._last = time.monotonic()


def candle_request_limits(client: ExnessClient, config: Config, access_point: str) -> tuple[int, float]:
    """Return (max_candles_per_request, min_request_interval_seconds) from /limits."""
    max_candles = 1000
    min_interval = 0.55
    try:
        payload = client.request_json(
            access_point, "GET", f"/v1/configuration/accounts/{config.account_id}/limits",
        )
    except ApiError:
        return max_candles, min_interval

    parsed = find_max_candles(payload)
    if parsed:
        max_candles = parsed
    methods = ((payload.get("limits") or {}).get("rest") or {}).get("methods") or []
    for method in methods:
        if isinstance(method, dict) and method.get("api_operation_id") == "getCandleHistory":
            rate = method.get("rate_limit") or {}
            limit = rate.get("limit")
            window = rate.get("window_seconds")
            if isinstance(limit, (int, float)) and isinstance(window, (int, float)) and limit > 0:
                min_interval = max(0.05, (float(window) / float(limit)) * 1.10)
            break
    return max_candles, min_interval


def _extract_bar(raw: dict) -> Bar | None:
    try:
        when = parse_time(raw["time"])
        if "bid" in raw and "ask" in raw:
            bid = raw["bid"]
            ask = raw["ask"]
            bid_open = float(bid["open"])
            ask_open = float(ask["open"])
            return Bar(
                time=when,
                open=(bid_open + ask_open) / 2.0,
                high=(float(bid["high"]) + float(ask["high"])) / 2.0,
                low=(float(bid["low"]) + float(ask["low"])) / 2.0,
                close=(float(bid["close"]) + float(ask["close"])) / 2.0,
                volume=float(raw.get("volume") or 0.0),
                bid_open=bid_open,
                ask_open=ask_open,
            )
        # Fallback for a single-side response: there is no spread information.
        opening = float(raw["open"])
        return Bar(
            time=when,
            open=opening,
            high=float(raw["high"]),
            low=float(raw["low"]),
            close=float(raw["close"]),
            volume=float(raw.get("volume") or 0.0),
            bid_open=opening,
            ask_open=opening,
        )
    except (KeyError, TypeError, ValueError):
        return None


def fetch_candles(
    client: ExnessClient,
    config: Config,
    access_point: str,
    instrument: str,
    timeframe: str,
    start: datetime | str,
    end: datetime | str,
    *,
    max_candles: int = 1000,
    min_interval: float = 0.55,
    progress: Callable[[datetime, datetime, int], None] | None = None,
) -> list[Bar]:
    """Fetch closed bid/ask candles in [start, end) using bounded time windows."""
    step = TIMEFRAME_SECONDS[timeframe]
    start_dt = align_down(parse_time(start), step)
    end_dt = align_down(parse_time(end), step)
    if end_dt <= start_dt:
        raise ValueError("end must be later than start")

    limiter = RateLimiter(min_interval)
    bars: dict[datetime, Bar] = {}
    cursor = start_dt
    window = timedelta(seconds=step * max_candles)
    base_path = f"/v1/market-data/accounts/{config.account_id}/candles"

    while cursor < end_dt:
        chunk_end = min(cursor + window, end_dt)
        query = urllib.parse.urlencode({
            "instrument": instrument,
            "timeframe": timeframe,
            "price_type": "both",
            "from": format_time(cursor),
            "to": format_time(chunk_end),
        })
        path = f"{base_path}?{query}"

        payload = None
        for attempt in range(1, 5):
            limiter.wait()
            try:
                payload = client.request_json(access_point, "GET", path)
                break
            except ApiError as error:
                if error.status == 429 and attempt < 4:
                    time.sleep(max(1.0, error.retry_after or 1.0))
                    continue
                raise
        if payload is None:
            raise RuntimeError("candle request failed without a response")

        for raw in payload.get("candles") or []:
            bar = _extract_bar(raw)
            # Some responses have included the exact `to` boundary; keep the range half-open.
            if bar is not None and start_dt <= bar.time < end_dt:
                bars[bar.time] = bar
        if progress is not None:
            progress(cursor, chunk_end, len(bars))
        cursor = chunk_end

    return [bars[key] for key in sorted(bars)]


def fetch_candles_cached(
    client: ExnessClient,
    config: Config,
    access_point: str,
    instrument: str,
    timeframe: str,
    start: datetime | str,
    end: datetime | str,
    cache_dir: Path,
    *,
    refresh: bool = False,
    max_candles: int = 1000,
    min_interval: float = 0.55,
    progress: Callable[[datetime, datetime, int], None] | None = None,
) -> list[Bar]:
    """Load from cache and incrementally fetch only missing tail bars."""
    path = cache_path(cache_dir, instrument, timeframe)
    step = TIMEFRAME_SECONDS[timeframe]
    start_dt = align_down(parse_time(start), step)
    end_dt = align_down(parse_time(end), step)
    if end_dt <= start_dt:
        raise ValueError("end must be later than start")

    cached = [] if refresh else load_bars(path)
    if cached and cached[0].time <= start_dt:
        merged = {bar.time: bar for bar in cached if start_dt <= bar.time < end_dt}
        before_end = [bar for bar in cached if bar.time < end_dt]
        missing_start = (max(bar.time for bar in before_end) + timedelta(seconds=step)
                         if before_end else start_dt)
        if missing_start < end_dt:
            new_bars = fetch_candles(
                client, config, access_point, instrument, timeframe,
                missing_start, end_dt,
                max_candles=max_candles, min_interval=min_interval, progress=progress,
            )
            for bar in new_bars:
                merged[bar.time] = bar
            save_bars(path, list(merged.values()))
        return [merged[key] for key in sorted(merged)]

    bars = fetch_candles(
        client, config, access_point, instrument, timeframe, start_dt, end_dt,
        max_candles=max_candles, min_interval=min_interval, progress=progress,
    )
    save_bars(path, bars)
    return bars
