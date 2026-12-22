"""Access Point session: discovery plus automatic rediscovery when a cached host fails."""
from __future__ import annotations

from .config import Config
from .discovery import AccessPointCache, resolve_access_point
from .errors import TransportError
from .transport import ExnessClient


class ExnessSession:
    """Holds the resolved access point for an account and issues account-scoped REST calls.

    `request_json` is used for both reads and trading mutations. Mutations must carry a
    non-empty idempotency key so a rediscovery retry reuses the same key.
    """

    def __init__(self, client: ExnessClient, config: Config, cache: AccessPointCache | None = None):
        self.client = client
        self.config = config
        self.cache = cache
        self.access_point: str | None = None
        self.from_cache = False

    def connect(self, refresh: bool = False) -> str:
        self.access_point, self.from_cache = resolve_access_point(
            self.client, self.config, cache=self.cache, refresh=refresh
        )
        return self.access_point

    def request_json(self, method: str, path_with_query: str, *, body: dict | None = None,
                     idempotency_key: str = "") -> dict:
        method = method.upper()
        base = self.access_point
        if base is None:
            base = self.connect()
        try:
            return self.client.request_json(base, method, path_with_query, body, idempotency_key)
        except TransportError:
            if not self.from_cache:
                raise
            base = self.connect(refresh=True)
            return self.client.request_json(base, method, path_with_query, body, idempotency_key)

    def get_json(self, path_with_query: str) -> dict:
        return self.request_json("GET", path_with_query)
