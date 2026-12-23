# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

SmartTrader is a Python 3.10+ client and trading desk for the Exness Trader API v1.0.2. The repository contains a protocol layer (`src/smart_trader/exness/`), a REST/WebSocket smoke script, a market-data layer (`src/smart_trader/data/`), a trading execution layer (`src/smart_trader/trading/`), a pre-trade risk layer (`src/smart_trader/risk/`), a strategy runner and paper broker (`src/smart_trader/runner/`, entry point `python -m smart_trader.runner`), a read-only advisory and ML layer (`src/smart_trader/intelligence/`, entry point `python -m smart_trader.intelligence`), a web terminal with opt-in order entry (`src/smart_trader/desk/`, entry point `python -m smart_trader.desk`), a pytest suite (unit tests + mock end-to-end test + desk API + intelligence tests), and a quantitative research package (`src/smart_trader/research/`, entry point `quant_research.py`). Trading mutations are disabled by default (`DESK_TRADING_ENABLED=0`); the strategy runner defaults to simulated paper mode (`RUNNER_MODE=paper`) and demo execution requires explicit `RUNNER_MODE=demo` plus `RUNNER_ENABLED=1`. The intelligence layer is advisory only: it has no trading client, never enters the order path, and LLM calls are disabled by default (`INTEL_LLM_ENABLED=0`).

All documentation, code comments, commit messages, and PR descriptions in this repository are written in English.

Open-source project files live alongside the code: `LICENSE` (Apache-2.0), `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `.github/workflows/ci.yml`, `.github/dependabot.yml`, and issue/PR templates under `.github/`. Keep them accurate when adding features, dependencies, or entry points.

## Commands

Install the runtime and development dependencies from the repository root:

```bash
python -m pip install -r requirements-dev.txt
```

The package can also be installed in editable mode with `python -m pip install -e ".[dev]"`; add `,llm` (`python -m pip install -e ".[dev,llm]"`) only when working on the optional Anthropic narrative client.

The fastest offline check of the signing implementation is:

```bash
python exness_minimal.py --self-test
```

This validates both hex and PEM private-key handling against the documented test vector and needs no credentials or network access. Current status: both `EXN-DATA` and `EXN-SIGN` checks pass (exit 0).

`pyproject.toml` configures pytest with `pythonpath = ["src"]` and `testpaths = ["tests"]`. Run all tests with `python -m pytest` and a single test with `python -m pytest tests/test_mock_e2e.py::test_exness_minimal_against_mock`. `tests/test_mock_e2e.py` starts a local mock REST + WebSocket server and runs the real smoke script against it; `tests/test_quotes.py` uses a local `websockets.sync.server`; `tests/test_desk_api.py` uses FastAPI's `TestClient` (requires `httpx`) with a fake service; `tests/test_intelligence_*.py` cover config, the LLM client with a fake client, briefs/reviews, ML, and the CLI without requiring the `anthropic` SDK. CI (`.github/workflows/ci.yml`) installs `requirements-dev.txt`, runs `python exness_minimal.py --self-test`, and runs the test suite on Python 3.10, 3.11, and 3.12; the tests need no credentials or network access.

The smoke script reads credentials from `.env` in the repository root (environment variables take precedence) and walks through access-point discovery, account details, candle data, and ticks:

```bash
python exness_minimal.py
python exness_minimal.py --skip-ticks
python exness_minimal.py --instrument XAUUSD --timeframe M5 --candles 10 --ticks-seconds 5
python exness_minimal.py --refresh-ap
python exness_minimal.py --env-file D:/path/to/.env --cache-file D:/path/to/access_point.json
```

Copy `.env.example` to `.env` and fill in the required values before running live smoke tests. `websockets` is optional for the smoke script: without it, the script skips step 4. The `--skip-ticks`, `--refresh-ap`, `--instrument`, `--timeframe`, `--candles`, and `--ticks-seconds` options are useful for narrowing a failing check.

Desk (FastAPI server + static terminal; uses the same `.env` credentials):

```bash
python -m smart_trader.desk
python -m smart_trader.desk --port 8123 --env-file D:/path/to/.env
```

The server prints its URL (default `http://127.0.0.1:8000`) and whether trading is enabled. Settings come from `desk/config.py` (`DeskSettings`) and are overridden by `DESK_HOST`, `DESK_PORT`, `DESK_WATCHLIST`, `DESK_DB_PATH`, `DESK_TRADING_ENABLED` in the environment or `.env`. Trading is off by default: mutation endpoints return HTTP 400 until `DESK_TRADING_ENABLED` is set to a truthy value (`1`/`true`/`yes`/`on`). On startup `DeskService.start()` connects the session, refreshes the instrument catalog, filters the watchlist to tradable instruments, starts the ticks feed and Server Events feed threads, launches the startup reconciliation thread, and starts the strategy runner loop when `RUNNER_ENABLED=1`. The runtime state under `data/` (`desk.sqlite`, `runner.sqlite`, `intelligence.sqlite`, `intel_reports/`, `models/`, kill switch), `.cache/`, `.env`, and private-key files are gitignored.

Strategy runner commands (`RUNNER_*` settings come from the same `.env` / environment; see `.env.example`):

```bash
python -m smart_trader.runner once --wait-quotes 15
python -m smart_trader.runner loop
python -m smart_trader.runner status
python -m smart_trader.runner report
python -m smart_trader.runner reset --yes
```

`once` and `loop` construct a `DeskService`, start the market-data/trading feeds and evaluate the runner; `status`, `report`, and `reset` operate on local runner state without starting feeds. Paper fills use live quotes; `report` writes `RUNNER_REPORT_PATH` (default `data/runner_report.md`).

Quantitative research commands (read-only market data; cached under `.cache/candles/`):

```bash
python quant_research.py fetch --timeframe H1
python quant_research.py run --timeframe H4 --no-fetch --output-dir research_h4
python quant_research.py run --timeframe H1 --no-fetch --output-dir research
python quant_research.py rolling --timeframe H4 --no-fetch --output-dir research_rolling_h4
```

`run` writes `strategy_report.md`, `grid_summary.csv`, and `grid_symbols.csv`; `rolling` writes `rolling_report.md`, `rolling_grid.csv`, `rolling_selected.csv`, and `rolling_reference.csv`. Initial findings are summarized in `research/FINDINGS.md`. The backtest uses bid/ask opening prices for spread costs and executes close-of-bar signals at the next bar's open; it does not model swap, commission, or slippage.

Read-only intelligence and ML commands (`INTEL_*` settings come from the same `.env` / environment; see `.env.example`):

```bash
python -m smart_trader.intelligence status
python -m smart_trader.intelligence models
python -m smart_trader.intelligence brief --no-llm
python -m smart_trader.intelligence review --limit 50 --no-llm
python -m smart_trader.intelligence train --no-fetch --timeframe H4 --output-dir research_ml
python -m smart_trader.intelligence walk-forward --no-fetch --timeframe H4
```

`brief` and `review` build deterministic reports from local audits/stores/candles and store them under `INTEL_REPORT_DIR` plus `INTEL_DB_PATH`; the optional Claude narrative runs only when `INTEL_LLM_ENABLED=1` and falls back to the deterministic report on LLM errors. `train` and `walk-forward` fetch/top up the research candle cache unless `--no-fetch` is passed, evaluate per-instrument models, and promote only accepted models to `INTEL_MODEL_DIR`.

There is no configured formatter, linter, or type checker.

## Architecture

The importable protocol layer is `src/smart_trader/exness/`, exposed through `smart_trader.exness`. [`exness_minimal.py`](exness_minimal.py) is intentionally only a CLI and presentation layer: it adds `src/` to `sys.path`, builds the argument parser, and prints the results of protocol-layer calls.

Request flow for the smoke script:

1. `config.py` loads `.env` and environment variables into a frozen `Config`, parses the Ed25519 key, validates input, and normalizes base URLs. Environment variables take precedence over the file; CLI arguments override instrument/timeframe/candle/tick settings.
2. `discovery.py` calls the Gateway only for `GET /v1/trading/access-point?account_id=...`. Its result is cached by `(discovery_base_url, account_id)` in `.cache/access_point.json`. All subsequent account-scoped REST and WebSocket requests use the returned `access_point`; a cached host that fails on the account request triggers rediscovery in the smoke script.
3. `transport.py` signs every request with fresh `EXN-*` headers, sends it with `urllib`, does not follow redirects (so signed headers cannot leak to another host), and returns non-2xx responses as typed errors. It retries only safe requests: GET/HEAD/OPTIONS or writes carrying an idempotency key. By default it retries 500/503 and network errors with bounded exponential backoff, honoring `Retry-After`; 429 is surfaced as `ApiError.retry_after` rather than retried automatically.
4. `signing.py` produces the six `EXN-*` headers. The signed JSON payload fixes `method` and the exact `path_with_query`, and includes an unpadded base64url SHA-256 `body_hash`. GET requests still send an empty `EXN-IDEMPOTENCY-KEY` header. Mutating requests require a stable, non-empty idempotency key of 5–128 characters from `A-Za-z0-9._~-`.
5. `market_data.py` contains pure helpers for timeframe seconds, closed-candle UTC ranges, and parsing operation limits from `/limits` (`find_operation_limits`; `find_max_candles` delegates to it for `getCandleHistory.max_candles_per_request`). Read runtime limits at startup rather than hardcoding them.
6. `ticks.py` signs the WebSocket handshake as a GET, connects with the `exness-ws-protocol` subprotocol, and subscribes to `ticks` for a fixed duration. WebSocket streams have no replay/resume; a realtime state consumer must resubscribe and rebuild from `trading_state_snapshot` after reconnect.
7. `session.py` (`ExnessSession`) wraps `ExnessClient`: `connect()` resolves the access point (cache first) and `get_json()` sends account-scoped requests, rediscovering once and retrying if a cached access point fails.

`errors.py` defines `ConfigError`, `TransportError`, and `ApiError`, plus code-specific hints used by the CLI. Keep protocol concerns in `exness/` and CLI-only concerns (argument parsing and printing) in the smoke script.

The market-data layer is `src/smart_trader/data/`:

- `store.py` (`Store`): SQLite WAL database with `instruments`, `instrument_conditions`, and `candles` (primary key `instrument, timeframe, price_type, ts_open`) tables. Candles keep Exness open/high/low/close/volume and are stored in UTC epoch seconds.
- `catalog.py` (`Catalog`): fetches the tradable instrument list from `/v1/configuration/accounts/{id}/instruments?tradable_only=true`, caches it in SQLite, and caches per-instrument conditions with a TTL, pacing fetches to respect the conditions rate limit.
- `candles.py` (`CandleService`): backfills default history (H1 720, H4 1080, D1 1095 bars) and syncs incrementally. Each sync covers `[earliest_target, current_open]`; when the store already covers the requested window it starts from the last stored bar, refreshing the in-progress candle. Requests are chunked by `/limits` `max_candles_per_request`, filtered to `cursor <= ts < chunk_end` (dropping extra boundary candles the server may return), and serialized/paced to the API's 2 candle requests/second limit. A short per-(instrument, timeframe) throttle skips redundant syncs unless deeper history is requested.
- `quotes.py` (`QuoteStore`, `TicksFeed`): thread-safe latest-quote table plus a background thread that maintains the ticks WebSocket subscription, reconnects with backoff, and records feed status (`connected`, `last_error`, `reconnects`, `last_tick_at`). It subscribes with `send-last-ticks-on-subscribe` because streams have no replay.

The desk and terminal are in `src/smart_trader/desk/`:

- `config.py`: `DeskSettings` and `load_desk_settings()` (`DESK_HOST`, `DESK_PORT`, `DESK_WATCHLIST`, `DESK_DB_PATH`, `DESK_TRADING_ENABLED`; environment overrides `.env`).
- `service.py` (`DeskService`): wires `ExnessSession`, `Store`, `Catalog`, `CandleService`, `QuoteStore`, `TicksFeed`, `TradingAuditLog`, `TradingState`, `EventsFeed`, `TradingClient`, `HistoryService`, `TradingHistoryStore`, `RiskAuditLog`, `RiskEngine`, `RiskSettings`, `TradingService`, `RunnerSettings`, `RunnerStore`, `PaperBroker`, a paper `RiskEngine`, `StrategyRunner`, `IntelligenceSettings`, `IntelligenceStore`, and `IntelligenceService`. `instruments_payload()` returns instruments, active watchlist, and watchlist conditions; `candles_payload()` validates instrument/timeframe/bars and fetches candles; `quotes_snapshot()` merges quotes, feed status, and watchlist; `account_summary()` caches account details, fetches the snapshot, derives `free_margin` and `margin_level`, and returns a stale cached summary plus `error` when the API or transport fails; `trading_*` methods delegate to `TradingService`; `trading_history(kind, limit)` reads the local history cache; `trading_reconcile(days)` runs reconciliation; `risk_status()` returns engine status and `set_kill_switch(active, reason)` writes/removes the kill switch file; `runner_status()`, `runner_run()`, `runner_report()`, and `runner_reset()` delegate to the runner; `intelligence_status()`, `intelligence_reports(kind, limit, include_content)`, `intelligence_brief(use_llm, timeframe)`, and `intelligence_review(limit, use_llm, timeframe)` delegate to the read-only `IntelligenceService`. `start(auto_runner=True)` also launches a daemon thread that runs `trading.reconcile(days=7)` at startup (failures recorded in `_reconcile_error`) and, when `RUNNER_ENABLED=1`, a `RunnerThread` loop; `stop()` stops the runner thread and feeds.
- `app.py` (`create_app`): FastAPI lifespan starts/stops the service in a worker thread; serves `/` and `/static` (`static/` directory), `GET /api/health`, `/api/account`, `/api/instruments`, `/api/candles?instrument=&timeframe=&bars=`, `/api/quotes`, `GET /api/trading/state`, `POST /api/trading/positions`, `POST /api/trading/orders`, `PATCH/DELETE /api/trading/orders/{order_id}`, `DELETE /api/trading/positions/{position_id}`, `GET /api/trading/operations/{operation_id}`, `GET /api/trading/history?kind=&limit=`, `POST /api/trading/reconcile?days=`, `GET /api/risk`, `POST /api/risk/kill-switch`, `GET /api/runner/status`, `POST /api/runner/run`, `POST /api/runner/report`, `GET /api/intel/status`, `GET /api/intel/reports?kind=&limit=&include_content=`, `POST /api/intel/brief`, `POST /api/intel/review?limit=`, WebSocket `/ws/quotes` pushing `{"type": "quotes", ...}` every 0.5 s, and WebSocket `/ws/trading` pushing `{"type": "trading_state", ...}` every 0.5 s. `RiskRejected` maps to HTTP 400 with `{"error", "reasons"}` (checked before `ConfigError`), other `ConfigError` maps to HTTP 400 (including the disabled-trading gate), `ApiError`/`TransportError` to 502; accepted mutations return HTTP 202; intelligence report endpoints return HTTP 200.
- `static/`: dark single-page UI (`index.html`, `styles.css`, `app.js`) built on the vendored TradingView Lightweight Charts v4.2.0 (`static/vendor/lightweight-charts.standalone.production.js`, Apache-2.0). The page shows: account bar, Market Watch, candlestick chart (H1/H4/D1 tabs, local-time timezone shift, live bar updated from the selected symbol's bid), Toolbox tabs (Positions, Orders, Deals, History, Strategies, Insights) preferring live trading state over the REST snapshot, showing cached deal history, a Strategies tab with runner status, paper stats/positions, strategy bar state, recent decisions, Run now and Write report buttons, and an Insights tab with intelligence status, promoted models, recent reports with View, LLM toggle, Daily brief / Trade review buttons, and the selected Markdown report; the New Order ticket (market/limit/stop, volume bounds from conditions, SL/TP marked required from risk limits), and header Reconcile / Kill switch controls. Position close, order modify and order cancel actions are enabled only when trading is enabled; ticket submission is also blocked while the kill switch is active. Keep business logic in `DeskService`/`trading/`/`risk/`/`runner/`/`intelligence/`/`data/`, not in `app.py` or JavaScript.
- `__main__.py`: `python -m smart_trader.desk [--env-file PATH] [--host HOST] [--port PORT]` loads config + desk settings and runs uvicorn.

The trading execution layer is `src/smart_trader/trading/`:

- `validation.py`: request validation and decimal-string normalization; enforces `volume_min`/`volume_max`/`volume_step` alignment, `point_digits` fractional limits, idempotency key format, numeric ids, and builds open-position / pending-order / modify-order / close-position payloads. A close-position `volume` of `0` is accepted only with `close_by_position_id`.
- `client.py` (`TradingClient`): stateless wrapper over `ExnessSession.request_json()` for `POST .../positions`, `POST .../orders`, `PATCH/DELETE .../orders/{id}`, `DELETE .../positions/{id}`, and `GET .../operations/{id}`. Every mutation sends a non-empty idempotency key (5–128 chars from `A-Za-z0-9._~-`) and returns the ACK with `client_request_id` and `request_type`.
- `audit.py` (`TradingAuditLog`): SQLite table `trading_operations` keyed by `client_request_id`, storing request/ACK JSON, status (`pending`, `confirmed`, `rejected`, `failed`, `error`), error fields, and timestamps. Never stores credentials or signed headers.
- `state.py` (`TradingState`): thread-safe local state. `apply_snapshot()` replaces open positions/active orders/account state on `trading_state_snapshot`; `apply_transaction()` merges changed entities from `transaction_event` payloads and correlates `client_request_id`/`operation_id` to update operation status; `apply_account_state_event()` updates floating account state. Snapshots list open positions (`state == "open"`) and active orders (`pending_new`/`placed`); operation history reloads from the audit log on startup.
- `events.py` (`EventsFeed`): background thread for `/v1/server-events/accounts/{id}/ws/events`; subscribes to `transactions` and `account_state`, applies `trading_state_snapshot`, `transaction_event`, and `account_state_event`, records feed status, and reconnects with backoff. The stream has no replay: every reconnect starts from a fresh snapshot.
- `history.py` (`TradingHistoryStore`, `HistoryService`): SQLite tables `orders_history` and `deals_history` (keyed by Exness id, newest first by `event_ts`, with `max_event_ts`); `HistoryService` syncs `/v1/history/accounts/{id}/orders|deals`, reads `getOrdersHistory`/`getDealsHistory` limits from `/limits` (`history_age_days`, `history_range_days`; fallback 30/30), splits windows to fit `history_range_days`, uses `from`/`to`/`limit` for the first page and `cursor`/`limit` for later pages (a cursor cannot be combined with filters), starts 300 s before the latest stored event for incremental syncs, and paces requests (`request_interval`).
- `service.py` (`TradingService`): enforces the opt-in gate, deduplicates submissions by idempotency key (a non-`error` key returns the recorded result with `duplicate: true`; a synchronous `error` record can be retried with the same key), normalizes payloads, runs the optional risk engine (`risk.evaluate(action, payload, source=...)`, raising `RiskRejected` on rejection; risk actions are `open_position`, `place_order`, `sltp_order`, `modify_order`, `cancel_order`, `close_position`, with `source="manual"` by default and `request_type="create_order"` for both limit/stop and SLTP orders), records submissions/failures in state and audit, exposes `operation_status()`, polls due pending operations (`GET .../operations/{id}`) as a recovery path for missed events, and provides `reconcile(days=None, now=None)` which polls all pending operations, applies the REST snapshot to `TradingState`, refreshes history, and returns `{reconciled_at, operations, snapshot, history}` with per-section `ok`/`error` instead of raising for API/transport failures.

The pre-trade risk layer is `src/smart_trader/risk/`:

- `config.py`: `RiskSettings` and `load_risk_settings(env_file, base_dir)` (`RISK_ENABLED`, `RISK_KILL_SWITCH_FILE`, `RISK_REQUIRE_STOP_LOSS`, `RISK_REQUIRE_TAKE_PROFIT`, `RISK_MAX_RISK_PER_TRADE_PCT`, `RISK_MAX_POSITIONS`, `RISK_MAX_POSITIONS_PER_INSTRUMENT`, `RISK_MAX_PENDING_ORDERS`, `RISK_MAX_NOTIONAL_RATIO`, `RISK_MAX_MARGIN_RATIO`, `RISK_MAX_DAILY_LOSS_PCT`, `RISK_MAX_QUOTE_AGE_S`; environment overrides `.env`; numeric 0 disables a gate; relative kill switch paths resolve against `base_dir`, defaulting to the `.env` directory).
- `pricing.py`: shared Decimal helpers `dec`, `num`, `quote_price`, `quote_to_account_rate`, `margin_rate`, `margin_for`, and `position_profit`; both `RiskEngine` and the paper broker use them so currency conversion and PnL math match.
- `audit.py` (`RiskAuditLog`): SQLite tables `risk_decisions` (timestamp, source, action, instrument, side, volume, approved, reasons, metrics, request JSON) and `risk_state` (key/value JSON, used for the daily equity anchor `daily:YYYY-MM-DD`).
- `engine.py` (`RiskEngine`, `RiskRejected`): `evaluate()` approves and audits `close_position`/`cancel_order`/`sltp_order` unconditionally, checks `modify_order` only against removing a required SL/TP from a known active order, and checks new exposure (`open_position`, `place_order`) for kill switch, account `trade_mode`/`account_status`, instrument conditions/`trade_mode`, quote presence and age, required SL/TP and side correctness against entry (ask/bid for market, requested price for pending), risk-per-trade (volume × contract_size × |entry − SL| × quote→account rate vs equity), position/pending/instrument counts, notional ratio, estimated margin vs free margin and margin ratio, and daily loss from the UTC-day equity anchor. Quote/margin currency conversion follows direct/inverse instrument rules only; unconvertible cross pairs are rejected rather than guessed. Risk data failures reject new exposure (fail closed). `kill_switch_active()` checks the file (fail closed on `OSError`), `set_kill_switch()` writes/removes JSON `{active, at, reason}`, and `status()` returns enabled, kill switch info, limits, current metrics, and recent decisions (metric errors reported as `{"error": ...}`).

The strategy runner and paper broker are in `src/smart_trader/runner/`:

- `config.py`: `RunnerSettings` and `load_runner_settings(env_file, base_dir)` (`RUNNER_ENABLED`, `RUNNER_MODE` = `paper`/`demo`/`signal`, `RUNNER_STRATEGIES` comma-separated `SYMBOL:TIMEFRAME:FAMILY/NAME` with H1/H4/D1, `RUNNER_DB_PATH`, `RUNNER_REPORT_PATH`, `RUNNER_INTERVAL_S`, `RUNNER_LOOKBACK_BARS`, `RUNNER_INITIAL_BALANCE`, `RUNNER_PAPER_CURRENCY`, `RUNNER_PAPER_LEVERAGE`, `RUNNER_RISK_PER_TRADE_PCT`, `RUNNER_ATR_PERIOD`, `RUNNER_ATR_STOP_MULTIPLIER`, `RUNNER_TAKE_PROFIT_RR`; environment overrides `.env`; relative paths resolve against `base_dir`).
- `strategies.py`: `StrategySpec` (key `SYMBOL:TIMEFRAME:FAMILY/NAME`), `parse_strategy_item`/`load_strategy_specs` resolving candidates from `research.strategies.build_candidates()`, `closed_bars()` converting stored bid candles to research `Bar`s (only bars with `ts + timeframe <= now`), `latest_signal`/`signal_direction`, `average_true_range` (simple average of the last N true ranges needing N+1 bars), `stop_prices` (ATR stop/TP quantized to `point_digits`, rejected if rounding crosses entry), `compute_volume` (risk amount / (stop distance × contract size × quote→account rate), floored to `volume_step`, bounded by min/max), and `deterministic_key` (`run-<sha256[:32]>` per spec/bar/action).
- `paper.py` (`PaperBroker`): SQLite tables `paper_account`, `paper_positions`, `paper_deals`, `paper_equity` in `RUNNER_DB_PATH`. Buys fill at ask, sells at bid; `mark_to_market()` closes positions when bid/ask crosses SL/TP (long exits at bid, short at ask); `place_market()` and `close_position()` are idempotent by `client_request_id`; PnL uses `risk.pricing.position_profit`, updates balance on close, records deals/equity snapshots, and exposes `account_state()`, `account_summary()` (risk-engine context), `positions()`, `open_position_for()`, `closed_positions()`, `deals()`, `equity_curve()`, `stats()` (returns, max drawdown, win rate, profit factor), and `reset()`. Swap, commission, and extra slippage are not modeled.
- `store.py` (`RunnerStore`): SQLite tables `runner_strategy_state` (last bar ts/signal/action/error per strategy), `runner_positions` (demo position mapping and statuses `pending_open`/`open`/`closing`/`closed`/`failed`), `runner_decisions` (bar ts, signal, action, volume, price, SL/TP, approved, reasons, mode, reference, details JSON), and `runner_meta`.
- `runner.py` (`StrategyRunner`, `RunnerThread`): `run_once(now=None, refresh=True)` marks paper positions to market (recording SL/TP exits as `close` decisions), syncs demo positions from `TradingState`, and evaluates each configured strategy only when a newer closed bar appears (`last_bar_ts` dedupe). For a target direction (±1/0) it records `hold` when flat with no signal or already aligned, closes on flat/opposite signals, and opens with ATR SL/TP and risk-based volume. `paper`/`signal` modes evaluate the paper `RiskEngine` against the paper account; `demo` mode submits through `TradingService` with `source="strategy:<key>"` and deterministic idempotency keys (requires `RUNNER_ENABLED=1`); `signal` mode never executes. Precondition failures (candles, quotes, conditions, account equity) are transient and leave `last_bar_ts` unchanged for retry; risk rejections and validation failures are recorded and mark the bar processed. `status()` returns mode, limits, strategy states, paper stats/positions (or demo positions), recent decisions and counts; `write_report()` writes the Markdown forward-test report; `reset()` clears paper and runner state. `RunnerThread` loops `run_once` every `interval_s`, swallowing exceptions so the desk thread survives errors.
- `report.py`: Markdown report renderer (paper account metrics, open positions, closed paper trades, strategy states, recent decisions, notes/disclaimer).
- `__main__.py`: `once` (start feeds, wait for quotes, run one pass, stop), `loop`, `status`, `report`, `reset --yes`.

The quantitative research package is a separate layer under `src/smart_trader/research/`: `data.py` downloads and caches Exness bid/ask candles with `/limits`-driven pagination and rate limiting; `universe.py` shares cache/fetch universe loading between `cli.py` and the intelligence CLI; `indicators.py` provides dependency-free rolling indicators (SMA, EMA, RSI, Bollinger, Donchian, MACD, stochastic, ATR, etc.); `strategies.py` defines the candidate signal generators (SMA and MACD trend, Donchian breakout, Bollinger/RSI/stochastic mean reversion, time-series momentum; 87 candidates across 7 families); `backtest.py` implements event-driven no-lookahead execution with spread costs and metrics; `search.py` runs the fixed train/validation/test evaluation, family selection, and report/CSV generation; `rolling.py` builds multi-fold rolling/anchored walk-forward windows, reselects each family per fold, and writes rolling reports/CSVs; `cli.py` is driven by `quant_research.py`. Research code should remain standard-library-only unless a concrete need justifies a new dependency.

The intelligence layer is in `src/smart_trader/intelligence/` and is strictly read-only/advisory (it holds no trading client and must never be wired into order submission):

- `config.py`: `IntelligenceSettings` and `load_intelligence_settings(env_file, base_dir)` (`INTEL_ENABLED`, `INTEL_DB_PATH`, `INTEL_REPORT_DIR`, `INTEL_MODEL_DIR`, `INTEL_LOOKBACK_BARS`, `INTEL_TIMEFRAME`, `INTEL_LLM_ENABLED`, `INTEL_LLM_MODEL`, `INTEL_LLM_API_KEY` with `ANTHROPIC_API_KEY` fallback, `INTEL_LLM_MAX_TOKENS`, `INTEL_LLM_EFFORT`; environment overrides `.env`; LLM disabled by default; relative paths resolve against `base_dir`).
- `store.py` (`IntelligenceStore`): SQLite `intelligence_reports` table storing kind, mode, model, path, Markdown content, sanitized context, metrics/suggestions, and `llm_error`; `latest()`, `list_reports()`, `count()`.
- `render.py`: deterministic Markdown renderers for daily briefs and trade reviews plus the advisory-only footer (`append_advisory`).
- `llm.py`: `AnthropicLLM` (lazy import of the optional official `anthropic` SDK, `client.beta.messages.create` with server-side fallback beta, no tools, `output_config` effort, refusal → `LLMRefusal`, SDK errors → safe `LLMError`); system prompts and context prompt builders; `llm_available()` checks `find_spec("anthropic")`. API keys are never logged or included in reprs.
- `features.py`: causal feature vectors from closed bars (`FEATURE_NAMES`: returns, SMA gaps, volatility, RSI, Bollinger z, ATR%, range position, volume ratio, candle body), forward-return labels with neutral band, and bounded training samples (labels must not cross the window end).
- `ml.py`: standard-library `LogisticModel` (three-class softmax logistic regression, standardized features, schema `smart-trader-logistic-v1`), deterministic mini-batch training, validation confidence-threshold selection, single-use test evaluation, promotion gates (min trades and Sharpe/return thresholds on validation and test), `walk_forward()`, `ModelRegistry` (atomic JSON model files `{INSTRUMENT}_{TIMEFRAME}_h{horizon}.json`), and ML/walk-forward Markdown/CSV renderers. Promoted models are research artifacts and are not wired into the runner or execution.
- `service.py` (`IntelligenceService`): builds sanitized read-only contexts from trading/risk audits, runner decisions/positions, paper broker, trading state, account summary, quotes, cached candles, and kill-switch status; produces deterministic suggestions and reports; optionally calls the LLM with deep-stripped sensitive keys (`account_id`, `position_id`, `order_id`, `client_request_id`, `operation_id`, `deal_id`, `request`, `api_key`, `private_key`, `secret`, `token`) and falls back to deterministic output on `LLMError`; `daily_brief()`, `trade_review()`, `reports()`, `status()`. Report files are written under `INTEL_REPORT_DIR` and recorded in `INTEL_DB_PATH`.
- `__main__.py`: `python -m smart_trader.intelligence status|models|brief|review|train|walk-forward`; `brief`/`review` operate offline from local state; `train`/`walk-forward` load the research candle universe (cache or read-only fetch) and write reports/CSVs and promoted models.

Trading mutations under `/v1/trading/accounts/` are asynchronous: an HTTP 202 ACK returns `operation_id` and `client_request_id`, while the final result arrives as a `transaction_event` on `/v1/server-events/accounts/{id}/ws/events` or via `GET .../operations/{operation_id}` (retained 24 hours). Correlate ACKs, events, and operation status with `client_request_id`, which echoes the idempotency key. `TradingService`, `EventsFeed`, `TradingState`, and `RiskEngine` implement this flow for order/position management, pre-trade risk gating, and order/deal history sync; `StrategyRunner` reuses the research strategies and these risk/execution layers for paper or opt-in demo forward testing. `IntelligenceService` reads audit/state/candle data for advisory reports only and never submits orders; LLM use is opt-in and deterministic reports are always available. Not yet implemented: account settings changes, live-account deployment isolation, and connecting promoted ML models to automated execution.

## Reference material

[`doc/exness-api`](doc/exness-api/) is a 2026-12-16 snapshot of the Exness Developer Portal: 162 English Markdown pages, an official consolidated guide, and all four OpenAPI 3.1 specifications in raw YAML. [`index.md`](doc/exness-api/index.md) is the page index; [`openapi/trading.public.yaml`](doc/exness-api/openapi/trading.public.yaml) is the authoritative local source for request and response schemas. The rendered reference pages' schema tables are generated in the browser, so consult the OpenAPI YAML for complete definitions. Treat the snapshot as versioned reference material rather than editing it as project documentation.

For trading-state semantics, start with [`runtime-semantics.md`](doc/exness-api/pages/trading__guides__runtime-semantics.md). For signing details, start with [`request-signing.md`](doc/exness-api/pages/authentication__request-signing.md).

`.env` and private-key files are ignored by Git; `.env.example` documents the available variables.
