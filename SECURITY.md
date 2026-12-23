# Security Policy

## Supported versions

Security fixes are made against the latest release on `main` (currently
`0.1.x`).

## Reporting a vulnerability

Please do not open a public issue, discussion, or pull request for a
security problem.

Use GitHub's private vulnerability reporting: open the repository's
**Security** tab and choose **Report a vulnerability**. If private
reporting is unavailable to you, open a minimal public issue asking the
maintainer for a private channel, without any exploit details or
sensitive data.

Include as much of the following as you can:

- A description of the issue and its impact.
- Steps to reproduce, or a proof of concept.
- Affected version or commit.
- Any suggested mitigation.

Never include real API credentials, private keys, `.env` contents,
signed headers, or live account details. Redact account, position, and
operation IDs from logs and screenshots.

This is a volunteer-maintained project, so responses are best effort.
Please allow time for a fix and a coordinated release before public
disclosure.

## Scope

Reports are especially welcome for:

- Request signing, access-point discovery, transport, and retry logic
  that could leak credentials or signed headers.
- Credential loading, caching, or logging that exposes secrets.
- Bypasses of the trading opt-in gate, pre-trade risk gates, or the
  file-based kill switch.
- Idempotency, operation correlation, or reconciliation bugs that could
  submit unintended orders, duplicate orders, or hide rejected ones.
- Strategy runner issues that could place orders in paper or signal mode,
  or enable demo/live execution without explicit opt-in.
- Desk UI or API issues that could expose credentials or mutate orders
  while trading is disabled.

Out of scope:

- Vulnerabilities in the Exness platform, API, or official documentation;
  report those to Exness.
- Issues that require an already compromised local machine or browser.
- Model limitations of the paper broker (it does not model swap,
  commission, or slippage beyond quoted spreads).
- Reports based only on the fact that the desk has no built-in user
  authentication. The desk is designed as a local, single-user
  application. Run it bound to `127.0.0.1` (the default); if you expose
  it to a network, put an authenticated TLS reverse proxy in front of it
  and restrict access.

## Operational safety reminders

- Keep API credentials only in `.env` or environment variables.
- Rotate API keys immediately if you suspect they were exposed.
- Use `DESK_TRADING_ENABLED=0` (the default) when you only need market
  data.
- Test automation with `RUNNER_MODE=paper` or `signal` first. Demo mode
  requires both `RUNNER_MODE=demo` and `RUNNER_ENABLED=1`.
- If something looks wrong, engage the kill switch (`POST
  /api/risk/kill-switch` or create the kill switch file, `data/KILL_SWITCH`
  by default).
