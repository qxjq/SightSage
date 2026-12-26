"""
响应缓存层 —— 内存 LRU，按意图区分 TTL。

缓存键: md5(question + location_anchor + intent)
TTL 策略:
  - 天气/交通/路线: 5 分钟（实时数据变化快）
  - 景点问答/设施/附近: 10 分钟
  - 其他（greeting/profile/推荐）: 30 分钟
"""

from __future__ import annotations

import hashlib
import threading
import time
from typing import Any

# ── TTL 配置（秒） ──────────────────────────────────────────────
SHORT_TTL_INTENTS = frozenset({"weather", "traffic", "route"})
MEDIUM_TTL_INTENTS = frozenset({
    "attraction_facts", "attraction_recommend", "region_discovery",
    "facility_poi", "nearby_search", "route_personalize",
})
SHORT_TTL = 300       # 5 分钟
MEDIUM_TTL = 600      # 10 分钟
LONG_TTL = 1800       # 30 分钟


class QueryCache:
    """内存 LRU 缓存，为 Agent 响应提供意图感知的 TTL。

    使用示例::

        cache = QueryCache(max_entries=500)
        cached = cache.get("某景点门票多少钱", "某景点", "attraction_facts")
        if cached:
            return cached
        result = agent.ask(...)
        cache.set("某景点门票多少钱", "某景点", "attraction_facts", result)
    """

    def __init__(self, max_entries: int = 500) -> None:
        self._max_entries = max_entries
        self._store: dict[str, tuple[float, dict[str, Any]]] = {}  # key → (expiry_ts, payload)
        self._access: dict[str, float] = {}  # key → last_access_ts
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    # ── 公开 API ──────────────────────────────────────────────

    def get(self, question: str, location_anchor: str, intent: str) -> dict[str, Any] | None:
        """若命中且未过期返回缓存值，否则返回 None。"""
        key = _cache_key(question, location_anchor, intent)
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            expiry, value = entry
            if time.time() > expiry:
                # 惰性过期
                self._store.pop(key, None)
                self._access.pop(key, None)
                self._misses += 1
                return None
            self._access[key] = time.time()
            self._hits += 1
            return value

    def set(self, question: str, location_anchor: str, intent: str, value: dict[str, Any]) -> None:
        """写入缓存，必要时触发 LRU 驱逐。"""
        key = _cache_key(question, location_anchor, intent)
        ttl = _ttl_for_intent(intent)
        expiry = time.time() + ttl
        with self._lock:
            # 若是更新已存在的 key，直接覆盖
            if key in self._store:
                self._store[key] = (expiry, value)
                self._access[key] = time.time()
                return
            # LRU 驱逐
            while len(self._store) >= self._max_entries:
                if not self._access:
                    break
                oldest = min(self._access, key=lambda k: self._access[k])  # type: ignore[arg-type,return-value]
                self._store.pop(oldest, None)
                self._access.pop(oldest, None)
            self._store[key] = (expiry, value)
            self._access[key] = time.time()

    def clear(self) -> None:
        """清空全部缓存。"""
        with self._lock:
            self._store.clear()
            self._access.clear()
            # 保留计数器

    def stats(self) -> dict[str, Any]:
        """返回缓存统计信息。"""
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

    @property
    def enabled(self) -> bool:
        return True


# ── 内部工具函数 ──────────────────────────────────────────────

def _cache_key(question: str, location_anchor: str, intent: str) -> str:
    """生成去个性化的缓存键。"""
    raw = f"q={question}|loc={location_anchor}|intent={intent}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _ttl_for_intent(intent: str) -> int:
    """根据意图返回对应的 TTL（秒）。"""
    if intent in SHORT_TTL_INTENTS:
        return SHORT_TTL
    if intent in MEDIUM_TTL_INTENTS:
        return MEDIUM_TTL
    return LONG_TTL
