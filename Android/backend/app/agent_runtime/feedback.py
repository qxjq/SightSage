"""
用户反馈追踪模块 —— 记录用户行为，调整推荐权重。

1. 查询记录: 记录每个查询的意图、命中的景点、是否产生后续交互
2. 点击追踪: 用户点击/查看某个推荐景点时，增加该景点的正向权重
3. 权重反馈: 根据历史反馈调整推荐排序（高互动景点得分加成）

数据存储: backend/data/agent/feedback.json
"""

from __future__ import annotations

import json
import math
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import AGENT_DATA_DIR

FEEDBACK_PATH = AGENT_DATA_DIR / "feedback.json"

# 衰减参数
DECAY_HALF_LIFE_DAYS = 30          # 半衰期 30 天
DECAY_LAMBDA = math.log(2) / (DECAY_HALF_LIFE_DAYS * 86400)

# 反馈权重
QUERY_WEIGHT = 0.1                 # 出现在查询结果中
CLICK_WEIGHT = 1.0                 # 用户点击查看
POSITIVE_QUERY_WEIGHT = 0.3        # 正向查询（如"想去X"）
RERANK_BOOST_FACTOR = 0.15         # 重排序时的最大加成比例


@dataclass
class FeedbackEvent:
    attraction_name: str
    event_type: str                # "appear" | "click" | "positive_query"
    timestamp: float = field(default_factory=time.time)
    weight: float = 0.1

    def decayed_weight(self, now: float | None = None) -> float:
        """时间衰减后的权重。"""
        now = now or time.time()
        age = now - self.timestamp
        return self.weight * math.exp(-DECAY_LAMBDA * age)


class FeedbackTracker:
    """用户反馈追踪器。

    使用示例::

        tracker = FeedbackTracker()
        tracker.record_appear("某景点")       # 出现在检索结果中
        tracker.record_click("另一景点")       # 用户点击了
        boosts = tracker.get_boost_scores()     # {"某景点": 0.15, "另一景点": 0.08}
    """

    def __init__(self, data_path: str | Path = FEEDBACK_PATH):
        self.data_path = Path(data_path)
        self._events: list[FeedbackEvent] = []
        self._lock = threading.Lock()
        self._unsaved_count = 0
        self._auto_save_threshold = 50  # 每 50 条新事件自动保存
        self._load()

    # ------------------------------------------------------------------
    # 记录
    # ------------------------------------------------------------------
    def record_appear(self, attraction_name: str) -> None:
        """记录景点出现在回答中。"""
        with self._lock:
            self._events.append(FeedbackEvent(
                attraction_name=attraction_name.strip(),
                event_type="appear",
                weight=QUERY_WEIGHT,
            ))

    def record_click(self, attraction_name: str) -> None:
        """记录用户点击/查看了某景点。"""
        with self._lock:
            self._events.append(FeedbackEvent(
                attraction_name=attraction_name.strip(),
                event_type="click",
                weight=CLICK_WEIGHT,
            ))

    def record_positive_query(self, attraction_name: str) -> None:
        """记录用户表达了正面兴趣。"""
        with self._lock:
            self._events.append(FeedbackEvent(
                attraction_name=attraction_name.strip(),
                event_type="positive_query",
                weight=POSITIVE_QUERY_WEIGHT,
            ))

    def record_batch_appear(self, attraction_names: list[str]) -> None:
        """批量记录景点出现在回答中。"""
        with self._lock:
            for name in attraction_names:
                self._events.append(FeedbackEvent(
                    attraction_name=name.strip(),
                    event_type="appear",
                    weight=QUERY_WEIGHT,
                ))
            self._unsaved_count += len(attraction_names)
        # 自动保存
        if self._unsaved_count >= self._auto_save_threshold:
            self.save()
            self._unsaved_count = 0

    # ------------------------------------------------------------------
    # 权重计算
    # ------------------------------------------------------------------
    def get_boost_scores(self, top_n: int = 20) -> dict[str, float]:
        """获取景点级推荐加成得分。

        基于用户历史互动计算每个景点的加成系数。
        加成范围: [0, RERANK_BOOST_FACTOR]（最大 15% 加成）。

        Returns:
            {"景点名": 加成系数, ...}  按加成降序排列。
        """
        now = time.time()
        with self._lock:
            # 聚合每个景点的衰减后总权重
            agg: dict[str, float] = defaultdict(float)
            for event in self._events:
                dw = event.decayed_weight(now)
                if dw > 0.001:  # 忽略极小权重
                    agg[event.attraction_name] += dw

        if not agg:
            return {}

        # 归一化到 [0, RERANK_BOOST_FACTOR]
        max_weight = max(agg.values())
        boosts = {
            name: round(RERANK_BOOST_FACTOR * (w / max_weight), 4)
            for name, w in agg.items()
        }
        # 按加成降序
        sorted_boosts = dict(
            sorted(boosts.items(), key=lambda x: -x[1])[:top_n]
        )
        return sorted_boosts

    def get_top_attractions(self, top_n: int = 10) -> list[tuple[str, float]]:
        """获取互动最多的景点排名。"""
        now = time.time()
        with self._lock:
            agg: dict[str, float] = defaultdict(float)
            for event in self._events:
                dw = event.decayed_weight(now)
                agg[event.attraction_name] += dw

        return sorted(agg.items(), key=lambda x: -x[1])[:top_n]

    # ------------------------------------------------------------------
    # 持久化
    # ------------------------------------------------------------------
    def _load(self) -> None:
        """从磁盘加载反馈事件。"""
        if not self.data_path.exists():
            return
        try:
            raw = json.loads(self.data_path.read_text(encoding="utf-8"))
            events_raw = raw.get("events", []) if isinstance(raw, dict) else raw
            self._events = [
                FeedbackEvent(
                    attraction_name=e.get("attraction_name", ""),
                    event_type=e.get("event_type", "appear"),
                    timestamp=e.get("timestamp", 0.0),
                    weight=e.get("weight", QUERY_WEIGHT),
                )
                for e in events_raw
            ]
            # 清理超过 60 天的旧事件
            cutoff = time.time() - 60 * 86400
            self._events = [e for e in self._events if e.timestamp > cutoff]
        except (json.JSONDecodeError, OSError):
            self._events = []

    def save(self) -> None:
        """保存反馈事件到磁盘。"""
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        # 只保留最近 60 天
        cutoff = time.time() - 60 * 86400
        with self._lock:
            self._events = [e for e in self._events if e.timestamp > cutoff]
            payload = {
                "updated_at": time.time(),
                "total_events": len(self._events),
                "unique_attractions": len(set(e.attraction_name for e in self._events)),
                "events": [
                    {
                        "attraction_name": e.attraction_name,
                        "event_type": e.event_type,
                        "timestamp": e.timestamp,
                        "weight": e.weight,
                    }
                    for e in self._events[-5000:]  # 最多保留 5000 条
                ],
            }
        self.data_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # 修剪
    # ------------------------------------------------------------------
    def prune(self, max_events: int = 5000) -> int:
        """修剪旧事件，保留最近 N 条。返回删除数。"""
        with self._lock:
            old_len = len(self._events)
            self._events = self._events[-max_events:]
            return old_len - len(self._events)

    # ------------------------------------------------------------------
    # 状态
    # ------------------------------------------------------------------
    def stats(self) -> dict[str, Any]:
        with self._lock:
            type_counts = Counter(e.event_type for e in self._events)
            unique = len(set(e.attraction_name for e in self._events))
        boosts = self.get_boost_scores(5)
        return {
            "total_events": len(self._events),
            "unique_attractions": unique,
            "event_types": dict(type_counts),
            "top_boosted": boosts,
            "half_life_days": DECAY_HALF_LIFE_DAYS,
        }

    def clear(self) -> None:
        """清空所有反馈数据。"""
        with self._lock:
            self._events.clear()
