# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

SmartTrader is a Python 3.10+ client for the Exness Trader API v1.0.2. The repository currently contains a protocol layer, a REST/WebSocket smoke script, and a pytest suite (unit tests + mock end-to-end test); it does not yet contain a trading strategy or order execution flow.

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

`pyproject.toml` configures pytest with `pythonpath = ["src"]` and `testpaths = ["tests"]`. Run all tests with `python -m pytest` and a single test with `python -m pytest tests/test_mock_e2e.py::test_exness_minimal_against_mock`. `tests/test_mock_e2e.py` starts a local mock REST + WebSocket server and runs the real smoke script against it.

The smoke script reads credentials from `.env` in the repository root (environment variables take precedence) and walks through access-point discovery, account details, candle data, and ticks:

```bash
python exness_minimal.py
python exness_minimal.py --skip-ticks
python exness_minimal.py --instrument XAUUSD --timeframe M5 --candles 10 --ticks-seconds 5
python exness_minimal.py --refresh-ap
python exness_minimal.py --env-file D:/path/to/.env --cache-file D:/path/to/access_point.json
```

Copy `.env.example` to `.env` and fill in the required values before running live smoke tests. `websockets` is optional: without it, the script skips step 4. The `--skip-ticks`, `--refresh-ap`, `--instrument`, `--timeframe`, `--candles`, and `--ticks-seconds` options are useful for narrowing a failing check.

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

`errors.py` defines `ConfigError`, `TransportError`, and `ApiError`, plus code-specific hints used by the CLI. Keep protocol concerns in `exness/` and CLI-only concerns (argument parsing and printing) in the smoke script.

Trading mutations under `/v1/trading/accounts/` are asynchronous: an HTTP 202 ACK returns `operation_id` and `client_request_id`, while the final result arrives as a `transaction_event` on `/v1/server-events/accounts/{id}/ws/events` or via `GET .../operations/{operation_id}` (retained 24 hours). Correlate ACKs, events, and operation status with `client_request_id`, which echoes the idempotency key. The current client has not implemented this execution flow.

## Reference material

[`doc/exness-api`](doc/exness-api/) is a 2026-12-16 snapshot of the Exness Developer Portal: 162 English Markdown pages, an official consolidated guide, and all four OpenAPI 3.1 specifications in raw YAML. [`index.md`](doc/exness-api/index.md) is the page index; [`openapi/trading.public.yaml`](doc/exness-api/openapi/trading.public.yaml) is the authoritative local source for request and response schemas. The rendered reference pages' schema tables are generated in the browser, so consult the OpenAPI YAML for complete definitions. Treat the snapshot as versioned reference material rather than editing it as project documentation.

For trading-state semantics, start with [`runtime-semantics.md`](doc/exness-api/pages/trading__guides__runtime-semantics.md). For signing details, start with [`request-signing.md`](doc/exness-api/pages/authentication__request-signing.md).

`.env` and private-key files are ignored by Git; `.env.example` documents the available variables.
