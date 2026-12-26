from __future__ import annotations

from functools import lru_cache
from typing import Any

from .agent_v2 import ToolUseAgent
from .config import AGENT_ANSWER_LLM_MODEL
from .cache import QueryCache
from .context import FileContextStore
from .feedback import FeedbackTracker
from .precompute import QueryPrecomputer
from .llm import OpenAICompatibleAnswerClient
from .profiles import TouristBehaviorProfileStore
from .retriever import ScenicRetriever
from .tools import (
    AmapMcpTool,
    EmergencyTool,
    FacilityPoiTool,
    GreetingTool,
    NearbySearchTool,
    OpenWebSearchTool,
    ProfileTool,
    RecommendTool,
    RoutePersonalizeTool,
    RouteTool,
    ScenicPlaceResolverTool,
    ScenicQaTool,
    ToolRegistry,
    ToolSpec,
    TrafficTool,
    WeatherTool,
)


def _build_agent() -> ToolUseAgent:
    """工厂函数：创建完整装配的 ToolUseAgent 实例。

    所有工具、缓存、预计算、反馈组件在此注入。
    """
    # ── 基础设施 ─────────────────────────────────────────
    query_cache = QueryCache(max_entries=500)
    context_store = FileContextStore()
    query_precomputer = QueryPrecomputer()
    feedback_tracker = FeedbackTracker()
    retriever = ScenicRetriever()
    query_analyzer = OpenAICompatibleAnswerClient()

    # B5: 两步 LLM —— tool_llm 选工具（强模型），answer_llm 生成回答（快模型）
    answer_llm = OpenAICompatibleAnswerClient()
    if answer_llm.enabled:
        answer_llm.model = AGENT_ANSWER_LLM_MODEL

    # ── 13 个工具 ──────────────────────────────────────
    greeting_tool = GreetingTool()
    profile_tool = ProfileTool()
    qa_tool = ScenicQaTool()
    recommend_tool = RecommendTool()
    nearby_tool = NearbySearchTool()
    # 共享高德 Place 客户端（实时门票/开放时间查询）
    qa_tool._place_client = nearby_tool.place_client
    place_resolver_tool = ScenicPlaceResolverTool(
        attraction_names=retriever.attraction_names,
        context_store=context_store,
        amap_service_client=nearby_tool.amap_service_client,
        place_client=nearby_tool.place_client,
    )
    facility_tool = FacilityPoiTool(
        resolver_tool=place_resolver_tool,
        amap_service_client=nearby_tool.amap_service_client,
        place_client=nearby_tool.place_client,
    )
    open_web_tool = OpenWebSearchTool()
    route_tool = RouteTool()
    route_personalize_tool = RoutePersonalizeTool()
    traffic_tool = TrafficTool()
    weather_tool = WeatherTool()
    emergency_tool = EmergencyTool()
    amap_mcp_tool = AmapMcpTool()

    # ── 工具注册表 ─────────────────────────────────────
    registry = ToolRegistry(
        (
            ToolSpec(
                "greeting_tool",
                "固定欢迎语与快捷建议",
                "conversation",
                function_name="greet_user",
                argument_aliases={"question": "_empty"},
            ),
            greeting_tool,
        ),
        (
            ToolSpec(
                "profile_tool",
                "读取游客画像偏好",
                "profile",
                function_name="show_profile",
                dependencies=("behavior_profile", "context"),
            ),
            profile_tool,
        ),
        (
            ToolSpec(
                "scenic_qa_tool",
                "本地景点知识库问答",
                "rag",
                function_name="search_scenic_info",
                dependencies=("chunks",),
                argument_aliases={"question": "question"},
                default_kwargs={"answer_mode": "qa"},
                chunk_query="{attraction_name} {question}",
            ),
            qa_tool,
        ),
        (
            ToolSpec(
                "recommend_tool",
                "基于知识库做景点推荐",
                "rag",
                function_name="recommend_attractions",
                dependencies=("chunks", "behavior_profile"),
                argument_aliases={"question": "_query", "requested_count": "count", "region_anchor": "region"},
                default_kwargs={"intent_mode": "attraction_recommend"},
                chunk_query="{attraction_type} {theme} {region}",
            ),
            recommend_tool,
        ),
        (ToolSpec("scenic_place_resolver_tool", "解析当前位置、景点或内部点位", "geospatial"), place_resolver_tool),
        (
            ToolSpec(
                "facility_poi_tool",
                "查询附近厕所、停车场、游客中心等设施",
                "search",
                dependencies=("session_id", "location_status"),
                argument_aliases={"question": "question"},
            ),
            facility_tool,
        ),
        (
            ToolSpec(
                "nearby_search_tool",
                "基于高德地图与联网做附近搜索",
                "search",
                function_name="search_nearby",
                handler="search_nearby",
            ),
            nearby_tool,
        ),
        (
            ToolSpec(
                "open_web_search_tool",
                "联网搜索与综合回答",
                "search",
                fallback_only=True,
                function_name="web_search",
                argument_aliases={"question": "query"},
            ),
            open_web_tool,
        ),
        (
            ToolSpec(
                "route_tool",
                "路线规划与地图深链",
                "route",
                function_name="plan_route",
                handler="plan_route",
            ),
            route_tool,
        ),
        (ToolSpec("route_personalize_tool", "路线个性化排序（内部工具，非LLM调用）", "route", fallback_only=True), route_personalize_tool),
        (
            ToolSpec(
                "traffic_tool",
                "交通与路况补充",
                "route",
                function_name="check_traffic",
                dependencies=("location_status",),
                argument_aliases={"question": "route", "location": "_none"},
                location_arg="route",
            ),
            traffic_tool,
        ),
        (
            ToolSpec(
                "weather_tool",
                "天气查询",
                "weather",
                function_name="check_weather",
                dependencies=("location_status", "weather_date"),
                argument_aliases={"location": "location"},
                location_arg="location",
            ),
            weather_tool,
        ),
        (
            ToolSpec(
                "emergency_tool",
                "应急指导",
                "safety",
                function_name="emergency_help",
                argument_aliases={"question": "situation"},
            ),
            emergency_tool,
        ),
        (
            ToolSpec(
                "amap_mcp_tool",
                "高德官方 MCP Server 工具（15 个官方地图工具，内部/联调）",
                "geospatial",
                fallback_only=True,
            ),
            amap_mcp_tool,
        ),
    )

    # ── 组装 Agent ─────────────────────────────────────
    agent = ToolUseAgent(
        retriever=retriever,
        llm_client=query_analyzer,
        registry=registry,
        context_store=context_store,
        answer_llm_client=answer_llm,
        query_cache=query_cache,
        query_precomputer=query_precomputer,
        feedback_tracker=feedback_tracker,
    )
    agent.profile_store = TouristBehaviorProfileStore()
    return agent


@lru_cache(maxsize=1)
def get_agent_service() -> ToolUseAgent:
    """返回全局唯一的 ToolUseAgent 单例。"""
    return _build_agent()
