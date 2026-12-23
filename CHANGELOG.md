# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Read-only intelligence layer (`smart_trader.intelligence`): deterministic
  and optional Claude-narrative daily briefs and trade reviews built from
  local audits, runner/paper state, account summary, quotes, and cached
  candles; Markdown reports and SQLite history; CLI (`python -m
  smart_trader.intelligence status|models|brief|review`); desk API routes
  and Insights tab. The intelligence service has no trading client and can
  never place, modify, or cancel orders; LLM access is disabled by default
  and receives sanitized context without account, order, position, or
  credential identifiers.
- Offline ML research pipeline: causal technical features, forward-return
  three-class labels, deterministic softmax logistic regression implemented
  with the standard library, validation-selected confidence thresholds,
  single-use test evaluation, promotion gates, JSON model registry, and
  rolling walk-forward evaluation (`python -m smart_trader.intelligence
  train|walk-forward`).
- Optional `llm` extra in `pyproject.toml` (Anthropic Python SDK) for
  narrative reports; deterministic reports and the ML pipeline need no
  extra dependency.
- Expanded research indicator and strategy library: EMA, MACD, stochastic,
  and ATR indicators plus `trend_macd` and `meanrev_stochastic` candidate
  families (87 candidates across 7 families).
- Isolated live-deployment profile (`smart_trader.live`, entry point
  `python -m smart_trader.live status|preflight|report|desk`): loads
  configuration only from a dedicated live env file (for example
  `.env.real`), ignores ambient runtime environment variables, forces
  SQLite databases, caches, the kill switch, reports, and the model registry
  under `LIVE_STATE_DIR`, and rejects path overlaps with a sibling demo
  `.env` profile. Adds static live safety checks, GET-only account
  preflight, staged risk caps (`observation`, `standard`, `scaled`), an
  explicit `LIVE_TRADING_ACK=1` gate for live order entry, rejection of
  `RUNNER_MODE=demo`, observation/scaling checklist metrics, and a daily
  live-operations Markdown report with masked account identifiers.

### Changed

- Shared candle-universe loading for `quant_research.py` and the
  intelligence CLI moved into `smart_trader.research.universe`.

## [0.1.0] - 2026-12-23

First public open-source release.

### Added

- Protocol layer (`smart_trader.exness`): Ed25519 request signing for the
  Exness Trading API v1.0.2, Access Point discovery with cache, HTTP
  transport with bounded retries and `Retry-After` handling, `/limits`
  helpers, and a reconnecting ticks WebSocket subscription.
- Offline signing self-test and local mock end-to-end test, plus the
  `exness_minimal.py` smoke script.
- Market-data layer: SQLite WAL store for instruments, conditions, and
  candles; catalog and conditions cache; chunked and paced candle
  backfill/incremental sync; thread-safe quote store and reconnecting
  ticks feed.
- Web desk (`python -m smart_trader.desk`): FastAPI API and static
  single-page terminal with account bar, Market Watch, candlestick chart
  (Lightweight Charts), positions/orders/deals/history toolbox, New Order
  ticket, reconcile and kill-switch controls.
- Trading execution layer: request validation and normalization,
  idempotency keys, SQLite trading audit log, local trading state from
  snapshots and Server Events, exchange operation polling, order/deal
  history sync with cursor pagination, and reconciliation.
- Pre-trade risk gates (`smart_trader.risk`): opt-in kill switch file,
  SL/TP requirements, per-trade risk, position and pending-order counts,
  notional and margin limits, daily loss anchor, quote freshness,
  account/instrument restrictions, fail-closed data handling, risk audit
  log, and shared quote-conversion/margin/PnL pricing helpers.
- Strategy runner (`smart_trader.runner`): closed-bar evaluation of the
  research strategies, ATR-based stops and risk-per-trade sizing,
  deterministic idempotency keys, decision audit, Markdown forward-test
  report, CLI (`once`, `loop`, `status`, `report`, `reset`), and desk
  Strategies tab/API routes.
- Paper broker: simulated market fills at live bid/ask, mark-to-market
  SL/TP exits, deals, equity snapshots, and performance statistics.
- Runner modes: `paper` (default), `signal` (dry-run), and opt-in `demo`
  execution through `TradingService` (requires `RUNNER_ENABLED=1`).
- Quantitative research package: cached read-only candle download,
  indicators, candidate strategies, no-lookahead backtesting, grid search
  with train/validation/test splits, rolling walk-forward validation,
  and generated research reports.
- Open-source project files: Apache-2.0 license, contributing guide,
  security policy, issue/PR templates, changelog, and GitHub Actions CI
  running the test suite on Python 3.10-3.12 plus the signing self-test.

### Security

- Trading mutations are disabled by default (`DESK_TRADING_ENABLED=0`).
- Credentials are read only from `.env` or environment variables; runtime
  databases, caches, and keys are gitignored and never logged.
- The desk binds to `127.0.0.1` by default and has no built-in
  authentication; use a reverse proxy if exposing it.

### Known limitations

- Swap, commission, and slippage beyond quoted spreads are not modeled in
  backtests or paper trading.
- Demo-mode execution is covered by unit tests with a simulated trading
  service; it has not yet been validated as a long-running forward test
  against a real Exness demo account.
- The desk is single-user and local; live-account deployment isolation is
  not implemented.
- Account settings changes (leverage, execution type) and the planned
  LLM/ML intelligence layer are not implemented.

[Unreleased]: https://github.com/BerryUIKI/smart-trader/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/BerryUIKI/smart-trader/releases/tag/v0.1.0
