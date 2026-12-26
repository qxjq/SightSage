from __future__ import annotations

from typing import Any

from .config import AGENT_RECOMMEND_TOP_K, AGENT_RETRIEVE_TOP_K, AGENT_ROUTE_RETRIEVE_TOP_K
from .logging_config import get_agent_logger
from .location import LocationStatus, evaluate_location
from .tools import (
    EMERGENCY_TERMS,
    GREETING_TERMS,
    NEARBY_TERMS,
    PROFILE_TERMS,
    SERVICE_TERMS,
    WEATHER_TERMS,
    ToolResult,
)


logger = get_agent_logger("fast_path")


class AgentFastPathMixin:
    # ── B4.1: 快速通道 ──────────────────────────────────────

    def _is_fast_path(self, text: str) -> bool:
        """B4.1: 判断查询是否可跳过 LLM，直接用规则处理。

        移植自 service.py:247-272，将 greeting/emergency/profile/weather/simple-facts
        从 LLM 决策路径中剥离，延迟从 ~2700ms 降至 ~200-500ms。
        """
        q = text.strip()
        # 短问候/小谈 (≤24 字符)
        if any(t in q for t in GREETING_TERMS) and len(q) <= 24:
            return True
        # 紧急情况
        if any(t in q for t in EMERGENCY_TERMS):
            return True
        # 偏好查询
        if any(t in q for t in PROFILE_TERMS):
            return True
        # 短天气查询 (≤30 字符)
        if any(t in q for t in WEATHER_TERMS) and len(q) <= 30:
            return True
        # 附近设施查询：绕过 LLM 直接调用 FacilityPoiTool + RouteTool
        # 避免 LLM 错误地将"附近厕所"路由到 web_search/scenic_search
        if any(t in q for t in NEARBY_TERMS) and any(
            t in q for t in SERVICE_TERMS
        ):
            return True
        if self._is_nearby_attraction_recommend_query(q):
            return True
        # 简单事实查询：已知景点名 + 事实词
        has_fact = any(
            term in q for term in ("门票", "票价", "多少钱", "开放时间", "几点开门", "地址", "电话", "预约")
        )
        if has_fact and (self.retriever.find_explicit_attraction(q) or self._has_attraction_name_prefix(q, self.retriever.attraction_names)):
            return True
        # 景点介绍/讲解查询：已知景点名 + 介绍类词
        has_intro = any(
            term in q for term in ("介绍", "讲解", "讲讲", "说说", "是什么", "有什么特色", "怎么样", "好玩吗", "怎么玩", "游玩", "攻略", "值得去", "好玩")
        )
        if has_intro and (
            self.retriever.find_explicit_attraction(q)
            or self._has_attraction_name_prefix(q, self.retriever.attraction_names)
        ):
            return True
        # 路况查询：traffic API 数据不稳定，跳过 LLM 直接返回引导
        if any(t in q for t in ('路况', '堵车', '拥堵', '交通', '通行', '通不通', '封路', '管制', '施工', '事故', '堵不堵')):
            return True
        # 简单路线查询：已关闭快速通道（正则无法可靠提取起终点），改走 LLM plan_route
        # if self._is_simple_route_query(q):
        #     return True
        # 泛化推荐查询：无具体景点名的推荐/发现类
        if self._is_current_location_route_query(q):
            return True
        if self._is_generic_recommend_query(q):
            return True
        return False

    def _is_simple_route_query(self, text: str) -> bool:
        """检测 从A到B 模式的简单路线查询，跳过 LLM 直接调 route_tool。"""
        import re as _re
        q = text.strip()
        has_route = any(t in q for t in ('怎么去', '怎么走', '怎么到', '如何去', '如何走', '多远', '远不远', '路线', '导航', '前往', '走多久', '多久到', '要多久', '多长时间', '步行多久'))
        if not has_route:
            return False
        for pat in (
            r'从(.+?)(?:到|去|前往)(.+?)(?:怎么|多远|路线|导航|$)',
            r'(.{2,8})(?:到|去|前往)(.{2,8})(?:怎么|多远|路线|导航|$)',
        ):
            m = _re.search(pat, q)
            if m:
                origin = m.group(1).strip()
                dest = m.group(2).strip()
                if len(origin) >= 2 and len(dest) >= 2:
                    org_match = self.retriever.find_explicit_attraction(origin)
                    dst_match = self.retriever.find_explicit_attraction(dest)
                    org_region = self.retriever.has_region_anchor(origin)
                    dst_region = self.retriever.has_region_anchor(dest)
                    if org_match or dst_match or org_region or dst_region:
                        return True
        return False

    def _is_generic_recommend_query(self, text: str) -> bool:
        """检测泛化推荐查询（无具体景点名），跳过 LLM 直接调 recommend_tool。"""
        q = text.strip()
        has_recommend = any(t in q for t in (
            '推荐', '有什么玩的', '有哪些景点', '哪里好玩', '值得去',
            '必去', '有什么景点', '好玩的', '值得游玩', '一日游', '攻略',
            '去哪', '什么地方', '带娃', '带孩子', '好玩的地方',
        ))
        if not has_recommend:
            return False
        if self.retriever.find_explicit_attraction(q):
            return False
        return True

    def _is_nearby_attraction_recommend_query(self, text: str) -> bool:
        q = text.strip()
        if not any(t in q for t in NEARBY_TERMS):
            return False
        scenic_terms = (
            "景点", "景区", "好玩", "游玩", "玩的地方", "值得去", "值得游玩",
            "推荐", "适合", "拍照", "打卡", "风景", "夜景", "亲子", "带娃",
        )
        if not any(t in q for t in scenic_terms):
            return False
        if self.retriever.find_explicit_attraction(q):
            return False
        return True

    def _is_current_location_route_query(self, text: str) -> bool:
        q = text.strip()
        if len(q) > 80:
            return False
        has_route = any(term in q for term in ("怎么走", "怎么去", "导航", "路线", "带我去", "前往", "到"))
        if not has_route:
            return False
        return bool(self._extract_current_location_route_destination(q))

    def _extract_current_location_route_destination(self, text: str) -> str:
        import re as _re
        q = text.strip()
        patterns = (
            r"^(?:怎么去|如何去|怎么到|如何到|怎样去|怎样到)([^，。！？?]{2,30}?)(?:$|[，。！？?])",
            r"^(?:去|到|前往|带我去)([^，。！？?]{2,30}?)(?:怎么走|怎么去|导航|路线|$)",
            r"([^，。！？?]{2,30}?)(?:怎么走|怎么去|导航|路线)$",
        )
        for pattern in patterns:
            match = _re.search(pattern, q)
            if not match:
                continue
            dest = match.group(1).strip()
            dest = _re.sub(r"^(?:从这里|当前位置|我这里|附近)", "", dest).strip()
            dest = _re.sub(r"(?:步行|走路|骑行|开车|驾车|公交|地铁|打车)$", "", dest).strip()
            if dest and dest not in {"这里", "当前位置", "附近"}:
                return dest
        return ""

    def _is_current_location_route_query(self, text: str) -> bool:
        q = text.strip()
        if len(q) > 80:
            return False
        has_route = any(term in q for term in (
            "\u600e\u4e48\u53bb", "\u600e\u4e48\u8d70", "\u600e\u4e48\u5230", "\u5982\u4f55\u53bb",
            "\u600e\u4e48\u5750", "\u5750\u516c\u4ea4\u53bb", "\u516c\u4ea4\u53bb", "\u516c\u5171\u4ea4\u901a\u53bb",
            "\u5bfc\u822a", "\u8def\u7ebf", "\u5e26\u6211\u53bb", "\u524d\u5f80"
        ))
        return has_route and bool(self._extract_current_location_route_destination(q))

    def _extract_current_location_route_destination(self, text: str) -> str:
        import re as _re
        q = text.strip()
        clean = _re.sub(
            r"^(?:\u600e\u4e48|\u5982\u4f55|\u600e\u6837)?(?:\u5750)?(?:\u516c\u5171\u4ea4\u901a|\u516c\u4ea4|\u5730\u94c1|\u5750\u8f66|\u6b65\u884c|\u8d70\u8def|\u9a91\u884c|\u5f00\u8f66|\u9a7e\u8f66|\u6253\u8f66)?(?:\u53bb|\u5230|\u524d\u5f80)",
            "",
            q,
        ).strip()
        clean = _re.sub(r"(?:\u600e\u4e48\u8d70|\u600e\u4e48\u53bb|\u5bfc\u822a|\u8def\u7ebf)$", "", clean).strip()
        clean = _re.sub(r"^(?:\u8fd9\u91cc|\u5f53\u524d\u4f4d\u7f6e|\u6211\u8fd9\u91cc|\u9644\u8fd1)", "", clean).strip()
        clean = _re.sub(r"(?:\u516c\u5171\u4ea4\u901a|\u516c\u4ea4|\u5730\u94c1|\u5750\u8f66|\u6b65\u884c|\u8d70\u8def|\u9a91\u884c|\u5f00\u8f66|\u9a7e\u8f66|\u6253\u8f66)$", "", clean).strip()
        clean = clean.strip(" ，。！？?；;")
        if 2 <= len(clean) <= 30 and clean not in {"\u8fd9\u91cc", "\u5f53\u524d\u4f4d\u7f6e", "\u9644\u8fd1"}:
            return clean
        return ""

    @staticmethod
    def _has_attraction_name_prefix(query: str, attraction_names: list[str] | None = None) -> bool:
        """检查 query 是否以已知景点名为前缀或包含完整景点名。"""
        # 在实例方法中使用时，attraction_names 由调用者传入
        for name in (attraction_names or []):
            if len(name) < 2:
                continue
            if name in query:
                return True
            if len(name) <= 6 and query.startswith(name):
                return True
            if len(name) <= 6:
                for n in (2, 3):
                    if len(query) >= n and name.startswith(query[:n]):
                        return True
            if len(name) > 6 and len(query) >= 3:
                for n in (3, 4):
                    if len(query) >= n and name.startswith(query[:n]):
                        return True
        return False

    def _parse_weather_query(self, text: str) -> tuple[str, str]:
        """从天气查询中提取位置名称和日期提示。

        Returns:
            (location_name, date_hint) — location_name 为用户指定的位置，
            date_hint 为 "" (今天), "tomorrow" (明天), "multi_day" (近几天)
        """
        # 日期检测
        date_hint = ""
        if any(w in text for w in ("明天", "明日", "明儿")):
            date_hint = "tomorrow"
        elif any(w in text for w in ("昨天", "咋天", "昨日", "昨儿")):
            date_hint = "yesterday"
        elif any(w in text for w in ("这几天", "这周", "这星期", "一周", "最近几天", "后面几天")):
            date_hint = "multi_day"

        # 按长度降序排列，优先匹配长名称。
        for loc in self._known_location_names():
            if loc in text:
                return loc, date_hint

        return "", date_hint

    def _handle_fast_path(
        self,
        text: str,
        session_id: str,
        location_status: LocationStatus | None = None,
        behavior_profile: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """B4.1: 快速通道处理——跳过 LLM，直接调用工具。

        Returns:
            与 _build_response() 兼容的响应结构。
        """
        q = text.strip()
        tool_result: ToolResult | None = None
        extra_tool_results: list[ToolResult] = []

        # 优先匹配紧急情况
        if any(t in q for t in EMERGENCY_TERMS):
            tool_result = self.registry.get("emergency_tool").run(question=text)
        # 偏好查询
        elif any(t in q for t in PROFILE_TERMS):
            ctx = self.context_store.load(session_id) or {}
            tool_result = self.registry.get("profile_tool").run(profile=behavior_profile, context=ctx)
        # 天气（短查询）
        elif any(t in q for t in WEATHER_TERMS) and len(q) <= 30:
            ls = location_status or evaluate_location(None)
            weather_location, weather_date = self._parse_weather_query(q)
            tool_result = self.registry.get("weather_tool").run(
                location_status=ls,
                location=weather_location or self._default_location_name(),
                date_hint=weather_date,
            )
        # 附近设施查询：直接调用 FacilityPoiTool + 自动串联路线
        # 只返回 route_plan（路线），不返回单独的 facility_plan（设施列表）
        elif any(t in q for t in NEARBY_TERMS) and any(t in q for t in SERVICE_TERMS):
            ls = location_status or evaluate_location(None)
            logger.debug(
                "_handle_fast_path: nearby facility query, loc usable=%s, lat=%s, lng=%s",
                ls.usable,
                ls.lat,
                ls.lng,
            )
            fr = self.registry.get("facility_poi_tool").run(
                question=text, session_id=session_id, location_status=ls,
            )
            if fr.ok:
                route_result = self._plan_route_to_facility(fr, ls, "", text)
                if route_result is not None:
                    # 用路线结果替换设施结果作为主 tool_result（前端只展示路线卡片）
                    tool_result = route_result
                else:
                    tool_result = fr
            elif not fr.ok:
                # FacilityPoiTool 失败，尝试 NearbySearchTool 兜底
                nr = self.registry.get("nearby_search_tool").run(
                    question=text, location_status=ls,
                )
                if nr.ok:
                    tool_result = nr
                else:
                    tool_result = fr
        # Nearby attraction discovery must use spatial search around the app GPS.
        # This is separate from generic recommendation, which is RAG/profile based.
        elif self._is_nearby_attraction_recommend_query(q):
            ls = location_status or evaluate_location(None)
            if ls.lat is None or ls.lng is None:
                tool_result = ToolResult(
                    "nearby_search_tool",
                    False,
                    "我需要拿到你的当前位置，才能按“附近”推荐好玩的地方。请先打开手机定位权限，或告诉我你现在在哪个景点/地标附近。",
                    data={"scope": "missing_current_location", "location_status": ls.to_dict(), "results": []},
                )
            else:
                anchor = " ".join(
                    str(part or "").strip()
                    for part in (ls.city, ls.district, ls.poi or ls.display_name)
                    if str(part or "").strip()
                )
                query_variants = [
                    text,
                    "附近旅游景点",
                    "附近好玩的地方",
                    "附近适合拍照打卡的景点",
                ]
                if anchor:
                    query_variants.extend([f"{anchor} 附近旅游景点", f"{anchor} 周边好玩的地方"])
                tool_result = self.registry.get("nearby_search_tool").run(
                    question=text,
                    location_status=ls,
                    query_variants=query_variants,
                    search_mode="auto",
                )
        elif self._is_current_location_route_query(q):
            ls = location_status or evaluate_location(None)
            destination = self._extract_current_location_route_destination(q)
            chunks = self.retriever.retrieve(destination, top_k=AGENT_ROUTE_RETRIEVE_TOP_K)
            tool_result = self.registry.get("route_tool").run(
                question=f"去{destination}怎么走",
                location_status=ls,
                chunks=chunks,
                location=None,
            )
            if tool_result.ok:
                personalize_result = self.registry.get("route_personalize_tool").run(
                    route_result=tool_result,
                    question=text,
                    profile=behavior_profile,
                )
                if personalize_result.ok and isinstance(tool_result.data, dict):
                    route_payload = tool_result.data.get("route")
                    selected_option = personalize_result.data.get("selected_option")
                    if isinstance(route_payload, dict) and isinstance(selected_option, dict):
                        route_payload["selected_option"] = selected_option
                        route_payload["selected_mode"] = str(selected_option.get("mode") or "")
                        route_payload["mode"] = str(selected_option.get("mode") or route_payload.get("mode") or "")
                        route_payload["tts_tips"] = str(selected_option.get("summary") or route_payload.get("tts_tips") or "")
                        route_payload["deeplink_app_url"] = str(selected_option.get("deeplink_app_url") or route_payload.get("deeplink_app_url") or "")
                        route_payload["distance_meters"] = selected_option.get("distance_meters")
                        route_payload["duration_seconds"] = selected_option.get("duration_seconds")
                        route_payload["steps"] = list(selected_option.get("steps") or route_payload.get("steps") or [])
                        route_payload["personalization_score"] = selected_option.get("personalization_score")
                        route_payload["personalization_reasons"] = list(selected_option.get("personalization_reasons") or [])
                        route_payload["ranked_options"] = list(personalize_result.data.get("ranked_options") or [])
                    tool_result.message = personalize_result.message or tool_result.message
                from concurrent.futures import ThreadPoolExecutor as _FutExec, TimeoutError as _FutTimeout
                _enrich_exec = _FutExec(max_workers=1)
                try:
                    _enrich_fut = _enrich_exec.submit(
                        self.registry.get("route_tool").enrich_selected_real_routes,
                        route_result=tool_result,
                        question=text,
                        profile=behavior_profile,
                    )
                    try:
                        real_route_result = _enrich_fut.result(timeout=5.0)
                        if real_route_result and real_route_result.ok:
                            tool_result.message = real_route_result.message or tool_result.message
                    except _FutTimeout:
                        pass  # enrich 超时，保留 personalize 结果
                finally:
                    _enrich_exec.shutdown(wait=False, cancel_futures=True)
        # 简单事实查询 / 景点介绍
        elif any(term in q for term in ("门票", "票价", "多少钱", "开放时间", "几点开门", "地址", "电话", "预约", "介绍", "讲解", "讲讲", "说说", "是什么", "有什么特色", "怎么样", "好玩吗", "怎么玩", "游玩", "攻略", "值得去", "好玩")):
            chunks = self.retriever.retrieve(text, top_k=AGENT_RETRIEVE_TOP_K)
            if chunks:
                tool_result = self.registry.get("scenic_qa_tool").run(
                    question=text, chunks=chunks, answer_mode="qa",
                )
            else:
                tool_result = self.registry.get("greeting_tool").run(question=text)
        # 路况查询：跳过 高德 API，直接返回引导
        elif any(t in q for t in ("路况", "堵车", "拥堵", "交通", "通行", "通不通", "封路", "管制", "施工", "事故", "堵不堵")):
            tool_result = ToolResult(
                "traffic_tool", True,
                "当前未能获取到实时路况数据。建议使用高德地图 App 查看实时交通状况；节假日和早晚高峰请预留更多出行时间。",
                data={"traffic_status": "unavailable", "message_type": "cached_guidance"},
            )
        # 简单路线查询：从A到B 模式，直接调 route_tool
        elif self._is_simple_route_query(q):
            ls = location_status or evaluate_location(None)
            import re as _re2
            for pat in (
                r'从(.+?)(?:到|去|前往)(.+?)(?:怎么|多远|路线|导航|$)',
                r'(.{2,8})(?:到|去|前往)(.{2,8})(?:怎么|多远|路线|导航|$)',
            ):
                m = _re2.search(pat, q)
                if m:
                    origin = m.group(1).strip()
                    dest = m.group(2).strip()
                    # 验证 origin 是否为已知地点：非已知景点/区域则回退 GPS
                    org_valid = bool(
                        self.retriever.find_explicit_attraction(origin)
                        or self.retriever.has_region_anchor(origin)
                    )
                    if org_valid:
                        query = f"从{origin}到{dest}"
                    else:
                        origin = ""
                        query = f"怎么去{dest}"
                    mode_cn = "驾车"  # 旅游场景默认驾车，避免跨城步行64km
                    if any(t in q for t in ("走路", "步行", "徒步")):
                        mode_cn = "步行"
                    elif any(t in q for t in ("公交", "地铁", "坐车")):
                        mode_cn = "公交"
                    query = f"{query} {mode_cn}"
                    chunks = self.retriever.retrieve(dest, top_k=AGENT_ROUTE_RETRIEVE_TOP_K)
                    tool_result = self.registry.get("route_tool").run(
                        question=query, location_status=ls, chunks=chunks,
                        location=None if not origin else origin,
                    )
                    break
            if tool_result is None:
                tool_result = self.registry.get("greeting_tool").run(question=text)
        # 泛化推荐查询：直接调 recommend_tool
        elif self._is_generic_recommend_query(q):
            ls = location_status or evaluate_location(None)
            region = ls.search_anchor or ""
            chunks = self.retriever.retrieve(text, top_k=AGENT_RECOMMEND_TOP_K)
            tool_result = self.registry.get("recommend_tool").run(
                question=text, chunks=chunks, profile=behavior_profile,
                requested_count=5, intent_mode="attraction_recommend",
                region_anchor=region,
            )
        # 问候兜底
        else:
            tool_result = self.registry.get("greeting_tool").run(question=text)

        # 构建简单响应：优先用工具消息（含错误信息），工具完全失败时才用兜底
        if tool_result is not None:
            answer = tool_result.message
        else:
            answer = "您好！我是 SightSage 导游助手，有什么可以帮您的？"
        suggestions: list[str] = []
        if isinstance(tool_result.data, dict):
            suggestions = list(tool_result.data.get("suggestions") or [])

        all_tool_results = ([tool_result] if tool_result else []) + extra_tool_results
        route_plan = self._first_tool_payload(all_tool_results, "route_tool")

        logger.debug(
            "_handle_fast_path: tool=%s, ok=%s",
            tool_result.tool if tool_result else "NONE",
            tool_result.ok if tool_result else "N/A",
        )
        logger.debug("_handle_fast_path: extra_tools=%s", [r.tool for r in extra_tool_results])
        logger.debug("_handle_fast_path: route_plan=%s", "PRESENT" if route_plan else "MISSING")

        return {
            "answer": answer,
            "decision": {
                "intent": "fast_path",
                "tools": [tool_result.tool] if tool_result else [],
                "resolved_tools": [tool_result.tool] if tool_result else [],
                "fallback_tools": [],
                "search_mode": "auto",
                "decision_source": "rule_fast_path",
                "notes": "Fast path — skipped LLM",
            },
            "sources": tool_result.sources if tool_result else [],
            "suggestions": suggestions[:3],
            "tool_results": [
                {
                    "tool": tr.tool,
                    "ok": tr.ok,
                    "message": tr.message,
                    "data": tr.data,
                    "sources": tr.sources,
                }
                for tr in all_tool_results
            ],
            "assistant_mode": "native_fast_path",
            "agent_core": {
                "mode": "native_fast_path",
                "llm_model": self.llm.model if self.llm.enabled else "disabled",
                "retrieved_chunks": 0,
                "tool_rounds": 0,
                "tools_used": [tool_result.tool] if tool_result else [],
                "prompt_cache": self.prompt_cache_stats(),
            },
            "facility_plan": None,
            "route_plan": route_plan,
            "weather": tool_result.data if (tool_result and tool_result.tool == "weather_tool") else None,

            "digital_human": {"enabled": False, "voice_text": answer},
            "location_status": (location_status or evaluate_location(None)).to_dict(),
            "app_payload": {
                "status": "ok",
                "session_id": session_id,
                "answer": answer,
                "sources": tool_result.sources if tool_result else [],
                "suggestions": suggestions[:3],
                "assistant_mode": "native_fast_path",
                "facility_plan": None,
                "route_plan": route_plan,
                "weather": tool_result.data if (tool_result and tool_result.tool == "weather_tool") else None,
                "agent_core": {"mode": "native_fast_path", "prompt_cache": self.prompt_cache_stats()},
            },
        }

    # ── 公开 API ──────────────────────────────────────────────
