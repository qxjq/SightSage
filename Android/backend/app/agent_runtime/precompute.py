"""
离线预计算模块 —— 热门查询预热 + 持久化缓存。

1. 热门查询预计算: 对常见旅游问题预生成响应，存入磁盘缓存
2. 快速命中: 请求到达时先查预计算缓存，命中则直接返回（< 1ms）
3. 增量刷新: 通过 CLI 命令重新生成过期条目

使用:
  - 自动: 服务启动时加载预计算缓存
  - 手动: python -m app.agent_runtime.precompute --refresh
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import AGENT_DATA_DIR

# 预计算缓存路径
PRECOMPUTE_CACHE_PATH = AGENT_DATA_DIR / "precomputed_cache.json"

# 预计算缓存 TTL（24 小时，热门查询一天刷新一次足够）
PRECOMPUTE_TTL_SECONDS = 86400

# ---------------------------------------------------------------------------
# 热门查询模板 —— 覆盖高频旅游场景
# ---------------------------------------------------------------------------
HOT_QUERIES: list[dict[str, Any]] = [
    {"query": "有哪些必去的景点？", "intent": "attraction_recommend"},
    {"query": "一日游怎么安排？", "intent": "attraction_recommend"},
    {"query": "适合亲子游的景点有哪些？", "intent": "attraction_recommend"},
    {"query": "适合拍照打卡的地方有哪些？", "intent": "attraction_recommend"},
    {"query": "免费景点推荐", "intent": "attraction_recommend"},
    {"query": "附近有什么好吃的？", "intent": "nearby_search"},
    {"query": "附近停车场在哪里？", "intent": "facility_poi"},
    {"query": "今天天气怎么样？", "intent": "weather"},
    {"query": "旅游注意事项有哪些？", "intent": "general"},
]


@dataclass
class PrecomputedEntry:
    query: str
    intent: str
    answer: str
    sources: list[dict[str, Any]] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0

    def __post_init__(self):
        if self.expires_at <= 0:
            self.expires_at = self.created_at + PRECOMPUTE_TTL_SECONDS

    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "intent": self.intent,
            "answer": self.answer,
            "sources": self.sources,
            "suggestions": self.suggestions,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PrecomputedEntry":
        return cls(
            query=d.get("query", ""),
            intent=d.get("intent", "general"),
            answer=d.get("answer", ""),
            sources=d.get("sources", []),
            suggestions=d.get("suggestions", []),
            created_at=d.get("created_at", 0.0),
            expires_at=d.get("expires_at", 0.0),
        )


class QueryPrecomputer:
    """热门查询预计算器。

    工作流程:
    1. 加载磁盘缓存 (precomputed_cache.json)
    2. 对未命中或已过期的热门查询，调用 agent 预生成响应
    3. 保存到磁盘缓存
    4. 请求时优先查询预计算缓存
    """

    def __init__(self, cache_path: str | Path = PRECOMPUTE_CACHE_PATH):
        self.cache_path = Path(cache_path)
        self._entries: dict[str, PrecomputedEntry] = {}
        self._load()

    # ------------------------------------------------------------------
    # 磁盘持久化
    # ------------------------------------------------------------------
    def _load(self) -> None:
        """从磁盘加载预计算缓存。"""
        if not self.cache_path.exists():
            return
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            entries_list = raw.get("entries", []) if isinstance(raw, dict) else raw
            for item in entries_list:
                entry = PrecomputedEntry.from_dict(item)
                if not entry.is_expired():
                    self._entries[_cache_key(entry.query)] = entry
        except (json.JSONDecodeError, OSError):
            pass

    def save(self) -> None:
        """保存预计算缓存到磁盘。"""
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": time.time(),
            "total": len(self._entries),
            "entries": [e.to_dict() for e in self._entries.values()],
        }
        self.cache_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def get(self, query: str) -> dict[str, Any] | None:
        """查询预计算缓存。返回完整响应 dict 或 None。"""
        key = _cache_key(query)
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.is_expired():
            self._entries.pop(key, None)
            return None
        return {
            "answer": entry.answer,
            "decision": {"intent": entry.intent, "tools": [], "source": "precomputed"},
            "sources": entry.sources,
            "suggestions": entry.suggestions,
            "agent_core": {"mode": "precomputed", "cached": True},
            "_cache_hit": True,
            "_precomputed": True,
        }

    def set(self, query: str, intent: str, response: dict[str, Any]) -> None:
        """写入预计算缓存。"""
        key = _cache_key(query)
        self._entries[key] = PrecomputedEntry(
            query=query,
            intent=intent,
            answer=response.get("answer", ""),
            sources=response.get("sources", []),
            suggestions=response.get("suggestions", []),
        )

    def is_hot_query(self, query: str) -> bool:
        """检查是否为热门查询（用于触发预计算）。"""
        query_clean = query.strip()
        for hq in HOT_QUERIES:
            if hq["query"] == query_clean:
                return True
        return False

    # ------------------------------------------------------------------
    # 批量预计算
    # ------------------------------------------------------------------
    def precompute_batch(self, agent, queries: list[dict[str, Any]] | None = None) -> dict[str, int]:
        """批量预计算查询。

        Args:
            agent: ToolUseAgent 实例（需要有 ask() 方法）。
            queries: 要预计算的查询列表，默认使用 HOT_QUERIES。

        Returns:
            {"generated": N, "cached": M, "errors": E}
        """
        if queries is None:
            queries = HOT_QUERIES

        stats = {"generated": 0, "cached": 0, "errors": 0}
        for item in queries:
            q = item["query"]
            intent = item.get("intent", "general")
            key = _cache_key(q)

            # 已有有效缓存则跳过
            existing = self._entries.get(key)
            if existing is not None and not existing.is_expired():
                stats["cached"] += 1
                continue

            try:
                response = agent.ask(text=q, session_id="__precompute__")
                self.set(q, intent, response)
                stats["generated"] += 1
            except Exception:
                stats["errors"] += 1

        if stats["generated"] > 0:
            self.save()
        return stats

    def expired_count(self) -> int:
        """返回已过期条目数。"""
        return sum(1 for e in self._entries.values() if e.is_expired())

    # ------------------------------------------------------------------
    # 状态
    # ------------------------------------------------------------------
    def stats(self) -> dict[str, Any]:
        valid = sum(1 for e in self._entries.values() if not e.is_expired())
        expired = sum(1 for e in self._entries.values() if e.is_expired())
        return {
            "total_entries": len(self._entries),
            "valid": valid,
            "expired": expired,
            "hot_queries_defined": len(HOT_QUERIES),
            "cache_path": str(self.cache_path),
            "ttl_hours": PRECOMPUTE_TTL_SECONDS / 3600,
        }


def _cache_key(query: str) -> str:
    """预计算缓存键（仅基于 query，无会话上下文）。"""
    return hashlib.md5(query.strip().encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys

    if "--refresh" in sys.argv:
        print("正在刷新预计算缓存...")
        from .service import get_agent_service

        agent = get_agent_service()
        pc = QueryPrecomputer()
        result = pc.precompute_batch(agent)
        print(f"完成: 生成 {result['generated']}, 缓存 {result['cached']}, 错误 {result['errors']}")
    else:
        pc = QueryPrecomputer()
        print(json.dumps(pc.stats(), ensure_ascii=False, indent=2))
