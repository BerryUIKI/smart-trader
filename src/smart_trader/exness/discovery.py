"""Access Point 发现与本地缓存。"""
from __future__ import annotations

import json
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from .config import Config, normalize_base_url
from .errors import ApiError, ConfigError
from .transport import ExnessClient


class AccessPointCache:
    """按 (discovery_base_url, account_id) 缓存 Access Point 的本地 JSON 文件。"""

    def __init__(self, path: Path):
        self.path = Path(path)

    @staticmethod
    def _key(config: Config) -> str:
        return f"{config.discovery_base_url}|{config.account_id}"

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def load(self, config: Config) -> str | None:
        entry = self._read().get(self._key(config))
        if isinstance(entry, dict) and isinstance(entry.get("access_point"), str):
            return entry["access_point"]
        return None

    def save(self, config: Config, access_point: str) -> None:
        try:
            data = self._read()
            data[self._key(config)] = {
                "access_point": access_point,
                "resolved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass  # 缓存写失败不影响主流程


def resolve_access_point(client: ExnessClient, config: Config, *, cache: AccessPointCache | None = None,
                         refresh: bool = False) -> tuple[str, bool]:
    """返回 (access_point, from_cache)。发现接口有速率限制，所以默认先读缓存。"""
    if not refresh and cache is not None:
        cached = cache.load(config)
        if cached:
            try:
                return normalize_base_url(cached, "缓存的 access_point"), True
            except ConfigError:
                pass
    path = "/v1/trading/access-point?" + urllib.parse.urlencode({"account_id": config.account_id})
    data = client.request_json(config.discovery_base_url, "GET", path)
    value = data.get("access_point")
    if not isinstance(value, str) or not value:
        raise ApiError(200, None, "发现响应里缺少 access_point", None, json.dumps(data)[:200], "application/json")
    access_point = normalize_base_url(value, "access_point")
    if cache is not None:
        cache.save(config, access_point)
    return access_point, False
