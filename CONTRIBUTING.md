# Contributing to SmartTrader

Thanks for your interest in improving SmartTrader. This project is an
open-source, self-hosted trading desk and research toolkit built on the
Exness Trading API v1.0.2.

## Ground rules

- All documentation, code comments, commit messages, and pull request
  descriptions are written in English.
- Never commit `.env` files, API credentials, private keys, access-point
  caches, or local SQLite databases. They are ignored by `.gitignore`;
  keep it that way.
- Do not include real account IDs, order IDs, or signed request headers in
  issues, pull requests, logs, or screenshots. Redact them first.
- Trading safety is a core requirement:
  - Trading mutations stay disabled by default (`DESK_TRADING_ENABLED=0`).
  - The strategy runner defaults to paper mode (`RUNNER_MODE=paper`).
  - Pre-trade risk checks and the kill switch must not be bypassed.
  - Do not add code that silently enables live or demo order submission.
  - The intelligence layer is advisory and read-only: it must never be in
    the order path, LLM access stays disabled by default, and prompts must
    not include credentials, account IDs, order/position IDs, or signed
    headers.
  - The live profile is isolated by design: use a dedicated live env file
    (for example `.env.real`) and state directory, keep `LIVE_TRADING_ACK=1`
    as an explicit gate for live order entry, never disable live risk gates
    or stage caps, and never allow `RUNNER_MODE=demo` in the live profile.
    Preflight and report helpers must stay GET-only and mask account IDs.
- Use a demo account for any manual integration testing. Do not run
  automated tests against real accounts or the live Exness environment.

## Development setup

Requirements: Python 3.10 or newer.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Offline checks that need no credentials or network access:

```bash
python exness_minimal.py --self-test
python -m pytest
node --check src/smart_trader/desk/static/app.js   # if Node.js is installed
```

The test suite starts local mock REST and WebSocket servers for the
end-to-end and feed tests. It does not require an `.env` file or network
access.

Useful entry points:

```bash
python -m smart_trader.desk --port 8123
python -m smart_trader.runner status
python -m smart_trader.runner once --wait-quotes 15
python -m smart_trader.intelligence status
python -m smart_trader.intelligence brief --no-llm
python -m smart_trader.live --env-file D:/smart-trader-live/.env.real preflight --offline
python quant_research.py run --timeframe H4 --no-fetch --output-dir research_h4
```

To work on the optional LLM narrative client, install the `llm` extra with
`python -m pip install -e ".[dev,llm]"`. The deterministic briefs/reviews
and the ML pipeline need no additional dependency.

See [README.md](README.md) for configuration, and [CLAUDE.md](CLAUDE.md)
for the architecture map and conventions.

## Code style

- There is no configured formatter, linter, or type checker. Match the
  style of the surrounding module: type hints where they clarify public
  APIs, short docstrings, and explicit error handling.
- Keep the research package and the intelligence ML pipeline
  standard-library-only unless a new dependency is clearly justified; the
  Anthropic Python SDK is optional and confined to the LLM client.
- Keep protocol concerns in `src/smart_trader/exness/`, business logic in
  `desk/service.py`, `trading/`, `risk/`, `runner/`, `intelligence/`, and
  `data/`, and presentation/argument parsing in the entry points and static
  UI. The intelligence service stays read-only and advisory.
- Use `Decimal` for prices, volumes, and money calculations.

## Tests

- Add or update tests for every behavior change. Tests live under
  `tests/` and run with `python -m pytest`.
- The full suite must pass before a pull request is ready; CI also runs
  `python exness_minimal.py --self-test`.
- For UI changes in `src/smart_trader/desk/static/`, run
  `node --check src/smart_trader/desk/static/app.js` and describe manual
  verification steps in the pull request.

## Submitting changes

1. Open an issue for larger changes first so the approach can be agreed
   on.
2. Create a topic branch from `main`.
3. Keep commits focused and use conventional prefixes when they fit
   (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`).
4. Fill in the pull request template, including the testing you ran and
   any trading-safety implications.
5. Make sure CI is green.

## Security issues

Do not report security vulnerabilities in public issues. Follow
[SECURITY.md](SECURITY.md) instead.

## Releasing (maintainers)

1. Confirm CI is green on `main`.
2. Update the version in `pyproject.toml` and move the `CHANGELOG.md`
   entries out of `Unreleased`.
3. Tag the release and push it with the commit:

   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main --follow-tags
   ```

4. Publish a GitHub Release for the tag, using the matching changelog
   section as the release notes.

## License

By contributing, you agree that your contributions are licensed under
the Apache License 2.0 (see [LICENSE](LICENSE)).
