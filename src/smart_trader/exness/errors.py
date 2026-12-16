"""Protocol-layer exceptions and error formatting."""
from __future__ import annotations


class ConfigError(Exception):
    """Configuration or input is invalid."""


class TransportError(Exception):
    """Network-layer failure (connection failure, timeout, dropped connection) after retries are exhausted."""


class ApiError(Exception):
    """HTTP non-2xx response, or a response that is not the expected JSON."""

    def __init__(self, status, code=None, message=None, description=None, raw="", content_type="",
                 retry_after: float | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.description = description
        self.raw = raw
        self.content_type = content_type
        self.retry_after = retry_after
        super().__init__(f"HTTP {status} code={code} {message}")


ERROR_HINTS = {
    1000: "Check that EXN_API_KEY is correct and not expired, and that it can access this account",
    1001: "Signature mismatch: check the private-key format, the system clock, and that EXN-DATA/EXN-SIGN are unpadded base64url",
    1002: "Insufficient permissions: check the key scope, account authorization, and IP allowlist",
    2000: "Account not found, or this key is not authorized for the account",
    3001: "Invalid request parameters: the signed path must exactly match the path actually sent (including query encoding)",
    3015: "Endpoint rate limit exceeded; try again later",
    4000: "Instrument not found: choose an available instrument (see GET .../instruments)",
    4003: "Market closed: try again later or use another instrument",
    4004: "No quote available right now (the market may be closed)",
}


def format_api_error(error: ApiError) -> str:
    line = f"HTTP {error.status}"
    if error.code is not None:
        line += f" / code {error.code}"
    if error.message:
        line += f" / {error.message}"
    if error.description:
        line += f" — {error.description}"
    lines = [line]
    hint = ERROR_HINTS.get(error.code) if error.code is not None else None
    if hint:
        lines.append(f"  Hint: {hint}")
    if error.raw and error.code is None:
        snippet = " ".join(error.raw.split())[:200]
        lines.append(f"  Response snippet ({error.content_type or 'unknown content type'}): {snippet}")
        if "html" in (error.content_type or "").lower():
            lines.append("  Hint: non-JSON 403/HTML responses usually come from the edge layer: verify "
                         "EXN_DISCOVERY_BASE_URL is the Gateway host from the DNS widget, the User-Agent "
                         "is non-empty, and the account has access")
    return "\n".join(lines)
