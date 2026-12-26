"""Shared imports, constants, helpers, and base types for all tool modules."""
from __future__ import annotations

import json
import math
import re
import time
import hashlib
import urllib.parse
from dataclasses import dataclass, field
from typing import Any

from ..config import DEFAULT_CITY, WEATHER_TIMEOUT_SECONDS
from ..external_search import (
    GenericWebSearchClient,
    SearchHit,
)
from ..llm import OpenAICompatibleAnswerClient
from ..location import LocationStatus
from ..retriever import RetrievedChunk, dedupe_sources


GREETING_TERMS = ("你好", "您好", "hello", "hi", "在吗", "你是谁", "你会什么", "能做什么", "谢谢", "感谢", "多谢", "辛苦了", "会什么", "会啥", "能干嘛", "啥子")
RECOMMEND_TERMS = ("推荐", "适合", "去哪", "哪里玩", "安排", "行程", "好玩", "游玩", "玩的地方", "值得去", "值得游玩", "景点")
ROUTE_TERMS = ("路线", "怎么去", "导航", "到", "去", "前往", "多远", "怎么走")
WEATHER_TERMS = ("天气", "下雨", "温度", "气温", "风大")
PROFILE_TERMS = ("我的偏好", "我的画像", "我喜欢什么", "我适合什么", "偏好", "喜欢啥")
EMERGENCY_TERMS = ("走失", "受伤", "急救", "迷路", "丢了", "失联", "失物", "脚崴", "崴脚", "流血", "中暑", "晕倒", "骨折")
NEARBY_TERMS = ("附近", "周边", "旁边", "周围", "离这里", "附近有", "周边有", "这里有", "这边有", "这附近", "这里")
SERVICE_TERMS = (
    "卫生间",
    "厕所",
    "洗手间",
    "餐厅",
    "吃饭",
    "美食",
    "咖啡",
    "便利店",
    "停车场",
    "游客中心",
    "宿舍",
    "教学楼",
    # 新增：用户高频设施查询
    "充电",
    "米粉",
    "米线",
    "医院",
    "诊所",
    "药房",
    "药店",
    "医务室",
    "医疗点",
    "公交",
    "ATM",
    "取款",
    "银行",
    "饮水",
    "超市",
    "小卖部",
    "火锅",
    "烧烤",
    "面馆",
    "小吃",
    "奶茶",
    "WIFI",
    "wifi",
    "网络",
    "加油",
    "汽修",
    "快递",
    "寄存",
    "行李",
)
GENERIC_LOCATION_REFERENCES = (
    "我要去",
    "我想去",
    "想去",
    "帮我找",
    "帮我去",
    "带我去",
    "从这里去",
    "这里去",
    "我这里",
    "这里",
    "附近",
    "周边",
    "旁边",
    "周围",
    "离这里",
)
TRAFFIC_TERMS = ("路况", "堵车", "拥堵", "交通", "通行")
NEARBY_SEARCH_RADIUS_METERS = 20000
CHINESE_NUMBER_MAP = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

ROUTE_MODE_LABELS = {
    "walking": "步行",
    "transit": "公交/地铁",
    "driving": "驾车",
    "riding": "骑行",
}


def _route_mode_from_text(question: str) -> str:
    clean = str(question or "").strip().lower()
    if any(term in clean for term in ("步行", "徒步", "走过去", "走到", "步行去", "步行路线", "walking")):
        return "walking"
    if any(term in clean for term in ("公交", "公车", "公交车", "巴士", "地铁", "公共交通", "坐车", "通勤", "高铁", "动车", "火车", "铁路", "transit")):
        return "transit"
    if any(term in clean for term in ("骑行", "自行车", "单车", "脚踏车", "电瓶车", "骑车", "riding")):
        return "riding"
    if any(term in clean for term in ("驾车", "开车", "自驾", "打车", "网约车", "出租车", "停车", "driving")):
        return "driving"
    return ""


def _route_mode_label(mode: str) -> str:
    return ROUTE_MODE_LABELS.get(str(mode or "").strip().lower(), "路线")


def _route_option_label(option: dict[str, Any]) -> str:
    display_label = str(option.get("display_label") or "").strip()
    if display_label:
        return display_label
    return _route_mode_label(str(option.get("mode") or ""))


def _format_duration_text(duration_seconds: Any) -> str:
    try:
        total_seconds = int(float(duration_seconds or 0))
    except (TypeError, ValueError):
        total_seconds = 0
    if total_seconds <= 0:
        return ""
    minutes = max(1, round(total_seconds / 60))
    if minutes < 60:
        return f"约 {minutes} 分钟"
    hours, remain = divmod(minutes, 60)
    if remain == 0:
        return f"约 {hours} 小时"
    return f"约 {hours} 小时 {remain} 分钟"


def _format_distance_text(distance_meters: Any) -> str:
    try:
        distance = float(distance_meters or 0)
    except (TypeError, ValueError):
        distance = 0.0
    if distance <= 0:
        return ""
    if distance >= 1000:
        return f"约 {distance / 1000:.1f} 公里"
    return f"约 {int(distance)} 米"


ROUTE_MODE_LABELS = {
    "walking": "\u6b65\u884c",
    "transit": "\u516c\u4ea4/\u5730\u94c1",
    "driving": "\u9a7e\u8f66",
    "riding": "\u9a91\u884c",
}


def _route_mode_from_text(question: str) -> str:
    clean = str(question or "").strip().lower()
    if any(term in clean for term in (
        "\u6b65\u884c", "\u5f92\u6b65", "\u8d70\u8fc7\u53bb", "\u8d70\u5230",
        "\u6b65\u884c\u53bb", "\u6b65\u884c\u8def\u7ebf", "walking"
    )):
        return "walking"
    if any(term in clean for term in (
        "\u516c\u4ea4", "\u516c\u8f66", "\u516c\u4ea4\u8f66", "\u5df4\u58eb",
        "\u5730\u94c1", "\u516c\u5171\u4ea4\u901a", "\u5750\u8f66",
        "\u901a\u52e4", "\u9ad8\u94c1", "\u52a8\u8f66", "\u706b\u8f66", "\u94c1\u8def",
        "bus", "transit"
    )):
        return "transit"
    if any(term in clean for term in (
        "\u9a91\u884c", "\u81ea\u884c\u8f66", "\u5355\u8f66", "\u811a\u8e0f\u8f66",
        "\u7535\u74f6\u8f66", "\u9a91\u8f66", "riding"
    )):
        return "riding"
    if any(term in clean for term in (
        "\u9a7e\u8f66", "\u5f00\u8f66", "\u81ea\u9a7e", "\u6253\u8f66",
        "\u7f51\u7ea6\u8f66", "\u51fa\u79df\u8f66", "\u505c\u8f66", "driving"
    )):
        return "driving"
    return ""


def _route_mode_label(mode: str) -> str:
    return ROUTE_MODE_LABELS.get(str(mode or "").strip().lower(), "\u8def\u7ebf")


def _route_option_label(option: dict[str, Any]) -> str:
    display_label = str(option.get("display_label") or "").strip()
    if display_label:
        return display_label
    return _route_mode_label(str(option.get("mode") or ""))


def _format_duration_text(duration_seconds: Any) -> str:
    try:
        total_seconds = int(float(duration_seconds or 0))
    except (TypeError, ValueError):
        total_seconds = 0
    if total_seconds <= 0:
        return ""
    minutes = max(1, round(total_seconds / 60))
    if minutes < 60:
        return f"\u7ea6 {minutes} \u5206\u949f"
    hours, remain = divmod(minutes, 60)
    if remain == 0:
        return f"\u7ea6 {hours} \u5c0f\u65f6"
    return f"\u7ea6 {hours} \u5c0f\u65f6 {remain} \u5206\u949f"


def _format_distance_text(distance_meters: Any) -> str:
    try:
        distance = float(distance_meters or 0)
    except (TypeError, ValueError):
        distance = 0.0
    if distance <= 0:
        return ""
    if distance >= 1000:
        return f"\u7ea6 {distance / 1000:.1f} \u516c\u91cc"
    return f"\u7ea6 {int(distance)} \u7c73"


@dataclass
class ToolResult:
    tool: str
    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    sources: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    category: str
    fallback_only: bool = False
    function_name: str | None = None
    dependencies: tuple[str, ...] = ()
    argument_aliases: dict[str, str] = field(default_factory=dict)
    default_kwargs: dict[str, Any] = field(default_factory=dict)
    chunk_query: str = ""
    location_arg: str = ""
    handler: str = ""


class ToolRegistry:
    def __init__(self, *entries: tuple[ToolSpec, Any]) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._tools: dict[str, Any] = {}
        self._function_to_tool: dict[str, str] = {}
        for spec, tool in entries:
            self._specs[spec.name] = spec
            self._tools[spec.name] = tool
            function_name = spec.function_name or spec.name
            self._function_to_tool[function_name] = spec.name

    def get(self, name: str) -> Any:
        return self._tools[name]

    def spec(self, name: str) -> ToolSpec:
        return self._specs[name]

    def get_by_function(self, function_name: str) -> tuple[ToolSpec, Any] | None:
        tool_name = self._function_to_tool.get(function_name)
        if not tool_name:
            return None
        return self._specs[tool_name], self._tools[tool_name]

    def specs(self) -> list[ToolSpec]:
        return [self._specs[name] for name in self._tools]

    def available_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "category": spec.category,
                "fallback_only": spec.fallback_only,
                "function_name": spec.function_name or spec.name,
                "dependencies": list(spec.dependencies),
            }
            for spec in self.specs()
        ]


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(term in text or term in lowered for term in terms)


def _summarize_hits(
    hits: list[SearchHit],
    *,
    title: str,
    source_type: str,
    limit: int = 3,
) -> tuple[str, list[dict[str, Any]]]:
    lines = [title]
    for index, hit in enumerate(hits[:limit], start=1):
        lines.append(f"{index}. {hit.title}")
        if hit.snippet.strip():
            lines.append(f"说明：{hit.snippet.strip()[:120]}")
    return "\n".join(lines), _sources_from_hits(hits, source_type=source_type, limit=limit)


def _sources_from_hits(hits: list[SearchHit], *, source_type: str, limit: int = 3) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for hit in hits[:limit]:
        sources.append(
            {
                "source": hit.source,
                "attraction_name": hit.title,
                "type": source_type,
                "url": hit.url,
            }
        )
    return sources


def _dedupe_hits(hits: list[SearchHit], limit: int = 5) -> list[SearchHit]:
    deduped: list[SearchHit] = []
    seen: set[tuple[str, str]] = set()
    for hit in hits:
        key = (hit.title.strip(), hit.url.strip() or hit.snippet.strip())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(hit)
        if len(deduped) >= limit:
            break
    return deduped


def _dedupe_texts(items: list[str], limit: int = 5) -> list[str]:
    results: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = str(item or "").strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        results.append(clean)
        if len(results) >= limit:
            break
    return results


def _has_rich_hits(hits: list[SearchHit]) -> bool:
    for hit in hits:
        snippet = str(hit.snippet or "").strip()
        if len(snippet) >= 24 and any(token in snippet for token in ("、", "，", ",", "之一", "推荐", "园林", "古镇", "博物馆")):
            return True
    return False
