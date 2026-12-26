"""
Native Tool Use Agent —— 基于 OpenAI Function Calling 的统一 LLM Agent。

与 SightSageTouristAgent（规则决策树）的区别：
  - 单次 LLM 调用同时完成意图理解 + 工具选择 + 参数填充
  - 支持并行工具调用（一次响应中多个 tool_calls）
  - 支持多轮 tool-use（执行结果注回对话，LLM 继续推理）
  - B2.3: Prompt Caching —— 预构建 system+tool 模板，消息截断，token 估算

用法::

    from .agent_v2 import ToolUseAgent
    agent = ToolUseAgent(retriever=retriever, llm=llm_client, registry=registry)
    result = agent.ask("宁波方特东方神画门票多少钱", session_id="s1")
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from .context import FileContextStore
from .config import (
    AGENT_ANSWER_MAX_TOKENS,
    AGENT_MAX_TOOL_ROUNDS,
    AGENT_RESPONSE_BUDGET_SECONDS,
    AGENT_RETRIEVE_TOP_K,
    AGENT_TOOL_BUDGET_SECONDS,
    DEFAULT_CITY,
)
from .deadline import Deadline
from .logging_config import get_agent_logger
from .location import LocationStatus, evaluate_location
from .retriever import ScenicRetriever, RetrievedChunk
from .fast_path import AgentFastPathMixin
from .response_builder import AgentResponseBuilderMixin
from .status import AgentStatusMixin
from .tool_dispatcher import AgentToolDispatcherMixin
from .tools import ToolRegistry, ToolResult

# ═══════════════════════════════════════════════════════════════
# OpenAI Function Calling 工具定义
# ═══════════════════════════════════════════════════════════════

from .llm_contracts import (
    MAX_MESSAGE_HISTORY,
    TOOL_DEFINITIONS,
    _compress_tool_result,
    _trim_messages,
)


logger = get_agent_logger("core")


@dataclass
class ToolUseResponse:
    answer: str
    sources: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════
# Agent 主类
# ═══════════════════════════════════════════════════════════════

class ToolUseAgent(AgentFastPathMixin, AgentToolDispatcherMixin, AgentResponseBuilderMixin, AgentStatusMixin):
    """基于 OpenAI Function Calling 的 Agent。

    与旧版 SightSageTouristAgent 的关键区别:
      - 无规则意图分类器——LLM 自选工具
      - 无决策树——function calling 替代 if-else 链
      - 支持并行 tool_calls
      - 支持多轮工具调用循环
      - B2.3: Prompt Caching —— 预构建模板、消息截断、tool result 压缩
    """

    MAX_TOOL_ROUNDS = AGENT_MAX_TOOL_ROUNDS
    TOOL_BUDGET_SECONDS = AGENT_TOOL_BUDGET_SECONDS
    RESPONSE_BUDGET_SECONDS = AGENT_RESPONSE_BUDGET_SECONDS

    def __init__(
        self,
        retriever: ScenicRetriever,
        llm_client: Any,
        registry: ToolRegistry,
        context_store: FileContextStore | None = None,
        answer_llm_client: Any = None,
        query_cache: Any = None,
        query_precomputer: Any = None,
        feedback_tracker: Any = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm_client
        self.registry = registry
        self.context_store = context_store or FileContextStore()
        # B5: 两步 LLM 策略 —— tool_llm 选工具（强模型），answer_llm 生成回答（快模型）
        self.answer_llm = answer_llm_client if answer_llm_client is not None else llm_client
        # 缓存 & 反馈（可选注入）
        self.query_cache = query_cache
        self.query_precomputer = query_precomputer
        self.feedback_tracker = feedback_tracker
        # B2.3: Prompt cache 统计
        self._prompt_cache_hits = 0
        self._prompt_total_calls = 0
        # B4.1: 构建富化的 system message（含景点列表、分类、区域知识）
        self._cached_system_message: dict[str, Any] = {
            "role": "system",
            "content": self._build_rich_system_prompt(),
        }

    def _default_location_name(self) -> str:
        """Return a neutral location anchor derived from the active dataset."""
        city_counts: dict[str, int] = {}
        district_counts: dict[str, int] = {}
        province_counts: dict[str, int] = {}
        first_name = ""
        for record in self.retriever.attraction_records.values():
            if not first_name and record.name:
                first_name = record.name
            if record.city:
                city_counts[record.city] = city_counts.get(record.city, 0) + 1
            if record.district:
                district_counts[record.district] = district_counts.get(record.district, 0) + 1
            if record.province:
                province_counts[record.province] = province_counts.get(record.province, 0) + 1
        for bucket in (city_counts, district_counts, province_counts):
            if bucket:
                return max(bucket.items(), key=lambda item: item[1])[0]
        if DEFAULT_CITY and DEFAULT_CITY != "中国":
            return DEFAULT_CITY
        return first_name or DEFAULT_CITY or "当前位置"

    def _default_city_name(self) -> str:
        default_anchor = self._default_location_name()
        if default_anchor.endswith("市"):
            return default_anchor
        for record in self.retriever.attraction_records.values():
            if record.city:
                return record.city
        return default_anchor

    def _is_location_dependent_query(self, text: str) -> bool:
        q = str(text or "").strip()
        if not q:
            return False
        route_terms = (
            "\u600e\u4e48\u53bb", "\u600e\u4e48\u8d70", "\u600e\u4e48\u5230", "\u5982\u4f55\u53bb",
            "\u5bfc\u822a", "\u8def\u7ebf", "\u5e26\u6211\u53bb", "\u524d\u5f80", "\u516c\u4ea4",
            "\u5730\u94c1", "\u5750\u8f66", "\u6253\u8f66", "\u9a7e\u8f66", "\u9a91\u884c", "\u6b65\u884c"
        )
        nearby_terms = (
            "\u9644\u8fd1", "\u5468\u8fb9", "\u8fd9\u91cc", "\u5395\u6240", "\u6d17\u624b\u95f4",
            "\u536b\u751f\u95f4", "\u505c\u8f66", "\u51fa\u53e3", "\u516c\u4ea4\u7ad9"
        )
        traffic_terms = ("\u8def\u51b5", "\u5835\u8f66", "\u62e5\u5835", "\u901a\u884c")
        return any(term in q for term in route_terms + nearby_terms + traffic_terms)

    def _known_location_names(self) -> list[str]:
        names: set[str] = set()
        names.update(str(key).strip() for key in getattr(self.retriever, "region_catalog", {}).keys())
        for record in self.retriever.attraction_records.values():
            for value in (record.city, record.district, record.province, record.name):
                clean = str(value or "").strip()
                if clean:
                    names.add(clean)
        return sorted(names, key=len, reverse=True)

    def _prepare_behavior_profile(
        self,
        session_id: str,
        behavior_profile: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """Apply an authenticated behavior profile or clear stale profile state."""
        if behavior_profile:
            if hasattr(self.context_store, "apply_behavior_profile"):
                self.context_store.apply_behavior_profile(session_id, behavior_profile)
            return behavior_profile
        if hasattr(self.context_store, "clear_behavior_profile"):
            self.context_store.clear_behavior_profile(session_id)
        return None

    def _build_rich_system_prompt(self) -> str:
        """构建精简 system prompt，注入当前数据集里的景点领域知识。"""
        by_type: dict[str, list[str]] = {}
        all_names: list[str] = []
        for record in self.retriever.attraction_records.values():
            name = record.name
            if not name:
                continue
            all_names.append(name)
            atype = record.attraction_type or "其他"
            by_type.setdefault(atype, []).append(name)

        # 每类型只列前 8 个景点名（原 15）
        type_lines: list[str] = []
        for atype in sorted(by_type):
            names = by_type[atype][:8]
            type_lines.append(f"  - {atype}: {', '.join(names)}")

        dataset_anchor = self._default_location_name()
        prompt = f"""你是 SightSage 导游助手。你服务的知识库来自当前项目的本地景点数据集，默认区域是「{dataset_anchor}」。基于工具返回结果回答，不编造信息。

## 本地景点（{len(all_names)} 个）

{chr(10).join(type_lines)}

## 规则
1. 只用工具结果回答，不编造
2. 回答简洁实用，禁止 Markdown 标题和加粗
3. 每次回答后给 2-3 个快捷追问
4. 信息不足时用 web_search 补充

## 工具选择
- 具体景点问答 → search_scenic_info
- 景点推荐 → recommend_attractions
- 附近设施 → search_nearby；只有用户明确问“怎么走/路线/导航/带我去”时 include_route=true
- 路线规划 → plan_route
- 天气查询 → check_weather
- 路况查询 → check_traffic
- 最新信息 → web_search
- 问候/道别 → greet_user
        - 紧急情况 → emergency_help"""
        return prompt

    @staticmethod
    def _trace_ms(start: float) -> int:
        return int((time.perf_counter() - start) * 1000)

    def _log_trace(self, trace: dict[str, Any]) -> None:
        try:
            logger.info("request_trace %s", json.dumps(trace, ensure_ascii=False, sort_keys=True))
        except Exception:
            logger.info("request_trace unavailable")

    def _format_retrieval_fallback_answer(self, chunks: list[RetrievedChunk], question: str) -> str:
        """Build a usable answer from local retrieval when every LLM call fails."""
        if not chunks:
            return "抱歉，AI 服务暂时不可用，请稍后重试。"

        names: list[str] = []
        snippets: list[str] = []
        for chunk in chunks[:4]:
            name = str(chunk.metadata.get("attraction_name") or "").strip()
            if name and name not in names:
                names.append(name)
            text = str(chunk.text or "").strip().replace("\n", " ")
            if text:
                snippets.append(text[:120])

        parts = ["AI 服务暂时不可用，我先根据本地景点资料给你一个保守回答："]
        if names:
            parts.append(f"相关景点：{'、'.join(names[:5])}。")
        if snippets:
            parts.append("可参考信息：" + "；".join(snippets[:3]) + "。")
        parts.append("如果你要门票、开放时间、实时路线或天气，建议稍后再问一次，我会再调用实时服务核对。")
        return "\n".join(parts)

    def _format_tool_fallback_answer(self, tool_results: list[ToolResult], chunks: list[RetrievedChunk], question: str) -> str:
        useful = self._rank_tool_results_for_answer(tool_results, question)
        if useful:
            lines = ["我先根据已经查到的结果给你回答："]
            for result in useful[:3]:
                lines.append(str(result.message).strip())
            return "\n".join(lines)
        return self._format_retrieval_fallback_answer(chunks, question)

    def _rank_tool_results_for_answer(self, tool_results: list[ToolResult], question: str = "") -> list[ToolResult]:
        useful = [r for r in tool_results if r.ok and str(r.message or "").strip()]
        if not useful:
            return []

        tools = {r.tool for r in useful}
        has_facility_or_route = bool({"facility_poi_tool", "route_tool", "nearby_search_tool"} & tools)

        def score(result: ToolResult) -> int:
            base = {
                "emergency_tool": 100,
                "facility_poi_tool": 95,
                "route_tool": 90,
                "weather_tool": 85,
                "traffic_tool": 80,
                "recommend_tool": 70,
                "open_web_search_tool": 65,
                "scenic_qa_tool": 60,
                "profile_tool": 55,
                "greeting_tool": 10,
            }.get(result.tool, 40)
            if has_facility_or_route and result.tool in {"greeting_tool", "scenic_qa_tool"}:
                base -= 55
            q = str(question or "")
            if result.tool == "facility_poi_tool" and any(t in q for t in ("附近", "周边", "停车", "厕所", "吃", "公交", "医院", "充电")):
                base += 10
            if result.tool == "route_tool" and any(t in q for t in ("怎么走", "路线", "到", "去", "多远")):
                base += 10
            return base

        ranked = sorted(useful, key=score, reverse=True)
        return [r for r in ranked if score(r) > 0]

    def _compose_structured_tool_answer(self, tool_results: list[ToolResult], question: str) -> str | None:
        """Build deterministic answers for structured tool results.

        These tools already return concrete facts. Sending them through another
        LLM call can add latency and occasionally replace facts with a generic
        fallback, so answer locally when the facts are sufficient.
        """
        ranked = self._rank_tool_results_for_answer(tool_results, question)
        if not ranked:
            return None

        primary_tools = {r.tool for r in ranked[:3]}
        deterministic_tools = {
            "facility_poi_tool",
            "route_tool",
            "weather_tool",
            "traffic_tool",
            "emergency_tool",
            "profile_tool",
        }
        if not (primary_tools & deterministic_tools):
            return None

        lines: list[str] = []
        used: set[str] = set()
        for result in ranked:
            if result.tool in {"greeting_tool"}:
                continue
            if result.tool == "scenic_qa_tool" and primary_tools & {"facility_poi_tool", "route_tool"}:
                continue
            message = self._structured_message_for_tool(result)
            if not message or message in used:
                continue
            used.add(message)
            lines.append(message)
            if len(lines) >= 3:
                break

        if not lines:
            return None
        return "\n".join(lines)

    def _structured_message_for_tool(self, result: ToolResult) -> str:
        data = result.data if isinstance(result.data, dict) else {}
        if result.tool == "facility_poi_tool":
            summary = str(data.get("summary") or result.message or "").strip()
            return summary
        if result.tool == "route_tool":
            route = data.get("route") if isinstance(data.get("route"), dict) else {}
            summary = str(
                data.get("summary")
                or route.get("tts_tips")
                or route.get("summary")
                or result.message
                or ""
            ).strip()
            return summary
        if result.tool == "weather_tool":
            return str(data.get("summary") or result.message or "").strip()
        if result.tool == "traffic_tool":
            return str(data.get("summary") or result.message or "").strip()
        return str(result.message or "").strip()

    def _compact_tool_facts_for_prompt(self, tool_results: list[ToolResult], question: str) -> list[str]:
        facts: list[str] = []
        for result in self._rank_tool_results_for_answer(tool_results, question)[:4]:
            message = self._structured_message_for_tool(result)
            if message:
                facts.append(f"{result.tool}: {_compress_tool_result(message, max_chars=500)}")
        return facts

    @staticmethod
    def _is_bad_fallback_answer(answer: str) -> bool:
        clean = str(answer or "").strip()
        if not clean:
            return True
        markers = (
            "抱歉，我没能理解",
            "换个方式问",
            "工具执行失败",
            "系统查询时出现了技术故障",
            "未能成功调用",
            "工具暂时不可用",
            "无法获取您附近",
        )
        return any(marker in clean for marker in markers)

    def ask(
        self,
        text: str,
        session_id: str,
        location: dict[str, Any] | str | None = None,
        search_mode: str = "auto",
        behavior_profile: dict[str, Any] | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        """执行 agent 查询，返回标准 app_payload 兼容结构。"""
        request_start = time.perf_counter()
        deadline = Deadline(self.RESPONSE_BUDGET_SECONDS)
        trace: dict[str, Any] = {
            "session_id": session_id,
            "query": text[:120],
            "cache_hit": False,
            "precomputed": False,
            "fast_path": False,
            "tool_calls": 0,
            "budget_seconds": self.RESPONSE_BUDGET_SECONDS,
            "timings_ms": {},
        }
        profile_for_request = self._prepare_behavior_profile(session_id, behavior_profile)
        location_status = evaluate_location(location)
        self._current_location_status = location_status  # B4.3: 存为实例属性供 _dispatch/_build_response 使用
        location_dependent = self._is_location_dependent_query(text)
        cache_allowed = profile_for_request is None and not location_dependent

        # ── B3.3: 预计算缓存（最优先） ─────────────────
        if cache_allowed and self.query_precomputer is not None:
            precomputed = self.query_precomputer.get(text)
            if precomputed is not None:
                precomputed["_cache_hit"] = True
                precomputed["_precomputed"] = True
                trace["cache_hit"] = True
                trace["precomputed"] = True
                trace["timings_ms"]["total"] = self._trace_ms(request_start)
                self._log_trace(trace)
                return precomputed

        # ── B1.3: 响应缓存 ─────────────────────────────
        if cache_allowed and self.query_cache is not None:
            cache_hit = self.query_cache.get(text, "", "native")
            if cache_hit is not None:
                app_payload = cache_hit.get("app_payload", {})
                if app_payload:
                    app_payload["session_id"] = session_id
                cache_hit["_cache_hit"] = True
                trace["cache_hit"] = True
                trace["timings_ms"]["total"] = self._trace_ms(request_start)
                self._log_trace(trace)
                return cache_hit

        # B4.1: 快速通道 —— 简单查询直接走规则，跳过 LLM
        if self._is_fast_path(text):
            fast_start = time.perf_counter()
            result = self._handle_fast_path(text, session_id, location_status, behavior_profile=profile_for_request)
            self._after_ask(result, text, session_id=session_id, cache_allowed=cache_allowed)
            trace["fast_path"] = True
            trace["tool_calls"] = len(result.get("tool_results") or [])
            trace["timings_ms"]["fast_path"] = self._trace_ms(fast_start)
            trace["timings_ms"]["total"] = self._trace_ms(request_start)
            self._log_trace(trace)
            return result

        # 1. 检索上下文
        retrieval_start = time.perf_counter()
        chunks = self.retriever.retrieve(text, top_k=AGENT_RETRIEVE_TOP_K)
        context_text = self._build_context_text(chunks)
        trace["retrieved_chunks"] = len(chunks)
        trace["timings_ms"]["retrieval"] = self._trace_ms(retrieval_start)

        # 2. 加载会话上下文
        session_ctx = self.context_store.load(session_id)
        focus_attraction = (session_ctx.get("current_focus") or {}).get("attraction_name", "")
        conv_context = self._build_conversation_context(session_ctx)

        # 3. 构建消息（B2.3: 使用预构建的 system message 模板）
        messages: list[dict[str, Any]] = [self._cached_system_message]
        user_content = text
        # B4.3: 注入用户位置信息到上下文
        location_prefix = ""
        if location_status.usable:
            location_prefix = f"[用户位置: {location_status.display_name or location_status.search_anchor or self._default_location_name()}]\n"
        if conv_context:
            location_prefix = f"[对话上下文]\n{conv_context}\n\n{location_prefix}"
        if context_text:
            user_content = f"{location_prefix}[检索到的本地景点知识]\n{context_text}\n\n[用户问题]\n{text}"
        else:
            user_content = f"{location_prefix}[用户问题]\n{text}"
        if focus_attraction:
            user_content = f"[当前关注的景点: {focus_attraction}]\n{user_content}"
        messages.append({"role": "user", "content": user_content})

        # 4. Tool-use 循环（B2.3: token 监控 + 消息截断）
        tool_results: list[ToolResult] = []
        final_answer = ""

        _tool_start = time.perf_counter()
        for _round in range(self.MAX_TOOL_ROUNDS):
            # 时间预算检查：工具阶段超时则截断
            if time.perf_counter() - _tool_start > self.TOOL_BUDGET_SECONDS or deadline.expired(reserve_seconds=1.2):
                logger.debug("Tool budget exhausted after %s rounds, entering answer phase", _round)
                trace["deadline_cutoff"] = True
                break
            # B2.3: 截断过长消息历史，保护上下文窗口
            if len(messages) > MAX_MESSAGE_HISTORY:
                messages = _trim_messages(messages)

            llm_start = time.perf_counter()
            llm_timeout = deadline.llm_timeout(reserve_seconds=1.5, cap_seconds=8.0)
            if llm_timeout is None:
                final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
                trace["degraded_answer"] = True
                trace["deadline_cutoff"] = True
                break
            data = self._call_llm_with_tools(messages, timeout_seconds=llm_timeout, max_retries=0)
            trace["timings_ms"]["tool_llm"] = trace["timings_ms"].get("tool_llm", 0) + self._trace_ms(llm_start)
            self._prompt_total_calls += 1
            if data is None:
                answer_timeout = deadline.llm_timeout(reserve_seconds=0.8, cap_seconds=3.0)
                if answer_timeout is not None:
                    answer_start = time.perf_counter()
                    final_answer = self._generate_final_answer(text, [], chunks, location_status, timeout_seconds=answer_timeout)
                    trace["timings_ms"]["answer_llm"] = trace["timings_ms"].get("answer_llm", 0) + self._trace_ms(answer_start)
                if not final_answer:
                    final_answer = self._format_retrieval_fallback_answer(chunks, text)
                    trace["degraded_answer"] = True
                break

            tool_calls = self._extract_tool_calls(data)
            if not tool_calls:
                self._prompt_cache_hits += 1  # 工具定义被缓存命中
                final_answer = self._extract_text_from_response(data)
                break

            if deadline.expired(reserve_seconds=1.2):
                final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
                trace["degraded_answer"] = True
                trace["deadline_cutoff"] = True
                break

            # 执行工具调用
            trace["tool_calls"] = trace.get("tool_calls", 0) + len(tool_calls)
            tools_start = time.perf_counter()
            round_results = self._execute_tool_calls(
                tool_calls,
                location_status=getattr(self, '_current_location_status', None),
                behavior_profile=profile_for_request,
                session_id=session_id,
            )
            trace["timings_ms"]["tools"] = trace["timings_ms"].get("tools", 0) + self._trace_ms(tools_start)
            tool_results.extend(round_results)

            # 将 assistant 消息（含 tool_calls）和 tool 结果注入对话
            assistant_msg = self._build_assistant_message(data)
            messages.append(assistant_msg)
            for tc in tool_calls:
                result_text = self._find_tool_result(tc["function"]["name"], round_results)
                # B2.3: 压缩 tool result
                result_text = _compress_tool_result(result_text)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": result_text,
                })

        else:
            # 超过最大轮数 —— 若配置了快模型则跳过工具模型回答生成，直接走 B5 快模型
            if self.answer_llm is not self.llm:
                final_answer = ""  # 由下方 B5 快模型生成
            else:
                messages = _trim_messages(messages, max_messages=MAX_MESSAGE_HISTORY - 1)
                messages.append({
                    "role": "user",
                    "content": "请基于以上所有工具返回的结果，给游客一个完整的回答。不要调用更多工具。",
                })
                llm_start = time.perf_counter()
                llm_timeout = deadline.llm_timeout(reserve_seconds=1.0, cap_seconds=4.0)
                data = self._call_llm_with_tools(messages, timeout_seconds=llm_timeout, max_retries=0) if llm_timeout is not None else None
                trace["timings_ms"]["tool_llm"] = trace["timings_ms"].get("tool_llm", 0) + self._trace_ms(llm_start)
                self._prompt_total_calls += 1
                final_answer = self._extract_text_from_response(data) if data else self._format_tool_fallback_answer(tool_results, chunks, text)
                if data is None:
                    trace["degraded_answer"] = True

        structured_answer = self._compose_structured_tool_answer(tool_results, text) if tool_results else None
        if structured_answer:
            final_answer = structured_answer
            trace["answer_source"] = "structured_tool_facts"

        # B5: 如果使用了工具且配置了独立的 answer_llm（快模型），用快模型重新生成回答
        if (
            tool_results
            and not structured_answer
            and self.answer_llm is not self.llm
            and not deadline.expired(reserve_seconds=1.0)
        ):
            answer_start = time.perf_counter()
            answer_timeout = deadline.llm_timeout(reserve_seconds=0.6, cap_seconds=4.0)
            regenerated = self._generate_final_answer(text, tool_results, chunks, location_status, timeout_seconds=answer_timeout) if answer_timeout is not None else None
            trace["timings_ms"]["answer_llm"] = trace["timings_ms"].get("answer_llm", 0) + self._trace_ms(answer_start)
            if regenerated:
                final_answer = regenerated
            elif not final_answer:
                final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
                trace["degraded_answer"] = True

        if tool_results and self._is_bad_fallback_answer(final_answer):
            final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
            trace["degraded_answer"] = True
            trace["answer_quality_gate"] = "tool_fallback"

        # 5. 更新会话上下文
        self._update_context(session_id, tool_results, chunks)

        # 6. 构建 sources（从检索 chunks，而非工具结果）
        sources = self._build_sources(chunks, tool_results)

        # 7. 构建兼容响应
        result = self._build_response(
            answer=final_answer or "抱歉，我没能理解你的问题，可以换个方式问我吗？",
            tool_results=tool_results,
            sources=sources,
            session_id=session_id,
            chunks=chunks,
            text=text,
        )

        # 8. 缓存写入 + 反馈记录
        self._after_ask(result, text, session_id=session_id, cache_allowed=cache_allowed)
        trace["timings_ms"]["total"] = self._trace_ms(request_start)
        self._log_trace(trace)
        return result

    def _after_ask(self, result: dict[str, Any], text: str, *, session_id: str, cache_allowed: bool = True) -> None:
        """写缓存、更新记忆、记录反馈（ask() 和 fast_path 共享的后处理）。"""
        answer = str((result.get("app_payload") or {}).get("answer") or result.get("answer") or "")
        if session_id and answer and hasattr(self.context_store, "add_turn"):
            try:
                self.context_store.update_from_user_text(
                    session_id,
                    text,
                    attraction_names=getattr(self.retriever, "attraction_names", []),
                )
                self.context_store.add_turn(session_id, text, answer)
            except Exception:
                pass

        # 缓存写入
        if cache_allowed and self.query_cache is not None:
            intent = result.get("decision", {}).get("intent", "")
            if intent not in ("greeting", "emergency", "profile"):
                self.query_cache.set(text, "", intent, result)
        # 反馈记录
        if self.feedback_tracker is not None:
            appeared = list({s.get("attraction_name", "") for s in (result.get("sources") or []) if s.get("attraction_name")})
            if appeared:
                self.feedback_tracker.record_batch_appear(appeared)

    def _generate_final_answer(
        self,
        user_question: str,
        tool_results: list[ToolResult],
        chunks: list[RetrievedChunk],
        location_status: LocationStatus | None = None,
        timeout_seconds: float | None = None,
    ) -> str | None:
        """B5: 用快模型（answer_llm, 如 deepseek-v4-flash）将工具结果总结为最终回答。

        工具选择可继续使用配置模型，但总结工具结果走独立的快模型。
        此方法将 tool_results 压缩后喂给 answer_llm（无工具），获取流畅回答。
        """
        if not self.answer_llm.enabled:
            return None

        # 构建简洁的总结 prompt
        system_content = "你是 SightSage 导游助手。请基于以下工具查询结果，给游客一个简洁实用的回答。不要编造信息，不要使用 Markdown 标题或加粗符号。最后给出 2-3 个快捷问题建议。"

        user_parts: list[str] = [f"[用户问题]\n{user_question}\n"]

        # 注入精选工具事实，避免把无关工具或失败噪声交给总结模型。
        facts = self._compact_tool_facts_for_prompt(tool_results, user_question)
        if facts:
            user_parts.append("[工具事实]\n" + "\n".join(f"- {fact}" for fact in facts))
        else:
            for tr in tool_results:
                status = "成功" if tr.ok else "部分失败"
                msg = _compress_tool_result(tr.message, max_chars=500)
                user_parts.append(f"[{tr.tool} - {status}]\n{msg}".strip())

        # 注入检索到的相关景点
        if chunks:
            chunk_names = list({c.metadata.get("attraction_name", "") for c in chunks[:5] if c.metadata.get("attraction_name")})
            if chunk_names:
                user_parts.append(f"[相关景点]\n{', '.join(chunk_names)}")

        user_parts.append("\n请基于以上信息给游客一个完整、实用的回答。")

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": "\n".join(user_parts)},
        ]

        payload: dict[str, Any] = {
            "model": self.answer_llm.model,
            "messages": messages,
            "max_tokens": AGENT_ANSWER_MAX_TOKENS,
        }
        data = self.answer_llm._post_request(payload, timeout_seconds=timeout_seconds, max_retries=0)
        if data is None:
            return None
        return self._extract_text_from_response(data) or None

    def ask_stream_tokens(
        self,
        text: str,
        session_id: str,
        location: dict[str, Any] | str | None = None,
        search_mode: str = "auto",
        behavior_profile: dict[str, Any] | None = None,
    ):
        """流式版 ask()，逐 token yield 回答内容。

        Yields:
            ("status", dict)  — 管道阶段进度
            ("token", str)    — 回答 token 片段
            ("done", dict)    — 完整结构化响应
        """
        import json as _json
        deadline = Deadline(self.RESPONSE_BUDGET_SECONDS)
        profile_for_request = self._prepare_behavior_profile(session_id, behavior_profile)

        # B4.1: 快速通道 —— 简单查询直接走规则，跳过 LLM
        location_status = evaluate_location(location)
        self._current_location_status = location_status  # B4.3: 存为实例属性
        if self._is_fast_path(text):
            result = self._handle_fast_path(text, session_id, location_status, behavior_profile=profile_for_request)
            answer = result.get("answer", "")
            yield ("status", {"stage": "done", "message": "快速通道处理完成"})
            for i in range(0, len(answer), 3):
                yield ("token", answer[i:i+3])
            self._after_ask(result, text, session_id=session_id, cache_allowed=False)
            yield ("done", result)
            return

        # 1. 检索上下文
        yield ("status", {"stage": "retrieval", "message": "检索本地景点知识库..."})
        chunks = self.retriever.retrieve(text, top_k=AGENT_RETRIEVE_TOP_K)
        context_text = self._build_context_text(chunks)

        # 2. 加载会话上下文
        session_ctx = self.context_store.load(session_id)
        focus_attraction = (session_ctx.get("current_focus") or {}).get("attraction_name", "")
        conv_context = self._build_conversation_context(session_ctx)

        # 3. 构建消息
        messages: list[dict[str, Any]] = [self._cached_system_message]
        user_content = text
        # B4.3: 注入用户位置信息
        location_prefix = ""
        if location_status.usable:
            location_prefix = f"[用户位置: {location_status.display_name or location_status.search_anchor or self._default_location_name()}]\n"
        if conv_context:
            location_prefix = f"[对话上下文]\n{conv_context}\n\n{location_prefix}"
        if context_text:
            user_content = f"{location_prefix}[检索到的本地景点知识]\n{context_text}\n\n[用户问题]\n{text}"
        else:
            user_content = f"{location_prefix}[用户问题]\n{text}"
        if focus_attraction:
            user_content = f"[当前关注的景点: {focus_attraction}]\n{user_content}"
        messages.append({"role": "user", "content": user_content})

        # 4. Tool-use 循环（非流式——需要完整响应来判断 tool_calls）
        tool_results: list[ToolResult] = []
        final_answer = ""

        yield ("status", {"stage": "planning", "message": "分析问题并选择工具..."})

        _tool_start = time.perf_counter()
        for _round in range(self.MAX_TOOL_ROUNDS):
            if time.perf_counter() - _tool_start > self.TOOL_BUDGET_SECONDS or deadline.expired(reserve_seconds=1.2):
                logger.debug("Tool budget exhausted after %s rounds, entering answer phase", _round)
                break
            if len(messages) > MAX_MESSAGE_HISTORY:
                messages = _trim_messages(messages)

            llm_timeout = deadline.llm_timeout(reserve_seconds=1.5, cap_seconds=8.0)
            if llm_timeout is None:
                final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
                break
            data = self._call_llm_with_tools(messages, timeout_seconds=llm_timeout, max_retries=0)
            self._prompt_total_calls += 1
            if data is None:
                answer_timeout = deadline.llm_timeout(reserve_seconds=0.8, cap_seconds=3.0)
                final_answer = (
                    self._generate_final_answer(text, [], chunks, location_status, timeout_seconds=answer_timeout)
                    if answer_timeout is not None
                    else None
                )
                if not final_answer:
                    final_answer = self._format_retrieval_fallback_answer(chunks, text)
                break

            tool_calls = self._extract_tool_calls(data)
            if not tool_calls:
                # LLM 决定直接回答 —— 用流式生成最终答案
                self._prompt_cache_hits += 1
                yield ("status", {"stage": "generation", "message": "正在组织回答..."})
                # 提取已有文本（非流式响应中的 content）
                final_answer = self._extract_text_from_response(data)
                # 如果 LLM 已返回完整文本，直接 yield
                if final_answer:
                    # 按句子分片 yield，模拟流式效果
                    for i in range(0, len(final_answer), 3):
                        chunk = final_answer[i:i+3]
                        yield ("token", chunk)
                break

            if deadline.expired(reserve_seconds=1.2):
                final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
                break

            # 执行工具调用
            yield ("status", {
                "stage": "execution",
                "tools": [tc.get("function", {}).get("name", "") for tc in tool_calls],
            })
            round_results = self._execute_tool_calls(
                tool_calls,
                location_status=getattr(self, '_current_location_status', None),
                behavior_profile=profile_for_request,
                session_id=session_id,
            )
            tool_results.extend(round_results)

            # 注入对话历史
            assistant_msg = self._build_assistant_message(data)
            messages.append(assistant_msg)
            for tc in tool_calls:
                result_text = self._find_tool_result(tc["function"]["name"], round_results)
                result_text = _compress_tool_result(result_text)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": result_text,
                })

        else:
            # 超过最大轮数，流式生成最终回答
            yield ("status", {"stage": "generation", "message": "工具执行完毕，组织回答..."})
            messages = _trim_messages(messages, max_messages=MAX_MESSAGE_HISTORY - 1)
            messages.append({
                "role": "user",
                "content": "请基于以上所有工具返回的结果，给游客一个完整的回答。不要调用更多工具。",
            })
            # 流式生成
            stream_timeout = deadline.llm_timeout(reserve_seconds=0.6, cap_seconds=4.0)
            if stream_timeout is None:
                final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
                for i in range(0, len(final_answer), 3):
                    yield ("token", final_answer[i:i+3])
                self._prompt_total_calls += 1
            else:
                payload: dict[str, Any] = {
                    "model": self.llm.model,
                    "messages": messages,
                    "tools": TOOL_DEFINITIONS,
                    "tool_choice": "auto",
                }
                # B4.1: 传递 reasoning_effort
                effort = self.llm._api_reasoning_effort()
                if effort:
                    payload["reasoning"] = {"effort": effort}
                for token in self.llm._request_stream(payload, timeout_seconds=stream_timeout):
                    final_answer += token
                    yield ("token", token)
                self._prompt_total_calls += 1

        # 5. 更新上下文 + 构建响应
        if tool_results and self._is_bad_fallback_answer(final_answer):
            final_answer = self._format_tool_fallback_answer(tool_results, chunks, text)
        self._update_context(session_id, tool_results, chunks)
        sources = self._build_sources(chunks, tool_results)

        response = self._build_response(
            answer=final_answer or "抱歉，我没能理解你的问题，可以换个方式问我吗？",
            tool_results=tool_results,
            sources=sources,
            session_id=session_id,
            chunks=chunks,
            text=text,
        )
        self._after_ask(response, text, session_id=session_id, cache_allowed=False)
        yield ("done", response)

    def ask_stream(
        self,
        text: str,
        session_id: str,
        tourist_id: str | None = None,
        voice_transcript: str | None = None,
        image_urls: list[str] | None = None,
        location: dict[str, Any] | str | None = None,
        user_emotion: str | None = None,
        search_mode: str = "auto",
        assistant_mode: str = "native",
        behavior_profile: dict[str, Any] | None = None,
    ) -> Any:
        """SSE 流式回答 — 兼容旧 API 签名，委托给 ask_stream_tokens()。"""
        import json as _json

        def _sse_generator():
            for event_type, payload in self.ask_stream_tokens(
                text=text, session_id=session_id, location=location,
                search_mode=search_mode, behavior_profile=behavior_profile,
            ):
                if event_type == "token":
                    yield f"event: token\ndata: {_json.dumps({'text': payload}, ensure_ascii=False)}\n\n"
                elif event_type == "done":
                    yield f"event: done\ndata: {_json.dumps(payload, ensure_ascii=False)}\n\n"
                else:
                    yield f"event: status\ndata: {_json.dumps(payload, ensure_ascii=False)}\n\n"

        return _sse_generator()

    # ── LLM 调用 ──────────────────────────────────────────────



# ═══════════════════════════════════════════════════════════════
# 工厂函数
# ═══════════════════════════════════════════════════════════════

def create_tool_use_agent(
    retriever: ScenicRetriever,
    llm_client: Any,
    registry: ToolRegistry,
    context_store: FileContextStore | None = None,
) -> ToolUseAgent:
    """创建 ToolUseAgent 实例的工厂函数。"""
    return ToolUseAgent(
        retriever=retriever,
        llm_client=llm_client,
        registry=registry,
        context_store=context_store,
    )

