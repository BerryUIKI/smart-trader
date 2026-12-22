# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

SmartTrader is a Python 3.10+ client and trading desk for the Exness Trader API v1.0.2. The repository contains a protocol layer (`src/smart_trader/exness/`), a REST/WebSocket smoke script, a market-data layer (`src/smart_trader/data/`), a trading execution layer (`src/smart_trader/trading/`), a web terminal with opt-in order entry (`src/smart_trader/desk/`, entry point `python -m smart_trader.desk`), a pytest suite (unit tests + mock end-to-end test + desk API tests), and a quantitative research package (`src/smart_trader/research/`, entry point `quant_research.py`). Trading mutations are disabled by default (`DESK_TRADING_ENABLED=0`); automated strategy execution is not implemented yet.

All documentation, code comments, commit messages, and PR descriptions in this repository are written in English.

## Commands

Install the runtime and development dependencies from the repository root:

```bash
python -m pip install -r requirements-dev.txt
```

The package can also be installed in editable mode with `python -m pip install -e ".[dev]"`.

The fastest offline check of the signing implementation is:

```bash
python exness_minimal.py --self-test
```

This validates both hex and PEM private-key handling against the documented test vector and needs no credentials or network access. Current status: both `EXN-DATA` and `EXN-SIGN` checks pass (exit 0).

`pyproject.toml` configures pytest with `pythonpath = ["src"]` and `testpaths = ["tests"]`. Run all tests with `python -m pytest` and a single test with `python -m pytest tests/test_mock_e2e.py::test_exness_minimal_against_mock`. `tests/test_mock_e2e.py` starts a local mock REST + WebSocket server and runs the real smoke script against it; `tests/test_quotes.py` uses a local `websockets.sync.server`; `tests/test_desk_api.py` uses FastAPI's `TestClient` (requires `httpx`) with a fake service.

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

The server prints its URL (default `http://127.0.0.1:8000`) and whether trading is enabled. Settings come from `desk/config.py` (`DeskSettings`) and are overridden by `DESK_HOST`, `DESK_PORT`, `DESK_WATCHLIST`, `DESK_DB_PATH`, `DESK_TRADING_ENABLED` in the environment or `.env`. Trading is off by default: mutation endpoints return HTTP 400 until `DESK_TRADING_ENABLED` is set to a truthy value (`1`/`true`/`yes`/`on`). On startup `DeskService.start()` connects the session, refreshes the instrument catalog, filters the watchlist to tradable instruments, and starts the ticks feed and Server Events feed threads. The SQLite database (default `data/desk.sqlite`) and `.cache/` are gitignored.

Quantitative research commands (read-only market data; cached under `.cache/candles/`):

```bash
python quant_research.py fetch --timeframe H1
python quant_research.py run --timeframe H4 --no-fetch --output-dir research_h4
python quant_research.py run --timeframe H1 --no-fetch --output-dir research
python quant_research.py rolling --timeframe H4 --no-fetch --output-dir research_rolling_h4
```

`run` writes `strategy_report.md`, `grid_summary.csv`, and `grid_symbols.csv`; `rolling` writes `rolling_report.md`, `rolling_grid.csv`, `rolling_selected.csv`, and `rolling_reference.csv`. Initial findings are summarized in `research/FINDINGS.md`. The backtest uses bid/ask opening prices for spread costs and executes close-of-bar signals at the next bar's open; it does not model swap, commission, or slippage.

There is no configured formatter, linter, or type checker.

## Architecture

The importable protocol layer is `src/smart_trader/exness/`, exposed through `smart_trader.exness`. [`exness_minimal.py`](exness_minimal.py) is intentionally only a CLI and presentation layer: it adds `src/` to `sys.path`, builds the argument parser, and prints the results of protocol-layer calls.

Request flow for the smoke script:

1. `config.py` loads `.env` and environment variables into a frozen `Config`, parses the Ed25519 key, validates input, and normalizes base URLs. Environment variables take precedence over the file; CLI arguments override instrument/timeframe/candle/tick settings.
2. `discovery.py` calls the Gateway only for `GET /v1/trading/access-point?account_id=...`. Its result is cached by `(discovery_base_url, account_id)` in `.cache/access_point.json`. All subsequent account-scoped REST and WebSocket requests use the returned `access_point`; a cached host that fails on the account request triggers rediscovery in the smoke script.
3. `transport.py` signs every request with fresh `EXN-*` headers, sends it with `urllib`, does not follow redirects (so signed headers cannot leak to another host), and returns non-2xx responses as typed errors. It retries only safe requests: GET/HEAD/OPTIONS or writes carrying an idempotency key. By default it retries 500/503 and network errors with bounded exponential backoff, honoring `Retry-After`; 429 is surfaced as `ApiError.retry_after` rather than retried automatically.
4. `signing.py` produces the six `EXN-*` headers. The signed JSON payload fixes `method` and the exact `path_with_query`, and includes an unpadded base64url SHA-256 `body_hash`. GET requests still send an empty `EXN-IDEMPOTENCY-KEY` header. Mutating requests require a stable, non-empty idempotency key of 5–128 characters from `A-Za-z0-9._~-`.
5. `market_data.py` contains pure helpers for timeframe seconds, closed-candle UTC ranges, and parsing `getCandleHistory.max_candles_per_request` from `/limits`. Read runtime limits at startup rather than hardcoding them.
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
- `service.py` (`DeskService`): wires `ExnessSession`, `Store`, `Catalog`, `CandleService`, `QuoteStore`, `TicksFeed`, `TradingAuditLog`, `TradingState`, `EventsFeed`, `TradingClient`, and `TradingService`. `instruments_payload()` returns instruments, active watchlist, and watchlist conditions; `candles_payload()` validates instrument/timeframe/bars and fetches candles; `quotes_snapshot()` merges quotes, feed status, and watchlist; `account_summary()` caches account details, fetches the snapshot, derives `free_margin` and `margin_level`, and returns a stale cached summary plus `error` when the API or transport fails; `trading_*` methods delegate to `TradingService`.
- `app.py` (`create_app`): FastAPI lifespan starts/stops the service in a worker thread; serves `/` and `/static` (`static/` directory), `GET /api/health`, `/api/account`, `/api/instruments`, `/api/candles?instrument=&timeframe=&bars=`, `/api/quotes`, `/api/trading/state`, `POST /api/trading/positions`, `POST /api/trading/orders`, `PATCH/DELETE /api/trading/orders/{order_id}`, `DELETE /api/trading/positions/{position_id}`, `GET /api/trading/operations/{operation_id}`, WebSocket `/ws/quotes` pushing `{"type": "quotes", ...}` every 0.5 s, and WebSocket `/ws/trading` pushing `{"type": "trading_state", ...}` every 0.5 s. `ConfigError` maps to HTTP 400 (including the disabled-trading gate), `ApiError`/`TransportError` to 502; accepted mutations return HTTP 202.
- `static/`: dark single-page UI (`index.html`, `styles.css`, `app.js`) built on the vendored TradingView Lightweight Charts v4.2.0 (`static/vendor/lightweight-charts.standalone.production.js`, Apache-2.0). The page shows: account bar, Market Watch, candlestick chart (H1/H4/D1 tabs, local-time timezone shift, live bar updated from the selected symbol's bid), Toolbox tabs (Positions, Orders, History) preferring live trading state over the REST snapshot, and the New Order ticket (market/limit/stop, volume bounds from conditions, optional SL/TP). Position close, order modify and order cancel actions are enabled only when trading is enabled. Keep business logic in `DeskService`/`trading/`/`data/`, not in `app.py` or JavaScript.
- `__main__.py`: `python -m smart_trader.desk [--env-file PATH] [--host HOST] [--port PORT]` loads config + desk settings and runs uvicorn.

The trading execution layer is `src/smart_trader/trading/`:

- `validation.py`: request validation and decimal-string normalization; enforces `volume_min`/`volume_max`/`volume_step` alignment, `point_digits` fractional limits, idempotency key format, numeric ids, and builds open-position / pending-order / modify-order / close-position payloads. A close-position `volume` of `0` is accepted only with `close_by_position_id`.
- `client.py` (`TradingClient`): stateless wrapper over `ExnessSession.request_json()` for `POST .../positions`, `POST .../orders`, `PATCH/DELETE .../orders/{id}`, `DELETE .../positions/{id}`, and `GET .../operations/{id}`. Every mutation sends a non-empty idempotency key (5–128 chars from `A-Za-z0-9._~-`) and returns the ACK with `client_request_id` and `request_type`.
- `audit.py` (`TradingAuditLog`): SQLite table `trading_operations` keyed by `client_request_id`, storing request/ACK JSON, status (`pending`, `confirmed`, `rejected`, `failed`, `error`), error fields, and timestamps. Never stores credentials or signed headers.
- `state.py` (`TradingState`): thread-safe local state. `apply_snapshot()` replaces open positions/active orders/account state on `trading_state_snapshot`; `apply_transaction()` merges changed entities from `transaction_event` payloads and correlates `client_request_id`/`operation_id` to update operation status; `apply_account_state_event()` updates floating account state. Snapshots list open positions (`state == "open"`) and active orders (`pending_new`/`placed`); operation history reloads from the audit log on startup.
- `events.py` (`EventsFeed`): background thread for `/v1/server-events/accounts/{id}/ws/events`; subscribes to `transactions` and `account_state`, applies `trading_state_snapshot`, `transaction_event`, and `account_state_event`, records feed status, and reconnects with backoff. The stream has no replay: every reconnect starts from a fresh snapshot.
- `service.py` (`TradingService`): enforces the opt-in gate, deduplicates submissions by idempotency key (a non-`error` key returns the recorded result with `duplicate: true`; a synchronous `error` record can be retried with the same key), records submissions/failures in state and audit, exposes `operation_status()`, and polls due pending operations (`GET .../operations/{id}`) as a recovery path for missed events.

The quantitative research package is a separate layer under `src/smart_trader/research/`: `data.py` downloads and caches Exness bid/ask candles with `/limits`-driven pagination and rate limiting; `indicators.py` provides dependency-free rolling indicators; `strategies.py` defines the candidate signal generators (SMA trend, Donchian breakout, Bollinger/RSI mean reversion, time-series momentum); `backtest.py` implements event-driven no-lookahead execution with spread costs and metrics; `search.py` runs the fixed train/validation/test evaluation, family selection, and report/CSV generation; `rolling.py` builds multi-fold rolling/anchored walk-forward windows, reselects each family per fold, and writes rolling reports/CSVs; `cli.py` is driven by `quant_research.py`. Research code should remain standard-library-only unless a concrete need justifies a new dependency.

Trading mutations under `/v1/trading/accounts/` are asynchronous: an HTTP 202 ACK returns `operation_id` and `client_request_id`, while the final result arrives as a `transaction_event` on `/v1/server-events/accounts/{id}/ws/events` or via `GET .../operations/{operation_id}` (retained 24 hours). Correlate ACKs, events, and operation status with `client_request_id`, which echoes the idempotency key. `TradingService`, `EventsFeed`, and `TradingState` implement this flow for order/position management. Not yet implemented: order/deal history reconciliation, account settings changes, and automated strategy execution.

## Reference material

[`doc/exness-api`](doc/exness-api/) is a 2026-12-16 snapshot of the Exness Developer Portal: 162 English Markdown pages, an official consolidated guide, and all four OpenAPI 3.1 specifications in raw YAML. [`index.md`](doc/exness-api/index.md) is the page index; [`openapi/trading.public.yaml`](doc/exness-api/openapi/trading.public.yaml) is the authoritative local source for request and response schemas. The rendered reference pages' schema tables are generated in the browser, so consult the OpenAPI YAML for complete definitions. Treat the snapshot as versioned reference material rather than editing it as project documentation.

For trading-state semantics, start with [`runtime-semantics.md`](doc/exness-api/pages/trading__guides__runtime-semantics.md). For signing details, start with [`request-signing.md`](doc/exness-api/pages/authentication__request-signing.md).

`.env` and private-key files are ignored by Git; `.env.example` documents the available variables.
