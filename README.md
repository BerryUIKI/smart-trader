# SmartTrader

An intelligent trading desk built on the Exness Trading API v1.0.2, aiming to become an MT5-like terminal: multi-instrument quotes and charts, orders/positions/history, risk gates, backtesting, automated strategies, and rule / ML / LLM research support.

Current progress: **Stage 0 (engineering foundation)** and **Stage 1 (read-only market-data desk)**. The Exness protocol layer lives in the reusable package `smart_trader.exness` with unit tests and a mock end-to-end test; `exness_minimal.py` remains as the smoke script. Stage 1 adds a market-data layer (instrument catalog, H1/H4/D1 candle backfill and incremental sync into SQLite, live watchlist quotes) and a read-only web terminal (`python -m smart_trader.desk`). Order placement is not implemented yet.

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
src/smart_trader/desk/       Read-only desk (FastAPI app + static terminal)
  config.py                  DESK_* settings
  service.py                 DeskService: wires session, data layer, quotes, account summary
  app.py                     FastAPI routes and WebSocket /ws/quotes
  static/                    Single-page terminal UI + vendored Lightweight Charts
  __main__.py                python -m smart_trader.desk entry point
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

### Read-only desk

```powershell
python -m smart_trader.desk
python -m smart_trader.desk --port 8123 --env-file D:/path/to/.env
```

Open <http://127.0.0.1:8000> after the startup line is printed. The terminal shows:

- **Account bar**: balance, equity, used margin, free margin, margin level (derived), leverage, DEMO/REAL badge, account id.
- **Market Watch**: live bid/ask/spread for the watchlist, pushed over WebSocket every 0.5 s from the ticks feed.
- **Candlestick chart**: H1/H4/D1 tabs (default H1) backed by the local SQLite cache; the first load backfills history, later loads sync incrementally, and the in-progress bar is updated from live bids. The chart refreshes every 30 s.
- **Toolbox**: read-only Positions and Orders tabs from the account snapshot (polled every 3 s).

Desk settings (in `.env` or environment variables; environment wins):

| Variable | Default | Meaning |
|---|---|---|
| `DESK_HOST` | `127.0.0.1` | Bind address |
| `DESK_PORT` | `8000` | Bind port |
| `DESK_WATCHLIST` | `EURUSD,GBPUSD,USDJPY,XAUUSD,US30,BTCUSD` | Comma-separated watchlist symbols (filtered to tradable instruments at startup) |
| `DESK_DB_PATH` | `data/desk.sqlite` | SQLite database path (`data/` is gitignored) |

Desk HTTP API:

- `GET /` — terminal page
- `GET /api/health` — service status, account id, watchlist, feed state
- `GET /api/account` — account details, live `account_state`, derived `free_margin`/`margin_level`, positions, orders
- `GET /api/instruments` — tradable instruments, active watchlist, watchlist conditions
- `GET /api/candles?instrument=EURUSD&timeframe=H1&bars=720` — cached/synced bid candles in ascending order (`H1`, `H4`, `D1`; `bars` optional, 1–5000)
- `GET /api/quotes` — latest quote snapshot
- `WS /ws/quotes` — pushes `{"type": "quotes", ...}` every 0.5 s

Candle history is cached in `data/desk.sqlite`; the service reads `max_candles_per_request` from `/limits` for pagination and paces candle requests to stay within the API's 2 requests/second limit. The desk is read-only: it never calls trading mutation endpoints.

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
- `tests/test_desk_service.py`: desk settings, account summary derivation, stale cache fallback
- `tests/test_desk_api.py`: FastAPI routes, static assets, WebSocket quote pushes (needs `httpx`)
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
- Only read-only endpoints are used so far; write endpoints such as order placement come in later stages with idempotency keys and auditing.
- All documentation, comments, commit messages, and PR descriptions are written in English.

## Third-party material

- `src/smart_trader/desk/static/vendor/lightweight-charts.standalone.production.js` is TradingView Lightweight Charts v4.2.0, vendored under the Apache License 2.0 (license header preserved).
- `doc/exness-api/` is a snapshot of the Exness Developer Portal documentation kept for local reference; it remains the property of Exness and is not project documentation.

## License

[Apache License 2.0](LICENSE)
