# SmartTrader

An intelligent trading desk built on the Exness Trading API v1.0.2, aiming to become an MT5-like terminal: multi-instrument quotes and charts, orders/positions/history, risk gates, backtesting, automated strategies, and rule / ML / LLM research support.

Current progress: **Stage 0 (engineering foundation)**, **Stage 1 (market-data desk)**, **Stage 2 (trading execution layer and opt-in order entry)**, and **Stage 3 (risk gates, reconciliation, trading history, and kill switch)**. The Exness protocol layer lives in the reusable package `smart_trader.exness` with unit tests and a mock end-to-end test; `exness_minimal.py` remains as the smoke script. Stage 1 adds a market-data layer (instrument catalog, H1/H4/D1 candle backfill and incremental sync into SQLite, live watchlist quotes) and a web terminal (`python -m smart_trader.desk`). Stage 2 adds the `smart_trader.trading` package: async-ACK order submissions with idempotency keys and a SQLite audit log, the Server Events transaction feed, local trading state, operation status polling, and an order ticket / position and order management in the desk. Stage 3 adds pre-trade risk gates (`smart_trader.risk`) with an audit trail and a file-based kill switch, order/deal history sync with cursor pagination into SQLite, and a reconciliation pass (pending operations, REST snapshot, recent history) that runs at desk startup and on demand. Trading is disabled by default and must be explicitly enabled with `DESK_TRADING_ENABLED=1`; automated strategy execution is not implemented yet.

## Directory structure

```text
src/smart_trader/exness/     Exness protocol layer
  signing.py                 Ed25519 request signing, private-key parsing, documented test vector
  config.py                  .env / environment configuration loading and validation
  transport.py               HTTP calls, ExnessClient (retries/backoff/Retry-After)
  session.py                 Access-point resolution and rediscovery wrapper
  discovery.py               Access Point discovery and caching
  market_data.py             Candle time ranges, /limits parsing
  ticks.py                   ticks WebSocket subscription
  errors.py                  Exceptions and error hints
src/smart_trader/data/       Market-data layer
  store.py                   SQLite (WAL) store: instruments, conditions, candles
  catalog.py                 Instrument catalog and per-instrument conditions cache
  candles.py                 Candle backfill, incremental sync, request pacing
  quotes.py                  QuoteStore and the reconnecting TicksFeed thread
src/smart_trader/desk/       Desk (FastAPI app + static terminal)
  config.py                  DESK_* settings, including the trading switch
  service.py                 DeskService: wires session, data layer, quotes, risk, trading, history, account summary
  app.py                     FastAPI routes (market data, trading, risk) and WebSocket /ws/quotes, /ws/trading
  static/                    Single-page terminal UI + vendored Lightweight Charts
  __main__.py                python -m smart_trader.desk entry point
src/smart_trader/trading/    Trading execution layer
  validation.py              Order request validation and decimal-string normalization
  client.py                  Async-ACK order/position REST calls with idempotency keys
  audit.py                   SQLite audit log of submitted operations
  state.py                   Local positions/orders/account state from snapshots and transaction events
  events.py                  Reconnecting Server Events WebSocket feed
  history.py                 Orders/deals history sync (cursor pagination, /limits windows) and SQLite cache
  service.py                 Opt-in gate, risk check, submissions, operation status polling, reconciliation
src/smart_trader/risk/       Pre-trade risk gates
  config.py                  RISK_* settings (Decimal limits, kill switch path)
  engine.py                  RiskEngine: gates, currency/margin math, decisions, kill switch, status metrics
  audit.py                   SQLite risk decisions and daily equity anchor state
src/smart_trader/research/   Quantitative research package
exness_minimal.py            Smoke script: discovery -> account -> candles -> ticks
quant_research.py            Quantitative research entry point
tests/                       pytest unit tests + mock e2e + desk API tests
doc/exness-api/              Local Exness API reference snapshot (OpenAPI + pages)
```

## Quick start

```powershell
python -m pip install -r requirements.txt
```

Create `.env` in the repository root (key names are in `.env.example`; `.env` is ignored by `.gitignore`):

```powershell
python exness_minimal.py --self-test      # validate signing against the documented vector, offline
python exness_minimal.py                  # discovery -> account -> candles -> ticks
python exness_minimal.py --skip-ticks     # REST only
python exness_minimal.py --refresh-ap     # ignore the cached Access Point and rediscover
```

Other options: `--instrument`, `--timeframe`, `--candles`, `--ticks-seconds`, `--env-file`, `--cache-file` (see `--help`).

### Desk

```powershell
python -m smart_trader.desk
python -m smart_trader.desk --port 8123 --env-file D:/path/to/.env
$env:DESK_TRADING_ENABLED = "1"; python -m smart_trader.desk   # enable order entry
```

Open <http://127.0.0.1:8000> after the startup line is printed. The terminal shows:

- **Account bar**: balance, equity, used margin, free margin, margin level (derived), leverage, DEMO/REAL badge, account id.
- **Market Watch**: live bid/ask/spread for the watchlist, pushed over WebSocket every 0.5 s from the ticks feed.
- **Candlestick chart**: H1/H4/D1 tabs (default H1) backed by the local SQLite cache; the first load backfills history, later loads sync incrementally, and the in-progress bar is updated from live bids. The chart refreshes every 30 s.
- **Toolbox**: Positions, Orders, Deals and History tabs. Positions/Orders come from the live trading state once the Server Events snapshot has arrived (REST snapshot fallback before that). Deals are the locally cached deal history (synced at startup and by Reconcile). The History tab lists submitted operations. Trading actions (Close position, Modify order, Cancel order) are enabled only when trading is enabled.
- **New Order ticket**: market, limit and stop orders with volume bounds from instrument conditions, SL/TP (marked required when the risk gates require them) and comment. The submit button is disabled while `DESK_TRADING_ENABLED` is off or the kill switch is active; risk rejections are shown with their reasons.
- **Header controls**: **Reconcile** polls pending operations, re-reads the REST snapshot and syncs recent order/deal history; **Kill switch** activates or deactivates the file-based emergency switch that blocks new orders while leaving close/cancel/SLTP actions allowed.

Desk settings (in `.env` or environment variables; environment wins):

| Variable | Default | Meaning |
|---|---|---|
| `DESK_HOST` | `127.0.0.1` | Bind address |
| `DESK_PORT` | `8000` | Bind port |
| `DESK_WATCHLIST` | `EURUSD,GBPUSD,USDJPY,XAUUSD,US30,BTCUSD` | Comma-separated watchlist symbols (filtered to tradable instruments at startup) |
| `DESK_DB_PATH` | `data/desk.sqlite` | SQLite database path (`data/` is gitignored) |
| `DESK_TRADING_ENABLED` | `0` | `1`/`true`/`yes`/`on` enables order entry; otherwise the desk is read-only and rejects mutations with HTTP 400 |

Risk gate settings (same `.env` / environment mechanism; set a numeric limit to `0` to disable that gate):

| Variable | Default | Meaning |
|---|---|---|
| `RISK_ENABLED` | `1` | Master switch for all pre-trade risk gates |
| `RISK_KILL_SWITCH_FILE` | `data/KILL_SWITCH` | File whose existence blocks new orders/positions (relative paths resolve against the `.env` directory) |
| `RISK_REQUIRE_STOP_LOSS` | `1` | Require a stop loss on new market and pending limit/stop orders |
| `RISK_REQUIRE_TAKE_PROFIT` | `1` | Require a take profit on new market and pending limit/stop orders |
| `RISK_MAX_RISK_PER_TRADE_PCT` | `1.0` | Maximum loss at the stop loss as % of account equity |
| `RISK_MAX_POSITIONS` | `5` | Maximum open positions plus pending orders |
| `RISK_MAX_POSITIONS_PER_INSTRUMENT` | `1` | Maximum open positions plus pending orders per instrument |
| `RISK_MAX_PENDING_ORDERS` | `10` | Maximum pending limit/stop orders |
| `RISK_MAX_NOTIONAL_RATIO` | `5.0` | Maximum projected notional exposure as a multiple of equity |
| `RISK_MAX_MARGIN_RATIO` | `0.5` | Maximum projected used margin as a fraction of equity |
| `RISK_MAX_DAILY_LOSS_PCT` | `3.0` | Daily loss limit as % of the UTC-day opening equity anchor |
| `RISK_MAX_QUOTE_AGE_S` | `15` | Maximum age in seconds of the quote used for risk pricing |

Desk HTTP API:

- `GET /` — terminal page
- `GET /api/health` — service status, account id, watchlist, feed state
- `GET /api/account` — account details, live `account_state`, derived `free_margin`/`margin_level`, positions, orders
- `GET /api/instruments` — tradable instruments, active watchlist, watchlist conditions
- `GET /api/candles?instrument=EURUSD&timeframe=H1&bars=720` — cached/synced bid candles in ascending order (`H1`, `H4`, `D1`; `bars` optional, 1–5000)
- `GET /api/quotes` — latest quote snapshot
- `GET /api/trading/state` — local trading state (open positions, active orders, account state, operation history, events feed status, `enabled` flag)
- `POST /api/trading/positions` — open a position at market (JSON: `instrument`, `side`, `volume`, optional `price`, `deviation`, `stop_loss_price`, `take_profit_price`, `comment`)
- `POST /api/trading/orders` — place a pending `limit`/`stop` order (with `price`) or an `sltp` order for a `position_id`
- `PATCH /api/trading/orders/{order_id}` — modify `price`, `stop_loss_price`, `take_profit_price` (send `null` to remove SL/TP); omitted fields stay unchanged
- `DELETE /api/trading/orders/{order_id}` — cancel a pending/SLTP order
- `DELETE /api/trading/positions/{position_id}` — close a position; optional query `volume` for a partial close, `price`, `deviation`, `close_by_position_id`
- `GET /api/trading/operations/{operation_id}` — poll an asynchronous operation's status
- `GET /api/trading/history?kind=deals&limit=100` — locally cached history, newest first (`kind`: `deals` or `orders`, `limit` 1–500)
- `POST /api/trading/reconcile?days=7` — poll pending operations, apply the REST snapshot to local state, and sync order/deal history (optional `days` 1–30; defaults to the account's `history_age_days` from `/limits`)
- `GET /api/risk` — risk gate status: enabled flag, kill switch state, active limits, current account/exposure metrics and the latest decisions
- `POST /api/risk/kill-switch` — body `{"active": true|false, "reason": "..."}`; writes or removes the kill switch file
- `WS /ws/quotes` — pushes `{"type": "quotes", ...}` every 0.5 s
- `WS /ws/trading` — pushes `{"type": "trading_state", ...}` every 0.5 s

Trading endpoints accept an optional `Idempotency-Key` header (or a key is generated). Accepted mutations return HTTP 202 with `operation_id`, `client_request_id` and `status`; the final result arrives through the Server Events `transaction_event` stream (with GET operation polling as a fallback). All submitted requests are recorded in the `trading_operations` table of `data/desk.sqlite`. Trading is opt-in: mutation endpoints return HTTP 400 until `DESK_TRADING_ENABLED` is truthy.

Every mutation is evaluated by the pre-trade risk engine before it is sent to Exness. New market positions and pending limit/stop orders must pass the kill switch, SL/TP requirements, per-trade risk, position/pending-order counts, notional and margin limits, daily loss, quote freshness, and account/instrument trading restrictions; risk data failures reject new exposure (fail closed). Closing positions, cancelling orders, attaching SLTP and modifying orders remain allowed, except that an order modification cannot remove an SL/TP required by the configuration. Rejections return HTTP 400 with the full reason list in `reasons`. Decisions are stored in the `risk_decisions` table and the daily loss anchor in `risk_state`; the kill switch is a file on disk (`data/KILL_SWITCH` by default), so it survives restarts and can also be engaged manually without the desk.

At startup the desk starts a background reconciliation pass over the last 7 days, then repeats it only when **Reconcile** is clicked. History sync uses `/limits` (`history_age_days`, `history_range_days`, rate limits) to split requests into valid windows and follows `next_cursor` pagination; orders and deals are cached in the `orders_history` and `deals_history` tables.

Candle history is cached in `data/desk.sqlite`; the service reads `max_candles_per_request` from `/limits` for pagination and paces candle requests to stay within the API's 2 requests/second limit.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

- `tests/test_signing.py`: official signing test vector (hex / PEM), body_hash, idempotency key
- `tests/test_config.py`: .env parsing, URL validation, configuration overrides
- `tests/test_market_data.py`: candle time ranges, max_candles parsing
- `tests/test_transport.py`: retries/backoff/Retry-After, no automatic retry on 429, no redirect following
- `tests/test_discovery.py`: Access Point cache and fallback
- `tests/test_mock_e2e.py`: starts a local mock REST + WebSocket server, runs the real `exness_minimal.py`, and verifies every request signature
- `tests/test_session.py`: access-point resolution and rediscovery on failure
- `tests/test_store.py`: SQLite instrument/conditions/candle storage
- `tests/test_candles.py`: candle backfill, limits pagination, boundary filtering, incremental sync, throttling
- `tests/test_quotes.py`: quote store and ticks feed subscribe/reconnect against a local WebSocket server
- `tests/test_desk_service.py`: desk settings, account summary derivation, stale cache fallback, risk status, kill switch, history/reconcile payloads
- `tests/test_desk_api.py`: FastAPI routes, static assets, WebSocket quote pushes (needs `httpx`)
- `tests/test_desk_trading_api.py`: FastAPI trading, history, reconcile and risk routes, error mapping, trading WebSocket
- `tests/test_trading_validation.py`: volume/price/decimal rules, order payload builders, idempotency keys
- `tests/test_trading_client.py`: signed mutation requests, idempotency keys, close-position query params
- `tests/test_trading_audit.py`: SQLite audit log record/update/list and persistence
- `tests/test_trading_state.py`: snapshots, transaction events, operation correlation, account state events
- `tests/test_trading_events.py`: Server Events WebSocket feed subscribe/apply/reconnect against a local server
- `tests/test_trading_history.py`: history store upserts/order, cursor pagination, `/limits` window chunking, incremental overlap
- `tests/test_trading_service.py`: opt-in gate, duplicate key handling, error auditing, operation polling
- `tests/test_trading_service_risk.py`: risk approval/rejection in submissions, action mapping, real risk engine gating, reconciliation summary and failure reporting
- `tests/test_risk_config.py`: `RISK_*` defaults, overrides, and validation errors
- `tests/test_risk_audit.py`: risk decision log and state persistence
- `tests/test_risk_engine.py`: risk gates (SL/TP, per-trade risk, counts, notional, margin, daily loss, quotes, restrictions), currency/margin conversions, kill switch, fail-closed data errors, modify rules, status metrics
- `tests/test_research_*.py`: research indicators, strategies, backtest, and data helpers

## Quantitative research

The research entry point is `quant_research.py`; the core lives in `src/smart_trader/research/`:
cached candles (`.cache/candles/`), no-lookahead bid/ask backtesting, candidate strategies and parameter grids, walk-forward splits, and Markdown/CSV reports.

```powershell
python quant_research.py fetch --timeframe H1
python quant_research.py run --timeframe H4 --no-fetch --output-dir research_h4
python quant_research.py run --timeframe H1 --no-fetch --output-dir research
python quant_research.py rolling --timeframe H4 --no-fetch --output-dir research_rolling_h4
```

- `fetch` only touches read-only market-data endpoints, paginating and rate-limiting according to `/limits`.
- `run` tops up the cache first by default; add `--no-fetch` to use the local cache only.
- `rolling` runs multi-fold rolling walk-forward validation. Defaults are an 18-month training window, 6-month validation window, 6-month test window, and 6-month step; each fold selects parameters using only that fold's train/validation data. Use `--anchored` for a growing training window or adjust `--train-months`, `--validation-months`, `--test-months`, and `--step-months`.
- Initial reports and conclusions for H1/H4/D1 are in `research/FINDINGS.md` and `research*/strategy_report.md`; rolling results are in `research_rolling_h4/rolling_report.md` and `research_rolling_h1/rolling_report.md`.
- The current backtest does not model overnight swap, commission, or slippage and must not be used directly as a basis for live trading.

## Conventions

- Credentials live only in `.env` or environment variables: never committed, printed, or logged.
- All timestamps are UTC.
- Trading mutations are opt-in (`DESK_TRADING_ENABLED=1`), always carry an idempotency key, are correlated through `client_request_id` / `operation_id`, pass pre-trade risk gates, and are recorded in the local trading and risk audit tables. Never log signed headers or private keys.
- The kill switch (`data/KILL_SWITCH` by default) and the SQLite databases (`data/desk.sqlite`, including risk and history tables) are local runtime state under the gitignored `data/` directory.
- All documentation, comments, commit messages, and PR descriptions are written in English.

## Third-party material

- `src/smart_trader/desk/static/vendor/lightweight-charts.standalone.production.js` is TradingView Lightweight Charts v4.2.0, vendored under the Apache License 2.0 (license header preserved).
- `doc/exness-api/` is a snapshot of the Exness Developer Portal documentation kept for local reference; it remains the property of Exness and is not project documentation.

## License

[Apache License 2.0](LICENSE)
