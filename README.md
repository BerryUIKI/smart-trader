# SmartTrader

[![CI](https://github.com/BerryUIKI/smart-trader/actions/workflows/ci.yml/badge.svg)](https://github.com/BerryUIKI/smart-trader/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

An intelligent trading desk built on the Exness Trading API v1.0.2, aiming to become an MT5-like terminal: multi-instrument quotes and charts, orders/positions/history, risk gates, backtesting, automated strategies, and rule / ML / LLM research support.

Current progress: **Stage 0 (engineering foundation)**, **Stage 1 (market-data desk)**, **Stage 2 (trading execution layer and opt-in order entry)**, **Stage 3 (risk gates, reconciliation, trading history, and kill switch)**, **Stage 4 (strategy runner, paper broker, and forward-test reporting)**, **Stage 5 (read-only intelligence: advisory briefs/reviews, optional Claude narrative, offline ML research, and expanded strategies)**, and **Stage 6 (isolated live-deployment profile: separate env/state, GET-only preflight, staged risk caps, explicit live acknowledgement, observation/scaling checklist, and daily live report)**. The Exness protocol layer lives in the reusable package `smart_trader.exness` with unit tests and a mock end-to-end test; `exness_minimal.py` remains as the smoke script. Stage 1 adds a market-data layer (instrument catalog, H1/H4/D1 candle backfill and incremental sync into SQLite, live watchlist quotes) and a web terminal (`python -m smart_trader.desk`). Stage 2 adds the `smart_trader.trading` package: async-ACK order submissions with idempotency keys and a SQLite audit log, the Server Events transaction feed, local trading state, operation status polling, and an order ticket / position and order management in the desk. Stage 3 adds pre-trade risk gates (`smart_trader.risk`) with an audit trail and a file-based kill switch, order/deal history sync with cursor pagination into SQLite, and a reconciliation pass (pending operations, REST snapshot, recent history) that runs at desk startup and on demand. Stage 4 adds the `smart_trader.runner` package: a closed-bar strategy runner reusing the research strategies, ATR-based stops and risk-per-trade sizing, a SQLite paper broker for forward testing, signal-only dry-run mode, opt-in demo execution through `TradingService`, a per-intent decision audit, a daily Markdown report, and a CLI (`python -m smart_trader.runner`). Stage 5 adds the `smart_trader.intelligence` package: deterministic daily briefs and trade reviews built from local audits, runner/paper state, account summaries, quotes, and cached candles, with an optional Claude-authored narrative that stays advisory and never enters the order path; an offline ML pipeline (causal features, three-class logistic regression, validation-selected confidence thresholds, promotion gates, JSON model registry, and rolling walk-forward evaluation); and an expanded research indicator/strategy library (EMA, MACD, stochastic, ATR, `trend_macd`, `meanrev_stochastic`). The desk exposes the intelligence reports in an Insights tab. Stage 6 adds the `smart_trader.live` package (`python -m smart_trader.live status|preflight|report|desk`): a dedicated live env file and state directory, isolation checks against the sibling demo profile, GET-only account preflight, stage-capped live risk limits, an explicit `LIVE_TRADING_ACK=1` gate, rejection of `RUNNER_MODE=demo`, and daily live-operations reports with observation/scaling checklists. Trading is disabled by default and must be explicitly enabled with `DESK_TRADING_ENABLED=1`; runner execution defaults to simulated paper mode and requires explicit configuration. Release history is tracked in [CHANGELOG.md](CHANGELOG.md).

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
  service.py                 DeskService: wires session, data layer, quotes, risk, trading, history, runner, intelligence, account summary
  app.py                     FastAPI routes (market data, trading, risk, runner, intelligence) and WebSocket /ws/quotes, /ws/trading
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
  pricing.py                 Shared Decimal quote conversion, margin and position-PnL helpers
  audit.py                   SQLite risk decisions and daily equity anchor state
src/smart_trader/runner/     Strategy runner and paper forward testing
  config.py                  RUNNER_* settings (mode, strategies, sizing, ATR stops)
  strategies.py              Strategy specs, closed-bar signals, ATR stops, risk sizing, idempotency keys
  paper.py                   PaperBroker: simulated fills, SL/TP exits, deals, equity curve, stats
  store.py                   RunnerStore: strategy bar state, demo position mapping, decision audit
  runner.py                  StrategyRunner: per-bar evaluation, risk gates, paper/demo execution, reports
  report.py                  Markdown forward-test report renderer
  __main__.py                python -m smart_trader.runner once|loop|status|report|reset
src/smart_trader/intelligence/ Advisory briefs, reviews, and offline ML research
  config.py                  INTEL_* settings (reports, model registry, optional LLM)
  service.py                 IntelligenceService: read-only context builders, briefs/reviews, LLM fallback
  render.py                  Deterministic Markdown brief/review renderers and advisory footer
  llm.py                     Optional Anthropic SDK client (no tools, sanitized prompts, refusal handling)
  features.py                Causal feature vectors and forward-return labels
  ml.py                      Logistic model training, gates, walk-forward, registry, ML reports/CSVs
  store.py                   SQLite report history
  __main__.py                python -m smart_trader.intelligence status|models|brief|review|train|walk-forward
src/smart_trader/live/       Isolated live-deployment profile and operations
  config.py                  LIVE_* settings, isolated paths, stage risk caps, static safety checks
  preflight.py               Read-only live preflight checks and masked account summaries
  observation.py             Observation metrics and manual scaling checklist
  status.py                  Offline live status payload
  report.py                  Daily live-operations Markdown report
  service.py                 Build the isolated live DeskService from a validated profile
  __main__.py                python -m smart_trader.live status|preflight|report|desk
src/smart_trader/research/   Quantitative research package (cached candles, indicators, strategies, backtest, walk-forward)
exness_minimal.py            Smoke script: discovery -> account -> candles -> ticks
quant_research.py            Quantitative research entry point
tests/                       pytest unit tests + mock e2e + desk API + intelligence + live tests
doc/exness-api/              Local Exness API reference snapshot (OpenAPI + pages)
```

## Quick start

```powershell
python -m pip install -r requirements.txt
```

For the optional Claude-authored narrative reports, install the `llm` extra with `python -m pip install -e ".[llm]"` (or `python -m pip install anthropic`). Deterministic briefs/reviews and the ML research pipeline work without it.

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
- **Toolbox**: Positions, Orders, Deals, History, Strategies and Insights tabs. Positions/Orders come from the live trading state once the Server Events snapshot has arrived (REST snapshot fallback before that). Deals are the locally cached deal history (synced at startup and by Reconcile). The History tab lists submitted operations; the Strategies and Insights tabs are described below. Trading actions (Close position, Modify order, Cancel order) are enabled only when trading is enabled.
- **Insights tab**: read-only intelligence status (promoted models, stored report counts, LLM availability), **Daily brief** and **Trade review** buttons, recent stored reports with **View**, and the selected Markdown report. LLM narratives remain opt-in via `INTEL_LLM_ENABLED=1`; reports are advisory only.
- **New Order ticket**: market, limit and stop orders with volume bounds from instrument conditions, SL/TP (marked required when the risk gates require them) and comment. The submit button is disabled while `DESK_TRADING_ENABLED` is off or the kill switch is active; risk rejections are shown with their reasons.
- **Header controls**: **Reconcile** polls pending operations, re-reads the REST snapshot and syncs recent order/deal history; **Kill switch** activates or deactivates the file-based emergency switch that blocks new orders while leaving close/cancel/SLTP actions allowed.
- **Strategies tab**: runner status (mode, auto on/off, last run), paper account metrics (equity, return, drawdown, trades, win rate), configured strategies and their last closed-bar signal/action, open runner positions and recent decisions, with **Run now** (evaluate one pass) and **Write report** buttons.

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
- `GET /api/runner/status` — runner configuration, strategy bar state, paper account stats and positions, recent decisions
- `POST /api/runner/run` — evaluate one runner pass (closed-bar signals, sizing, risk gates, paper/demo execution)
- `POST /api/runner/report` — write the Markdown forward-test report to `RUNNER_REPORT_PATH` and return its path and text
- `GET /api/intel/status` — read-only intelligence status: enabled flag, LLM availability, report counts, promoted models, and paths
- `GET /api/intel/reports?kind=daily_brief&limit=20&include_content=true` — stored intelligence reports, newest first (`kind`: `daily_brief` or `trade_review`; `limit` 1–100)
- `POST /api/intel/brief` — generate and store a daily brief; optional JSON body `{"use_llm": true|false, "timeframe": "H1"}`
- `POST /api/intel/review?limit=50` — generate and store a trade review; optional JSON body `{"use_llm": true|false, "timeframe": "H1"}`
- `WS /ws/quotes` — pushes `{"type": "quotes", ...}` every 0.5 s
- `WS /ws/trading` — pushes `{"type": "trading_state", ...}` every 0.5 s

Trading endpoints accept an optional `Idempotency-Key` header (or a key is generated). Accepted mutations return HTTP 202 with `operation_id`, `client_request_id` and `status`; the final result arrives through the Server Events `transaction_event` stream (with GET operation polling as a fallback). All submitted requests are recorded in the `trading_operations` table of `data/desk.sqlite`. Trading is opt-in: mutation endpoints return HTTP 400 until `DESK_TRADING_ENABLED` is truthy.

Every mutation is evaluated by the pre-trade risk engine before it is sent to Exness. New market positions and pending limit/stop orders must pass the kill switch, SL/TP requirements, per-trade risk, position/pending-order counts, notional and margin limits, daily loss, quote freshness, and account/instrument trading restrictions; risk data failures reject new exposure (fail closed). Closing positions, cancelling orders, attaching SLTP and modifying orders remain allowed, except that an order modification cannot remove an SL/TP required by the configuration. Rejections return HTTP 400 with the full reason list in `reasons`. Decisions are stored in the `risk_decisions` table and the daily loss anchor in `risk_state`; the kill switch is a file on disk (`data/KILL_SWITCH` by default), so it survives restarts and can also be engaged manually without the desk.

At startup the desk starts a background reconciliation pass over the last 7 days, then repeats it only when **Reconcile** is clicked. History sync uses `/limits` (`history_age_days`, `history_range_days`, rate limits) to split requests into valid windows and follows `next_cursor` pagination; orders and deals are cached in the `orders_history` and `deals_history` tables.

Candle history is cached in `data/desk.sqlite`; the service reads `max_candles_per_request` from `/limits` for pagination and paces candle requests to stay within the API's 2 requests/second limit.

### Strategy runner and forward testing

The strategy runner evaluates the research strategies on closed bars only (H1/H4/D1), once per newly closed bar per configured strategy. On a new bar it computes ATR-based stop-loss and take-profit levels, sizes the position from the configured risk percentage of account equity (aligned down to `volume_step`), normalizes the request through the trading validation layer, and checks it against the pre-trade risk gates. Every intent is recorded in the runner decision audit (bar time, signal, action, risk outcome and reasons, volume, prices, fill or operation reference).

```powershell
python -m smart_trader.runner once --wait-quotes 15   # start feeds, run one pass, print the summary
python -m smart_trader.runner loop                    # keep evaluating every RUNNER_INTERVAL_S
python -m smart_trader.runner status                  # offline status JSON
python -m smart_trader.runner report                  # write and print the forward-test report
python -m smart_trader.runner reset --yes             # clear local paper account and runner state
```

Strategies are configured as `SYMBOL:TIMEFRAME:FAMILY/NAME` (timeframe `H1`, `H4`, or `D1`; names come from `smart_trader.research.strategies.build_candidates()`, for example `EURUSD:H4:meanrev_rsi/rsi_21_30_80` or `XAUUSD:H4:trend_sma/sma_50_200`). Families: `trend_sma`, `trend_macd`, `breakout_donchian`, `meanrev_bollinger`, `meanrev_rsi`, `meanrev_stochastic`, `momentum_ts`. The existing research findings recommend treating H4 RSI(21, 30/80) as a lead only, not a proven strategy.

Modes (`RUNNER_MODE`):

- `paper` (default): market fills go to the local SQLite paper broker at the live ask/bid; SL/TP levels are monitored on each pass and close at the current bid/ask when crossed; swap, commission, and slippage beyond the quoted spread are not modeled. The paper account, deals, equity snapshots, and runner state live in `RUNNER_DB_PATH` (`data/runner.sqlite` by default).
- `signal`: runs sizing and the risk gates but records decisions without any execution (dry-run).
- `demo`: submits accepted orders on the Exness demo account through `TradingService`, so the desk's risk gates, idempotency keys, Server Events tracking, and trading audit apply. Requires both `RUNNER_MODE=demo` and `RUNNER_ENABLED=1`; it is never enabled by default. Demo execution is covered by tests with a simulated trading service; validate it on a demo account before relying on it, and keep `RUNNER_MODE=paper` or `signal` for routine forward testing.

The desk starts the runner loop automatically only when `RUNNER_ENABLED=1`; **Strategies → Run now** and `POST /api/runner/run` work manually in `paper`/`signal` mode even when auto-start is off. A Markdown report is written to `RUNNER_REPORT_PATH` once per UTC day on the first run of the day and on demand.

| Variable | Default | Meaning |
|---|---|---|
| `RUNNER_ENABLED` | `0` | `1` auto-starts the runner loop with the desk and is required for `demo` mode |
| `RUNNER_MODE` | `paper` | `paper`, `signal`, or `demo` |
| `RUNNER_STRATEGIES` | empty | Comma-separated `SYMBOL:TIMEFRAME:FAMILY/NAME` entries |
| `RUNNER_DB_PATH` | `data/runner.sqlite` | SQLite database for paper account, runner state, decisions |
| `RUNNER_REPORT_PATH` | `data/runner_report.md` | Forward-test Markdown report path |
| `RUNNER_INTERVAL_S` | `15` | Loop interval in seconds |
| `RUNNER_LOOKBACK_BARS` | `600` | Closed bars requested per evaluation (must cover the longest strategy lookback) |
| `RUNNER_INITIAL_BALANCE` | `3000` | Paper account starting balance |
| `RUNNER_PAPER_CURRENCY` | `USD` | Paper account currency |
| `RUNNER_PAPER_LEVERAGE` | `2000` | Paper account leverage |
| `RUNNER_RISK_PER_TRADE_PCT` | `0.5` | Risk budget per trade as % of paper/demo equity |
| `RUNNER_ATR_PERIOD` | `14` | ATR period for stop distance |
| `RUNNER_ATR_STOP_MULTIPLIER` | `2.0` | Stop distance = ATR × multiplier |
| `RUNNER_TAKE_PROFIT_RR` | `2.0` | Take-profit distance = stop distance × RR |

### Live deployment profile (isolation, preflight, staged risk, daily report)

The `smart_trader.live` package is the guarded path for a real account. It is **off by default in the sense that live order entry requires two explicit switches** and it never reuses demo credentials or runtime state.

- **Dedicated env file**: live configuration is read only from a dedicated file such as `.env.real` (`--env-file` or `LIVE_ENV_FILE`; `.env` is rejected). Ambient `EXN_*`, `DESK_*`, `RISK_*`, `RUNNER_*`, `INTEL_*`, `LIVE_*`, and `ANTHROPIC_API_KEY` environment variables are ignored while loading the live profile, so a shell configured for the demo desk cannot leak credentials, paths, or switches into live mode.
- **Isolated state**: all live runtime paths are forced under `LIVE_STATE_DIR` (default `data/live`): `desk.sqlite`, `runner.sqlite`, `intelligence.sqlite`, `KILL_SWITCH`, `reports/`, `models/`, and `.cache/`. Preflight fails if any live path overlaps the paths of a sibling demo `.env` profile.
- **Explicit live acknowledgement**: live order entry is armed only when both `DESK_TRADING_ENABLED=1` and `LIVE_TRADING_ACK=1` are present in the live env file. `DESK_TRADING_ENABLED=1` without `LIVE_TRADING_ACK=1` fails preflight and cannot start the live desk; otherwise the live desk runs read-only.
- **Risk gates forced on**: `RISK_ENABLED=0`, `RISK_REQUIRE_STOP_LOSS=0`, or `RISK_REQUIRE_TAKE_PROFIT=0` fail preflight. The live kill switch is always the isolated `LIVE_STATE_DIR/KILL_SWITCH` file; an active kill switch fails preflight.
- **Real account check**: preflight uses GET-only calls to verify `is_demo=false` (unless `LIVE_REQUIRE_REAL_ACCOUNT=0`), `account_id` matches, and reports `trade_mode` / `account_status` issues. It never submits, modifies, or cancels orders.
- **No demo runner on live**: `RUNNER_MODE=demo` is rejected in the live profile because it would submit to whatever account the credentials belong to. Runner evaluation remains paper/signal only; live order entry is manual through the live desk.
- **Staged risk caps**: configured risk limits are tightened (with a warning) to the active stage cap; stricter operator limits are preserved. Scaling is manual and never automatic.

| Stage | Name | Risk/trade | Max positions / instrument | Max pending | Notional ratio | Margin ratio | Daily loss | Quote age |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `1` | `observation` (default) | 0.25% | 1 / 1 | 1 | 1.0× | 0.15 | 1.0% | 15 s |
| `2` | `standard` | 0.50% | 2 / 1 | 2 | 2.0× | 0.25 | 1.5% | 15 s |
| `3` | `scaled` | 1.00% | 4 / 2 | 4 | 3.0× | 0.40 | 2.5% | 15 s |

```powershell
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real status
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real preflight --offline
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real preflight
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real report --offline
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real report
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real desk
```

- `status` prints isolation paths, stage caps, effective risk limits, trading gate state, safety checks, and the observation checklist as JSON.
- `preflight` runs local safety checks and (unless `--offline`) GET-only account/snapshot checks; `--json` prints the full payload. It exits 2 when any check fails.
- `report` writes `LIVE_STATE_DIR/reports/live_YYYY-MM-DD.md` with safety checks, effective limits, observation metrics/checklist, account/exposure snapshot, recent operations, risk decisions, and cached deals. It includes a read-only account snapshot unless `--offline` is passed; account identifiers are masked and order/position/deal IDs are omitted.
- `desk` starts the isolated live desk with stage-capped risk limits and the live trading gate. The UI and API are the same as the normal desk, but all state is isolated and live order entry is read-only unless both switches are set.
- **Observation and scaling checklist**: observation starts at `LIVE_OBSERVATION_START` or the first live trading operation. The daily report/status shows recorded days, closed deals, trading operation errors/pending operations, kill-switch state, and whether the manual checklist for the next stage passes (`LIVE_MIN_OBSERVATION_DAYS`, `LIVE_MIN_CLOSED_DEALS`). Passing never changes the stage automatically; update `LIVE_STAGE` deliberately after review.

Live profile settings (from the dedicated live env file; never reuse `.env`):

| Variable | Default | Meaning |
|---|---|---|
| `LIVE_ENV_FILE` or `--env-file` | `.env.real` | Dedicated live env file (selected before the live profile scrubs ambient config variables) |
| `LIVE_STATE_DIR` | `data/live` | Isolated live runtime directory (relative paths resolve against the live env file directory) |
| `LIVE_STAGE` | `1` | `1` observation, `2` standard, `3` scaled |
| `LIVE_TRADING_ACK` | `0` | `1` required together with `DESK_TRADING_ENABLED=1` to arm live order entry |
| `LIVE_REQUIRE_REAL_ACCOUNT` | `1` | Require preflight to verify `is_demo=false` |
| `LIVE_OBSERVATION_START` | unset | Optional ISO-8601 UTC observation start; defaults to the first live trading operation |
| `LIVE_MIN_OBSERVATION_DAYS` | `14` | Minimum observed days for the next-stage checklist |
| `LIVE_MIN_CLOSED_DEALS` | `10` | Minimum cached close deals for the next-stage checklist |

The live profile has unit tests with fake sessions and offline stores; **no live or demo order was submitted as part of Stage 6 verification**. Always run `preflight`, start with stage 1 and a small live account allocation, and verify the account in the Exness portal before arming `LIVE_TRADING_ACK=1`.

### Intelligence: advisory briefs, reviews, and ML research

The `smart_trader.intelligence` package is **read-only and advisory**. `IntelligenceService` receives read interfaces to local audits, runner/paper state, account summaries, quotes, and cached candles — it holds no trading client and can never submit, modify, or cancel orders. Deterministic Markdown briefs and reviews are always generated first; the optional Claude narrative is layered on top and any LLM failure falls back to the deterministic report (recorded in `llm_error`). Reports are saved under `INTEL_REPORT_DIR` and recorded in `INTEL_DB_PATH`.

```powershell
python -m smart_trader.intelligence status
python -m smart_trader.intelligence models
python -m smart_trader.intelligence brief --no-llm
python -m smart_trader.intelligence brief --timeframe H4 --json
python -m smart_trader.intelligence review --limit 50 --no-llm
```

- **Daily brief**: account/exposure summary, open demo and paper positions, today's operations, risk-gate and runner decisions, kill-switch state, watchlist market metrics (short/long-bar change, SMA gap, RSI, ATR%, range position), quotes, and deterministic follow-up suggestions.
- **Trade review**: recent operations and their statuses, risk-gate and runner decision summaries with rejection reasons, closed paper trades, cached demo deals, market context, and deterministic follow-up suggestions.
- **Optional Claude narrative**: disabled by default (`INTEL_LLM_ENABLED=0`). When enabled (with `INTEL_LLM_API_KEY` or `ANTHROPIC_API_KEY`), `smart_trader.intelligence.llm` calls Claude through the official Anthropic Python SDK (`anthropic`) with no tools, server-side model fallback enabled, and a sanitized prompt that strips account, position, order, operation, and deal identifiers plus credentials. Every report ends with an advisory-only footer. Install the optional extra with `python -m pip install -e ".[llm]"`; the LLM client is never needed for deterministic reports or ML research.

The offline ML pipeline (`features.py`, `ml.py`) trains per-instrument three-class softmax logistic regression models using only the standard library:

- **Features** are causal from closed bars only: 1/4/24-bar returns, SMA20/SMA50 gaps, 20-bar volatility, RSI(14), Bollinger z-score, ATR(14)%, 20-bar range position, volume ratio, and candle body. Warm-up rows are skipped.
- **Labels** are the sign of the forward close-to-close return over `--horizon` bars with a neutral band of `--label-threshold-bps`; training samples whose label extends past the training window are excluded.
- **Evaluation**: train on the first window, select the confidence threshold on validation, and evaluate the test window once. Promotion requires minimum trade counts and Sharpe/return thresholds on both validation and test; accepted models are written atomically as JSON into `INTEL_MODEL_DIR` (`{INSTRUMENT}_{TIMEFRAME}_h{horizon}.json`). Walk-forward retrains per rolling fold and reports stability across folds. Promoted models are research artifacts; nothing automatically connects them to order execution or the strategy runner.

```powershell
python -m smart_trader.intelligence train --no-fetch --timeframe H4 --output-dir research_ml
python -m smart_trader.intelligence train --no-fetch --timeframe H4 --no-promote
python -m smart_trader.intelligence walk-forward --no-fetch --timeframe H4 \
  --train-months 18 --validation-months 6 --test-months 6 --output-dir research_ml_walk_forward
```

Without `--no-fetch`, `train` and `walk-forward` top up the research candle cache from read-only Exness market-data endpoints using the same `--env-file`, `--cache-dir`, and `/limits` pacing as `quant_research.py`. `train` writes `ml_report.md` and `ml_summary.csv`; `walk-forward` writes `ml_walk_forward_report.md` and `ml_walk_forward.csv`.

| Variable | Default | Meaning |
|---|---|---|
| `INTEL_ENABLED` | `1` | Master switch for intelligence reports (read-only when enabled) |
| `INTEL_DB_PATH` | `data/intelligence.sqlite` | SQLite database for stored reports and metadata |
| `INTEL_REPORT_DIR` | `data/intel_reports` | Markdown report output directory |
| `INTEL_MODEL_DIR` | `data/models` | Promoted ML model registry directory |
| `INTEL_LOOKBACK_BARS` | `120` | Closed bars requested per market in brief/review context |
| `INTEL_TIMEFRAME` | `H1` | Default market-context timeframe (`H1`, `H4`, `D1`) |
| `INTEL_LLM_ENABLED` | `0` | `1` enables the optional Claude narrative; deterministic reports are always available |
| `INTEL_LLM_MODEL` | `claude-opus-5-6` | Anthropic model id used for narrative reports |
| `INTEL_LLM_API_KEY` | unset | Anthropic API key; falls back to `ANTHROPIC_API_KEY` (never logged or committed) |
| `INTEL_LLM_MAX_TOKENS` | `4096` | Maximum output tokens for narrative reports (256–16000) |
| `INTEL_LLM_EFFORT` | `medium` | Reasoning effort: `low`, `medium`, `high`, `xhigh`, or `max` |

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

GitHub Actions runs the test suite on Python 3.10, 3.11, and 3.12 plus the offline signing self-test (`.github/workflows/ci.yml`). The tests need no credentials or network access.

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
- `tests/test_desk_service.py`: desk settings, account summary derivation, stale cache fallback, risk status, kill switch, history/reconcile payloads, runner status/run/report/reset, intelligence status/brief/review/reports
- `tests/test_desk_api.py`: FastAPI routes, static assets, WebSocket quote pushes (needs `httpx`)
- `tests/test_desk_trading_api.py`: FastAPI trading, history, reconcile, risk, runner, and intelligence routes, error mapping, trading WebSocket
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
- `tests/test_runner_config.py`: `RUNNER_*` defaults, overrides, strategy parsing, and validation errors
- `tests/test_runner_strategies.py`: strategy parsing, closed-bar filtering, signals, ATR, stop prices, volume sizing, deterministic keys
- `tests/test_runner_paper.py`: paper fills, idempotency, SL/TP marks, profit conversion, equity snapshots, stats, reset
- `tests/test_runner.py`: runner paper/signal/demo flows, transient quote retries, kill-switch rejection, mark-to-market audit, report/reset, runner thread
- `tests/test_runner_cli.py`: runner CLI status/report/reset/once commands
- `tests/test_research_*.py`: research indicators (including EMA/MACD/stochastic/ATR), strategy candidates, backtest, and data helpers
- `tests/test_intelligence_config.py`: `INTEL_*` defaults, overrides, validation, and API-key precedence
- `tests/test_intelligence_llm.py`: Anthropic SDK request shape (no tools, server-side fallback), refusals, errors, and prompt builders
- `tests/test_intelligence_briefing.py`: deterministic and LLM briefs/reviews, context sanitization, LLM fallback, report files/store
- `tests/test_intelligence_ml.py`: causal features, labels, logistic training, threshold selection, promotion gates, registry, walk-forward reports
- `tests/test_intelligence_cli.py`: offline CLI `status`, `models`, `brief`, `review`, `train`, and `walk-forward`
- `tests/test_live_config.py`: `LIVE_*` settings/caps, env-file isolation, path isolation, static checks, live service wiring
- `tests/test_live_preflight.py`: offline and GET-only account preflight, demo/wrong-account detection, error checks
- `tests/test_live_report.py`: observation metrics, scaling checklist, status payload, daily report rendering/storage
- `tests/test_live_cli.py`: `smart_trader.live` `status`, `preflight`, `report`, and desk parser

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
- The candidate grid includes SMA and MACD trend, Donchian breakout, Bollinger/RSI/stochastic mean reversion, and time-series momentum families (87 candidates across 7 families). Shared candle-universe loading lives in `smart_trader.research.universe` and is used by both `quant_research.py` and the intelligence CLI.
- The current backtest does not model overnight swap, commission, or slippage and must not be used directly as a basis for live trading.

## Conventions

- Credentials live only in `.env` or environment variables: never committed, printed, or logged.
- All timestamps are UTC.
- Trading mutations are opt-in (`DESK_TRADING_ENABLED=1`), always carry an idempotency key, are correlated through `client_request_id` / `operation_id`, pass pre-trade risk gates, and are recorded in the local trading and risk audit tables. Never log signed headers or private keys.
- The strategy runner is paper-first (`RUNNER_MODE=paper` or `signal`); `demo` mode requires explicit `RUNNER_MODE=demo` and `RUNNER_ENABLED=1`, and runner fills or decisions are simulation/audit output unless demo orders are confirmed through `TradingService`.
- The intelligence layer is advisory and read-only: it holds no trading client, cannot submit/modify/cancel orders, keeps LLM access disabled by default, strips account/order/position identifiers and credentials before any LLM request, and falls back to deterministic reports on LLM errors. LLM narratives and ML models are research artifacts, not trading instructions or automatic execution logic.
- The live profile is isolated by design: use a dedicated `.env.real` and `LIVE_STATE_DIR`, arm order entry only with both `DESK_TRADING_ENABLED=1` and `LIVE_TRADING_ACK=1`, never disable live risk gates or stage caps, and never use `RUNNER_MODE=demo` in the live profile. Live preflight/report account reads are GET-only and mask account IDs; live scaling is a manual decision.
- Local runtime state lives under the gitignored `data/` directory: `data/desk.sqlite` (desk/risk/history), `data/runner.sqlite` (paper/runner state), `data/intelligence.sqlite` (reports), `data/intel_reports/` (Markdown reports), `data/models/` (promoted ML models), `data/live/` (isolated live state), and the kill switch (`data/KILL_SWITCH` by default). `.env.*` files such as `.env.real` are gitignored.
- All documentation, comments, commit messages, and PR descriptions are written in English.

## Third-party material

- `src/smart_trader/desk/static/vendor/lightweight-charts.standalone.production.js` is TradingView Lightweight Charts v4.2.0, vendored under the Apache License 2.0 (license header preserved).
- `doc/exness-api/` is a snapshot of the Exness Developer Portal documentation kept for local reference; it remains the property of Exness and is not project documentation.

## Disclaimer and trading risk

SmartTrader is software for research, paper trading, and self-hosted execution through the Exness API. It is not affiliated with, endorsed by, or sponsored by Exness. "Exness" and related marks belong to their respective owners.

Trading leveraged foreign exchange, metals, indices, and crypto carries a high risk of loss. Nothing in this repository is investment advice or a recommendation to trade. Research results and backtests are in-sample or walk-forward simulations that do not model swap, commission, or slippage beyond quoted spreads, and past performance does not guarantee future results. LLM-generated narratives can be incomplete or wrong; verify them against the underlying data and never treat them as instructions to trade.

You are responsible for your own credentials, account settings, and orders:

- Keep credentials in `.env` or environment variables and never share them.
- Trading is disabled by default; enable it deliberately and test on a demo account first. For live use, run `python -m smart_trader.live preflight`, start at `LIVE_STAGE=1`, and keep `LIVE_TRADING_ACK=0` until you have verified the isolated live profile and account.
- The desk is a local, single-user application with no built-in authentication. Keep it bound to `127.0.0.1` (the default) or place it behind an authenticated TLS reverse proxy.
- Use the pre-trade risk gates and kill switch as a safety net, not as a guarantee.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup and pull request guidelines. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md); do not open public issues for security problems.

## License

SmartTrader is released under the [Apache License 2.0](LICENSE).
