from __future__ import annotations

from typing import Any

from .llm_contracts import MAX_MESSAGE_HISTORY, MAX_TOOL_RESULT_CHARS


class AgentStatusMixin:
    def prompt_cache_stats(self) -> dict[str, Any]:
        """返回 prompt cache 统计信息。"""
        total = self._prompt_total_calls
        return {
            "total_calls": total,
            "estimated_hits": self._prompt_cache_hits,
            "hit_rate": f"{self._prompt_cache_hits / total:.1%}" if total > 0 else "0.0%",
            "system_template_cached": True,
            "system_prompt_enriched": True,
            "tool_definitions_cached": True,
            "reasoning_effort": self.llm._api_reasoning_effort() or "disabled",
            "max_message_history": MAX_MESSAGE_HISTORY,
            "max_tool_result_chars": MAX_TOOL_RESULT_CHARS,
        }

    def get_status(self) -> dict[str, Any]:
        """返回 agent 健康状态与各组件诊断信息。"""
        from .api_cache import get_api_cache

        llm = self.llm.status_payload()
        answer_llm = self.answer_llm.status_payload() if self.answer_llm is not self.llm else llm
        # 从 registry 获取高德客户端状态
        nearby_tool = self.registry.get("nearby_search_tool")
        facility_tool = self.registry.get("facility_poi_tool")

        mcp_client = getattr(nearby_tool, "amap_service_client", None)
        place_client = getattr(nearby_tool, "place_client", None)
        ai_map_client = getattr(facility_tool, "ai_map_client", None)
        mcp_payload = mcp_client.status_payload() if mcp_client else {"enabled": False, "active": False, "mode": "unknown"}
        place_payload = place_client.status_payload() if place_client else {"enabled": False, "active": False, "mode": "unknown"}
        ai_map_payload = ai_map_client.status_payload() if ai_map_client else {"enabled": False, "active": False, "mode": "unknown"}

        place_enabled = bool(place_payload.get("enabled"))
        place_status = "disabled"
        if place_enabled:
            last_status = place_payload.get("last_status")
            place_status = "enabled" if str(last_status or "1") == "1" else "error"

        return {
            "llm_status": llm.get("status") or "disabled",
            "llm_model": llm.get("model") or "",
            "answer_llm_status": answer_llm.get("status") or "disabled",
            "answer_llm_model": answer_llm.get("model") or "",
            "amap_mcp_status": "active" if mcp_payload.get("active") else "configured" if mcp_payload.get("enabled") else "disabled",
            "amap_ai_map_status": "active" if ai_map_payload.get("active") else "configured" if ai_map_payload.get("enabled") else "disabled",
            "amap_place_status": place_status,
            "llm": llm,
            "answer_llm": answer_llm,
            "amap_mcp": mcp_payload,
            "amap_ai_map": ai_map_payload,
            "amap_place": place_payload,
            "available_tools": self.registry.available_tools(),
            "core_modules": self._core_module_catalog(),
            "cache": self.query_cache.stats() if self.query_cache else {"entries": 0, "hits": 0, "misses": 0},
            "prompt_cache": self.prompt_cache_stats(),
            "api_cache": get_api_cache().stats(),
        }

    def _core_module_catalog(self) -> dict[str, dict[str, Any]]:
        kg_stats = {"enabled": False}
        if hasattr(self.retriever, '_get_kg') and self.retriever._get_kg():
            kg_stats = self.retriever._get_kg().stats()
        retriever_status = (
            self.retriever.retrieval_status()
            if hasattr(self.retriever, "retrieval_status")
            else {"enabled": True, "two_stage": False}
        )
        return {
            "native_agent": {"enabled": True, "component": "ToolUseAgent", "architecture": "OpenAI Function Calling"},
            "retriever": {"enabled": True, "component": "ScenicRetriever", **retriever_status},
            "query_cache": self.query_cache.stats() if self.query_cache else {"entries": 0},
            "knowledge_graph": kg_stats,
            "precomputer": self.query_precomputer.stats() if self.query_precomputer else {"enabled": False},
            "feedback": self.feedback_tracker.stats() if self.feedback_tracker else {"enabled": False},
        }
