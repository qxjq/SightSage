from __future__ import annotations

from typing import Any

from .logging_config import get_agent_logger
from .location import LocationStatus, evaluate_location
from .retriever import RetrievedChunk
from .tools import ToolResult


logger = get_agent_logger("response")


class AgentResponseBuilderMixin:
    @staticmethod
    def _find_tool_result(func_name: str, results: list[ToolResult]) -> str:
        for r in results:
            if r.tool == func_name:
                if r.ok:
                    return r.message[:2000]  # 截断，避免上下文爆炸
                return f"工具执行失败: {r.message}"
        return "工具未返回结果"

    # ── 上下文管理 ────────────────────────────────────────────

    @staticmethod
    def _build_conversation_context(session_ctx: dict) -> str:
        """从会话上下文中提取最近对话摘要，注入到 LLM 消息中。"""
        parts: list[str] = []
        # 用户画像
        prefs = session_ctx.get("preferences") or {}
        interests = prefs.get("interests") or []
        budget = prefs.get("budget_level", "")
        group = (session_ctx.get("user_profile") or {}).get("group_type", "")
        behavior = session_ctx.get("behavior_profile") or {}
        profile_bits = []
        if interests:
            profile_bits.append(f"兴趣: {', '.join(interests[:3])}")
        if budget:
            profile_bits.append(f"预算: {budget}")
        if group:
            profile_bits.append(f"出游群体: {group}")
        if behavior:
            preferred_types = list(behavior.get("preferred_types") or [])
            travel_style = list(behavior.get("travel_style") or [])
            consumption = str(behavior.get("consumption_level") or "")
            if preferred_types:
                profile_bits.append(f"登录画像偏好类型: {', '.join(preferred_types[:3])}")
            if travel_style:
                profile_bits.append(f"登录画像风格: {', '.join(travel_style[:3])}")
            if consumption:
                profile_bits.append(f"消费倾向: {consumption}")
        if profile_bits:
            parts.append("用户画像: " + "; ".join(profile_bits))

        # 当前焦点景点
        focus = (session_ctx.get("current_focus") or {}).get("attraction_name", "")
        if focus:
            parts.append(f"当前关注景点: {focus}")

        # 近期对话摘要
        summary = session_ctx.get("summary", "")
        recent = session_ctx.get("recent_turns") or []
        if summary or recent:
            history_bits = []
            if summary:
                history_bits.append(summary)
            for turn in recent[-3:]:  # 最近 3 轮
                u = turn.get("user", "")
                if u and len(u) > 50:
                    u = u[:50] + "..."
                if u:
                    history_bits.append(f"用户问: {u}")
            if history_bits:
                parts.append("对话历史: " + "; ".join(history_bits[-5:]))

        return "\n".join(parts) if parts else ""

    def _build_context_text(self, chunks: list[RetrievedChunk]) -> str:
        """将检索到的 chunks 序列化为 LLM 可读文本。"""
        if not chunks:
            return ""
        lines: list[str] = []
        for i, ch in enumerate(chunks[:8], 1):
            name = ch.metadata.get("attraction_name", "未知")
            atype = ch.metadata.get("attraction_type", "")
            text = ch.text[:300]
            lines.append(f"[{i}] {name} ({atype}): {text}")
        return "\n".join(lines)

    @staticmethod
    def _build_sources(chunks: list[RetrievedChunk], tool_results: list[ToolResult]) -> list[dict[str, Any]]:
        """从检索 chunks 和工具结果构建 sources 列表（去重 + 限制5条）。"""
        seen: set[str] = set()
        sources: list[dict[str, Any]] = []
        # 优先从检索 chunks
        for ch in chunks[:8]:
            cid = ch.metadata.get("chunk_id", "")
            if cid in seen:
                continue
            seen.add(cid)
            sources.append({
                "source": ch.metadata.get("source"),
                "attraction_name": ch.metadata.get("attraction_name"),
                "attraction_type": ch.metadata.get("attraction_type"),
                "chunk_id": cid,
                "score": round(getattr(ch, "score", 0.0), 4),
                "type": "scenic_index",
            })
        # 补充工具返回的 sources
        for tr in tool_results:
            for s in tr.sources[:3]:
                cid = s.get("chunk_id", s.get("source", ""))
                if cid and cid not in seen:
                    seen.add(cid)
                    sources.append(s)
        return sources[:5]

    def _update_context(
        self,
        session_id: str,
        tool_results: list[ToolResult],
        chunks: list[RetrievedChunk],
    ) -> None:
        """更新会话上下文文件。"""
        ctx = self.context_store.load(session_id)
        ctx["session_id"] = session_id
        # 提取景点焦点
        if chunks:
            focus_name = chunks[0].metadata.get("attraction_name", "")
            if focus_name:
                ctx["focus_attraction"] = focus_name
        # 更新最近意图
        if tool_results:
            ctx["last_intent"] = "tool_use"
        self.context_store.save(ctx)

    # ── 响应构造 ──────────────────────────────────────────────

    @staticmethod
    def _first_tool_payload(tool_results: list[ToolResult], tool_name: str) -> dict[str, Any] | None:
        """B4.5: 从 tool_results 中提取指定工具的 data payload。

        仿照 service.py:2328 的 _first_tool_payload() 实现。
        """
        for result in tool_results:
            if result.tool == tool_name and result.data:
                return result.data
        return None

    def _resolve_assistant_mode(self, tool_results: list[ToolResult], had_llm_error: bool = False) -> str:
        """B4.5: 细化 assistant_mode 标记。"""
        if had_llm_error:
            return "native_degraded"
        if not tool_results:
            return "native_no_tools"
        has_web = any(tr.tool == "open_web_search_tool" for tr in tool_results)
        has_local = any(tr.tool != "open_web_search_tool" for tr in tool_results)
        if has_web and has_local:
            return "native_hybrid"
        if has_web:
            return "native_web_only"
        return "native"

    def _build_response(
        self,
        answer: str,
        tool_results: list[ToolResult],
        sources: list[dict[str, Any]],
        session_id: str,
        chunks: list[RetrievedChunk],
        text: str,
    ) -> dict[str, Any]:
        """构建标准 app_payload 兼容响应结构。"""
        # B4.3: 使用实例上存储的真实位置状态
        location_status: LocationStatus = getattr(self, '_current_location_status', None) or evaluate_location({})
        # B4.5: 提取结构化 payload
        route_plan = self._first_tool_payload(tool_results, "route_tool")
        weather = self._first_tool_payload(tool_results, "weather_tool")
        # DEBUG: 输出关键 payload
        logger.debug("_build_response: tool_results=%s", [r.tool for r in tool_results])
        logger.debug("_build_response: route_plan=%s", "PRESENT" if route_plan else "MISSING")
        if route_plan:
            logger.debug("_build_response: route_plan keys=%s", list(route_plan.keys()))
            route_inner = route_plan.get("route") or {}
            if isinstance(route_inner, dict):
                logger.debug(
                    "_build_response: route_inner keys=%s, options=%s",
                    list(route_inner.keys()),
                    len(route_inner.get("route_options") or []),
                )
        # B4.5: 细化 assistant_mode
        assistant_mode = self._resolve_assistant_mode(tool_results)
        # B4.5: 上下文感知的建议
        suggestions = self._generate_suggestions(
            answer=answer, question=text, tool_results=tool_results,
            location_status=location_status, chunks=chunks,
        )

        ls_dict = location_status.to_dict()
        ls_compact = {
            "usable": ls_dict.get("usable", False),
            "quality": ls_dict.get("quality", "missing"),
            "message": ls_dict.get("message", ""),
            "lat": ls_dict.get("lat"),
            "lng": ls_dict.get("lng"),
            "coord_type": ls_dict.get("coord_type", ""),
            "accuracy_m": ls_dict.get("accuracy_m"),
            "source": ls_dict.get("source", ""),
            "timestamp": ls_dict.get("timestamp", ""),
            "age_seconds": ls_dict.get("age_seconds"),
            "display_name": ls_dict.get("display_name", ""),
            "search_anchor": ls_dict.get("search_anchor", ""),
            "province": ls_dict.get("province", ""),
            "city": ls_dict.get("city", ""),
            "district": ls_dict.get("district", ""),
            "street": ls_dict.get("street", ""),
            "poi": ls_dict.get("poi", ""),
            "full_address": ls_dict.get("full_address", ""),
        }

        core = {
            "mode": assistant_mode,
            "llm_model": self.llm.model if self.llm.enabled else "disabled",
            "retrieved_chunks": len(chunks),
            "tool_rounds": len(tool_results),
            "tools_used": [tr.tool for tr in tool_results],
            "prompt_cache": self.prompt_cache_stats(),
        }

        return {
            "answer": answer,
            "decision": {
                "intent": "native_tool_use",
                "tools": [tr.tool for tr in tool_results],
                "resolved_tools": [tr.tool for tr in tool_results],
                "fallback_tools": [],
                "search_mode": "auto",
                "decision_source": "llm_function_calling",
                "notes": f"ToolUseAgent: {len(tool_results)} tools, {len(chunks)} chunks",
            },
            "sources": sources,
            "tool_results": [
                {
                    "tool": tr.tool,
                    "ok": tr.ok,
                    "message": tr.message,
                    "data": tr.data,
                    "sources": tr.sources,
                }
                for tr in tool_results
            ],
            "location_status": ls_compact,
            "assistant_mode": assistant_mode,
            "suggestions": suggestions,
            "facility_plan": None,
            "route_plan": route_plan,
            "weather": weather,

            "digital_human": {"enabled": False, "voice_text": answer},
            "agent_core": core,
            "app_payload": {
                "status": "ok",
                "session_id": session_id,
                "answer": answer,
                "sources": sources,
                "decision": {
                    "intent": "native_tool_use",
                    "tools": [tr.tool for tr in tool_results],
                    "resolved_tools": [tr.tool for tr in tool_results],
                    "fallback_tools": [],
                    "search_mode": "auto",
                    "decision_source": "llm_function_calling",
                    "notes": "",
                },
                "tool_results": [
                    {
                        "tool": tr.tool,
                        "ok": tr.ok,
                        "message": tr.message,
                        "data": tr.data,
                        "sources": tr.sources,
                    }
                    for tr in tool_results
                ],
                "location_status": ls_compact,
                "assistant_mode": assistant_mode,
                "suggestions": suggestions,
                "facility_plan": None,
                "route_plan": route_plan,
                "weather": weather,

                "digital_human": {"enabled": False, "voice_text": answer},
                "agent_core": core,
            },
        }

    def _generate_suggestions(
        self,
        answer: str = "",
        question: str = "",
        tool_results: list[ToolResult] | None = None,
        location_status: LocationStatus | None = None,
        chunks: list[RetrievedChunk] | None = None,
    ) -> list[str]:
        """B4.5: 上下文感知的快捷追问建议。

        基于工具类型、位置、检索到的景点等信息生成相关追问，
        而非简单的关键词匹配。
        """
        tool_results = tool_results or []
        chunks = chunks or []
        used_tools = {tr.tool for tr in tool_results}
        suggestions: list[str] = []

        # 1. 从工具结果的 data.suggestions 中提取
        for tr in tool_results:
            if isinstance(tr.data, dict):
                ss = tr.data.get("suggestions") or []
                for s in ss:
                    if isinstance(s, str) and s not in suggestions:
                        suggestions.append(s)
                if len(suggestions) >= 3:
                    return suggestions[:3]

        # 2. 基于工具类型生成
        if "route_tool" in used_tools:
            suggestions.extend([
                "这条路线的路况怎么样？",
                "目的地天气如何？",
                "附近有什么停车场？",
            ])
        elif "recommend_tool" in used_tools:
            if chunks:
                name = chunks[0].metadata.get("attraction_name", "")
                if name:
                    suggestions.append(f"{name}门票多少钱？")
                    suggestions.append(f"怎么去{name}？")
            suggestions.append("怎么安排一日游路线？")
        elif "scenic_qa_tool" in used_tools:
            if chunks:
                name = chunks[0].metadata.get("attraction_name", "")
                if name:
                    suggestions.append(f"{name}附近有什么好玩的？")
                    suggestions.append(f"怎么去{name}？")
            suggestions.append("开放时间是什么时候？")
        elif "weather_tool" in used_tools:
            suggestions.extend([
                "今天适合去哪个景点？",
                "附近有什么室内景点？",
            ])
        elif "facility_poi_tool" in used_tools or "nearby_search_tool" in used_tools:
            suggestions.extend([
                "怎么去这个地方？",
                "附近还有什么景点？",
            ])

        # 3. 位置感知
        if location_status and location_status.usable:
            area = location_status.search_anchor or location_status.display_name or ""
            if area and "附近有什么" not in str(suggestions):
                suggestions.append(f"{area}附近有什么好玩的？")

        # 4. 景点感知
        if chunks and len(suggestions) < 3:
            for ch in chunks[:2]:
                name = ch.metadata.get("attraction_name", "")
                if name and f"怎么去{name}" not in suggestions:
                    suggestions.append(f"怎么去{name}？")
                    break

        # 5. 通用兜底
        if not suggestions:
            suggestions = [
                "有哪些必去的景点？",
                "怎么安排一日游路线？",
                "最近天气怎么样？",
            ]

        return suggestions[:3]


# ═══════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════
