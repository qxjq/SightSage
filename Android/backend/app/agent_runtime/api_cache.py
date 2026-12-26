"""
地图服务 API 响应缓存层 —— 短 TTL 内存缓存，减少重复 API 调用。

缓存策略:
  - directions（路线规划）: TTL 5 分钟（同起终点+模式命中）
  - place_details（地点详情）: TTL 30 分钟
  - weather（天气）: TTL 5 分钟
  - search_places（附近搜索）: TTL 10 分钟
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from typing import Any

# ── TTL 配置（秒） ──────────────────────────────────────────────
DIRECTIONS_TTL = 900      # 15 分钟（路线数据变化缓慢）
PLACE_DETAILS_TTL = 1800  # 30 分钟
WEATHER_TTL = 300         # 5 分钟
SEARCH_PLACES_TTL = 600   # 10 分钟
MAX_ENTRIES = 200


class ApiCache:
    """地图服务 API 响应内存缓存，线程安全。"""

    def __init__(self, max_entries: int = MAX_ENTRIES) -> None:
        self._max_entries = max_entries
        self._store: dict[str, tuple[float, Any]] = {}
        self._access: dict[str, float] = {}
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Any | None:
        """命中返回缓存值，否则返回 None。"""
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            expiry, value = entry
            if time.time() > expiry:
                self._store.pop(key, None)
                self._access.pop(key, None)
                self._misses += 1
                return None
            self._access[key] = time.time()
            self._hits += 1
            return value

    def set(self, key: str, value: Any, ttl: int) -> None:
        """写入缓存，自动 LRU 驱逐。"""
        expiry = time.time() + ttl
        with self._lock:
            if key in self._store:
                self._store[key] = (expiry, value)
                self._access[key] = time.time()
                return
            while len(self._store) >= self._max_entries:
                if not self._access:
                    break
                oldest = min(self._access, key=lambda k: self._access[k])
                self._store.pop(oldest, None)
                self._access.pop(oldest, None)
            self._store[key] = (expiry, value)
            self._access[key] = time.time()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            rate = f"{self._hits / total:.1%}" if total > 0 else "0.0%"
            return {
                "entries": len(self._store),
                "max_entries": self._max_entries,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": rate,
            }


# ── 缓存 Key 构建 ──────────────────────────────────────────────

def directions_cache_key(origin: str, destination: str, mode: str, city: str = "") -> str:
    raw = f"dir|o={origin}|d={destination}|m={mode}|c={city}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def place_details_cache_key(place_name: str, anchor: str = "") -> str:
    raw = f"place|n={place_name}|a={anchor}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def weather_cache_key(lat: float, lng: float) -> str:
    raw = f"weather|{lat:.4f}|{lng:.4f}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def search_places_cache_key(query: str, lat: float | None, lng: float | None, region: str = "") -> str:
    loc = f"{lat:.4f},{lng:.4f}" if lat is not None and lng is not None else "none"
    raw = f"search|q={query}|loc={loc}|r={region}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


# ── 全局单例 ──────────────────────────────────────────────────

_api_cache: ApiCache | None = None


def get_api_cache() -> ApiCache:
    global _api_cache
    if _api_cache is None:
        _api_cache = ApiCache()
    return _api_cache
