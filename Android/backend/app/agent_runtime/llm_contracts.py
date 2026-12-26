from __future__ import annotations

import json
import re
from typing import Any


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_scenic_info",
            "description": "查询本地景点详情（介绍、门票、开放时间、实用提示等）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "attraction_name": {
                        "type": "string",
                        "description": "景点名，如知识库中的具体景区或场馆名称",
                    },
                    "question": {
                        "type": "string",
                        "description": "用户问题，如'门票多少钱'、'开放时间'",
                    },
                },
                "required": ["attraction_name", "question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_attractions",
            "description": "按类型/主题/区域推荐本地景点。",
            "parameters": {
                "type": "object",
                "properties": {
                    "attraction_type": {
                        "type": "string",
                        "enum": ["自然景观", "历史人文", "主题乐园", "城市地标", "博物馆与展馆", ""],
                        "description": "类型筛选，空=不限",
                    },
                    "theme": {
                        "type": "string",
                        "description": "主题：亲子游/拍照打卡/情侣游/休闲散步/户外运动",
                    },
                    "region": {
                        "type": "string",
                        "description": "区域、城市、区县或片区名称",
                    },
                    "count": {
                        "type": "integer",
                        "default": 5,
                        "description": "推荐数量",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_nearby",
            "description": "搜索指定位置附近设施（卫生间、停车场、餐厅、游客中心、公交站等）。⚠️ 附近搜索必须用此工具，不要用 plan_route。",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "参考位置，如具体景点、片区或'当前位置'",
                    },
                    "facility_type": {
                        "type": "string",
                        "description": "设施类型：卫生间/厕所、停车场、餐厅/美食、游客中心、公交站、便利店",
                    },
                    "radius_meters": {
                        "type": "integer",
                        "default": 5000,
                        "description": "搜索半径(米)，默认5000",
                    },
                    "include_route": {
                        "type": "boolean",
                        "default": False,
                        "description": "是否同时规划到最近结果的路线。只有用户明确问怎么走、路线、导航、带我去时才设为 true；单纯找停车场/厕所/餐厅时必须为 false。",
                    },
                },
                "required": ["location", "facility_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plan_route",
            "description": "规划A→B出行路线。⚠️ 仅用于明确路线查询，不要用于搜索附近设施。",
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {
                        "type": "string",
                        "description": "起点，如具体地点或'当前位置'",
                    },
                    "destination": {
                        "type": "string",
                        "description": "目的地，如具体景点、场馆或服务点",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["walking", "riding", "transit", "driving"],
                        "default": "transit",
                        "description": "walking=步行、riding=骑行、transit=公交、driving=驾车",
                    },
                },
                "required": ["origin", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_weather",
            "description": "查询某地天气（温度、风力、降雨、出行建议）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "位置，默认使用当前位置或数据集默认城市",
                        "default": "",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "联网搜索最新信息。⚠️ 本地有数据时不要用（景点介绍/门票/开放时间请用 search_scenic_info）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_traffic",
            "description": "查询实时交通路况。",
            "parameters": {
                "type": "object",
                "properties": {
                    "route": {
                        "type": "string",
                        "description": "路线或区域，如'从当前位置到某景点'、'市区'",
                    },
                },
                "required": ["route"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "greet_user",
            "description": "响应问候/道别，返回欢迎语和快捷建议。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "show_profile",
            "description": "展示用户偏好画像（兴趣、出游群体、预算）。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "emergency_help",
            "description": "紧急情况指导（走失/受伤/迷路/失物）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "situation": {
                        "type": "string",
                        "description": "紧急情况描述",
                    },
                },
                "required": ["situation"],
            },
        },
    },
]

# ═══════════════════════════════════════════════════════════════
# Prompt Caching 基础设施 (B2.3)
# ═══════════════════════════════════════════════════════════════

# 最大消息历史长度（超出时自动截断旧消息）
MAX_MESSAGE_HISTORY = 12
# Tool result 最大字符数（超出时智能截断）
MAX_TOOL_RESULT_CHARS = 1500
# 预估 token 上限（超出时触发消息截断）
ESTIMATED_TOKEN_LIMIT = 6000


def _estimate_tokens(text: str) -> int:
    """粗略估算 token 数（中文 ~1.5 字符/token，英文 ~4 字符/token）。"""
    if not text:
        return 0
    chinese_chars = len(re.findall(r'[一-鿿]', text))
    other_chars = len(text) - chinese_chars
    return int(chinese_chars / 1.5 + other_chars / 4)


def _estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    """估算消息列表的总 token 数。"""
    total = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            total += _estimate_tokens(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    total += _estimate_tokens(str(part.get("text", "")))
        # tool_calls 也消耗 token
        for tc in msg.get("tool_calls") or []:
            total += _estimate_tokens(json.dumps(tc, ensure_ascii=False))
    # 工具定义 token（静态 ~800 tokens）
    total += 800
    return total


def _compress_tool_result(content: str, max_chars: int = MAX_TOOL_RESULT_CHARS) -> str:
    """智能压缩工具返回结果，保留关键信息。"""
    if len(content) <= max_chars:
        return content
    # 保留开头和结尾（开头通常是关键答案，结尾是总结）
    head = content[:max_chars * 3 // 4]
    tail = content[-(max_chars // 4):]
    # 在句子边界截断
    cut = max(head.rfind("。"), head.rfind("\n"), head.rfind("；"))
    if cut > max_chars // 2:
        head = head[:cut + 1]
    else:
        head = head[:max_chars * 3 // 4]
    return f"{head}\n...[已截断，共{len(content)}字符]...\n{tail}"


def _trim_messages(messages: list[dict[str, Any]], max_messages: int = MAX_MESSAGE_HISTORY) -> list[dict[str, Any]]:
    """截断消息历史，保留 system message + 最近的 N 条消息。"""
    if len(messages) <= max_messages:
        return messages
    # 始终保留 system message（第一条）
    system_msg = messages[0] if messages and messages[0]["role"] == "system" else None
    recent = messages[-(max_messages - (1 if system_msg else 0)):]
    if system_msg:
        return [system_msg] + [m for m in recent if m["role"] != "system"]
    return recent


# ═══════════════════════════════════════════════════════════════
# 响应模型
# ═══════════════════════════════════════════════════════════════
