#!/usr/bin/env python3
"""
SightSage Agent 功能测试套件
=============================
覆盖全部 13 个工具 + 快速通道 + 多工具协同 + 边界用例。
调用 POST /api/v1/agent/chat 并记录完整对话结果到 JSON。
"""

from __future__ import annotations

import json
import sys
import time
import uuid

# Windows GBK 兼容：强制 stdout 使用 UTF-8
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

import requests

# ── 配置 ──────────────────────────────────────────────────
BASE_URL = "http://localhost:8000"
CHAT_URL = f"{BASE_URL}/api/v1/agent/chat"
STATUS_URL = f"{BASE_URL}/api/v1/agent/status"
OUTPUT_DIR = Path(__file__).resolve().parent / "results"
REQUEST_TIMEOUT = 60  # 秒
BETWEEN_CALLS = 1.2   # 请求间隔，避免打爆
BAD_ANSWER_MARKERS = (
    "抱歉，我没能理解",
    "换个方式问",
    "工具执行失败",
    "系统查询时出现了技术故障",
    "未能成功调用",
    "无法获取您附近",
    "工具暂时不可用",
)

# 模拟位置: 宁波天一阁附近
DEFAULT_LOCATION = {
    "location_name": "宁波天一阁",
    "latitude": 29.8738,
    "longitude": 121.5358,
}

# 北京故宫
BEIJING_LOCATION = {
    "location_name": "北京故宫",
    "latitude": 39.9163,
    "longitude": 116.3972,
}

# ── 测试用例定义 ──────────────────────────────────────────

@dataclass
class TestCase:
    id: str
    category: str
    target_tool: str
    text: str
    location: dict | None = None
    search_mode: str = "auto"
    note: str = ""


def build_test_cases() -> list[TestCase]:
    """构建 35 个测试用例，覆盖 13 个工具 + 快速通道 + 边界。"""
    cases: list[TestCase] = []

    # ════════════════════════════════════════════════════════
    # 1. GreetingTool — 问候/快捷 (快速通道覆盖)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T01", "greeting", "greeting_tool", "你好", DEFAULT_LOCATION, note="短问候，走快速通道"))
    cases.append(TestCase("T02", "greeting", "greeting_tool", "嗨，你能帮我什么", DEFAULT_LOCATION, note="稍长问候，可能有建议"))

    # ════════════════════════════════════════════════════════
    # 2. ProfileTool — 偏好查询 (快速通道)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T03", "profile", "profile_tool", "我的偏好是什么", DEFAULT_LOCATION, note="查询游客画像偏好"))
    cases.append(TestCase("T04", "profile", "profile_tool", "我喜欢什么类型的景点", DEFAULT_LOCATION, note="偏好类型查询"))

    # ════════════════════════════════════════════════════════
    # 3. ScenicQaTool — 景点知识库问答 (RAG)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T05", "rag", "scenic_qa_tool", "天一阁的历史是什么", DEFAULT_LOCATION, note="景点历史知识，走检索"))
    cases.append(TestCase("T06", "rag", "scenic_qa_tool", "天一阁门票多少钱", DEFAULT_LOCATION, note="门票查询，可能触发高德Place"))
    cases.append(TestCase("T07", "rag", "scenic_qa_tool", "天一阁开放时间是几点", DEFAULT_LOCATION, note="开放时间查询"))
    cases.append(TestCase("T08", "rag", "scenic_qa_tool", "天一阁有什么值得看的", DEFAULT_LOCATION, note="景点亮点推荐"))

    # ════════════════════════════════════════════════════════
    # 4. RecommendTool — 景点推荐
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T09", "rag", "recommend_tool", "推荐宁波值得去的景点", DEFAULT_LOCATION, note="区域推荐"))
    cases.append(TestCase("T10", "rag", "recommend_tool", "我喜欢自然风光，有什么推荐", DEFAULT_LOCATION, note="按偏好推荐自然风光"))
    cases.append(TestCase("T11", "rag", "recommend_tool", "推荐三个宁波博物馆", DEFAULT_LOCATION, note="数量指定+类型推荐"))

    # ════════════════════════════════════════════════════════
    # 5. ScenicPlaceResolverTool — 地点解析
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T12", "geospatial", "scenic_place_resolver_tool", "我在天一阁里面，附近有什么", DEFAULT_LOCATION, note="地点感知+附近"))
    cases.append(TestCase("T13", "geospatial", "scenic_place_resolver_tool", "故宫在哪", BEIJING_LOCATION, note="异地景点位置查询"))

    # ════════════════════════════════════════════════════════
    # 6. FacilityPoiTool — 设施搜索 (快速通道)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T14", "search", "facility_poi_tool", "附近有厕所吗", DEFAULT_LOCATION, note="厕所搜索，快速通道"))
    cases.append(TestCase("T15", "search", "facility_poi_tool", "这边哪里可以停车", DEFAULT_LOCATION, note="停车场搜索"))
    cases.append(TestCase("T16", "search", "facility_poi_tool", "附近有没有游客中心", DEFAULT_LOCATION, note="游客中心搜索"))

    # ════════════════════════════════════════════════════════
    # 7. NearbySearchTool — 附近搜索
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T17", "search", "nearby_search_tool", "天一阁周围有什么好吃的", DEFAULT_LOCATION, note="附近餐饮搜索"))
    cases.append(TestCase("T18", "search", "nearby_search_tool", "附近两公里内有什么景点", DEFAULT_LOCATION, note="附近景点搜索"))
    cases.append(TestCase("T19", "search", "nearby_search_tool", "这里离月湖公园多远", DEFAULT_LOCATION, note="距离查询"))

    # ════════════════════════════════════════════════════════
    # 8. OpenWebSearchTool — 联网搜索 (fallback)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T20", "search", "open_web_search_tool", "最近宁波有什么新的旅游政策", DEFAULT_LOCATION, note="联网搜索时效信息"))
    cases.append(TestCase("T21", "search", "open_web_search_tool", "2025年宁波游客数量统计", DEFAULT_LOCATION, note="统计数据联网搜索"))

    # ════════════════════════════════════════════════════════
    # 9. RouteTool — 路线规划
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T22", "route", "route_tool", "从天一阁到月湖公园怎么走", DEFAULT_LOCATION, note="两点路线规划"))
    cases.append(TestCase("T23", "route", "route_tool", "帮我规划从天一阁去东钱湖的路线", DEFAULT_LOCATION, note="远距离路线"))
    cases.append(TestCase("T24", "route", "route_tool", "去最近的公交站怎么走", DEFAULT_LOCATION, note="设施到公交站路线"))

    # ════════════════════════════════════════════════════════
    # 10. RoutePersonalizeTool — 路线个性化 (内部工具)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T25", "route", "route_personalize_tool", "哪条路线风景最好", DEFAULT_LOCATION, note="偏好排序路线"))

    # ════════════════════════════════════════════════════════
    # 11. TrafficTool — 交通路况
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T26", "route", "traffic_tool", "现在天一阁附近堵车吗", DEFAULT_LOCATION, note="实时路况"))
    cases.append(TestCase("T27", "route", "traffic_tool", "从天一阁到宁波站的路况怎么样", DEFAULT_LOCATION, note="路线交通"))

    # ════════════════════════════════════════════════════════
    # 12. WeatherTool — 天气 (快速通道)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T28", "weather", "weather_tool", "今天天气怎么样", DEFAULT_LOCATION, note="今日天气，快速通道"))
    cases.append(TestCase("T29", "weather", "weather_tool", "明天会下雨吗", DEFAULT_LOCATION, note="未来天气"))
    cases.append(TestCase("T30", "weather", "weather_tool", "北京这周天气如何", BEIJING_LOCATION, note="异地天气"))

    # ════════════════════════════════════════════════════════
    # 13. EmergencyTool — 应急 (快速通道)
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T31", "safety", "emergency_tool", "我迷路了怎么办", DEFAULT_LOCATION, note="迷路应急"))
    cases.append(TestCase("T32", "safety", "emergency_tool", "有人受伤了需要帮助", DEFAULT_LOCATION, note="受伤应急"))

    # ════════════════════════════════════════════════════════
    # 14. 多工具协同 — 复杂查询
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T33", "multi-tool", "multi", "推荐宁波好玩的自然景点，顺便告诉我今天天气适不适合出门", DEFAULT_LOCATION, note="推荐+天气双工具"))
    cases.append(TestCase("T34", "multi-tool", "multi", "帮我找天一阁附近的厕所，然后告诉我怎么从大门走过去", DEFAULT_LOCATION, note="设施+路线串联"))
    cases.append(TestCase("T35", "multi-tool", "multi", "天一阁周边有什么停车场，明天天气怎么样", DEFAULT_LOCATION, note="设施+天气"))

    # ════════════════════════════════════════════════════════
    # 15. 边界用例
    # ════════════════════════════════════════════════════════
    cases.append(TestCase("T36", "edge", "unknown", "", DEFAULT_LOCATION, note="空查询边界"))
    cases.append(TestCase("T37", "edge", "unknown", "？？？", DEFAULT_LOCATION, note="无意义输入"))
    cases.append(TestCase("T38", "edge", "unknown", "Tell me about Tianyi Pavilion in English", DEFAULT_LOCATION, note="英文查询"))
    cases.append(TestCase("T39", "edge", "unknown", "天一" + "阁" * 500, DEFAULT_LOCATION, note="超长查询"))
    cases.append(TestCase("T40", "edge", "unknown", "你好，我想了解一下这边的历史文化，然后看看附近有什么好玩的，最后再帮我推荐一下路线", DEFAULT_LOCATION, note="层次化复合查询"))

    return cases


# ── 测试执行器 ────────────────────────────────────────────

def check_backend() -> dict | None:
    """检查后端状态，返回状态字典或 None。"""
    try:
        resp = requests.get(STATUS_URL, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def run_one_test(tc: TestCase, session_id: str) -> dict[str, Any]:
    """执行单个测试并返回完整记录。"""
    payload: dict[str, Any] = {
        "session_id": session_id,
        "text": tc.text,
        "search_mode": tc.search_mode,
    }
    loc = tc.location or DEFAULT_LOCATION
    if loc:
        payload["location"] = loc
        payload["location_name"] = loc.get("location_name", "")
        payload["latitude"] = loc.get("latitude")
        payload["longitude"] = loc.get("longitude")

    start = time.perf_counter()
    try:
        resp = requests.post(CHAT_URL, json=payload, timeout=REQUEST_TIMEOUT)
        elapsed_ms = (time.perf_counter() - start) * 1000
        http_status = resp.status_code
        if resp.status_code == 200:
            body = resp.json()
            error = None
        else:
            body = None
            error = f"HTTP {resp.status_code}: {resp.text[:500]}"
    except requests.Timeout:
        elapsed_ms = (time.perf_counter() - start) * 1000
        http_status = None
        body = None
        error = f"Timeout after {REQUEST_TIMEOUT}s"
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        http_status = None
        body = None
        error = f"{type(exc).__name__}: {exc}"

    return {
        "test_id": tc.id,
        "category": tc.category,
        "target_tool": tc.target_tool,
        "note": tc.note,
        "input_text": tc.text,
        "location_name": (tc.location or DEFAULT_LOCATION).get("location_name", ""),
        "session_id": session_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "elapsed_ms": round(elapsed_ms, 1),
        "http_status": http_status,
        "error": error,
        "response": body,
        # 提取摘要（不读完整 response 也能快速扫）
        "summary": _extract_summary(body, error),
    }


def _extract_summary(body: dict | None, error: str | None) -> dict:
    """从响应中提取摘要字段。"""
    if error:
        return {"ok": False, "answer_preview": error[:200], "intent": "ERROR", "tools_used": [], "answer_length": 0}
    if body is None:
        return {"ok": False, "answer_preview": "No body", "intent": "ERROR", "tools_used": [], "answer_length": 0}

    answer = body.get("answer", "")
    decision = body.get("decision", {})
    return {
        "ok": body.get("status") == "ok",
        "status": body.get("status", "unknown"),
        "answer_preview": answer[:300] if answer else "(empty)",
        "answer_length": len(answer),
        "intent": decision.get("intent", ""),
        "tools_used": decision.get("resolved_tools", decision.get("tools", [])),
        "decision_source": decision.get("decision_source", ""),
        "sources_count": len(body.get("sources", [])),
        "tool_results_count": len(body.get("tool_results", [])),
        "assistant_mode": body.get("assistant_mode", ""),
    }


def _quality_issue(record: dict[str, Any]) -> str:
    """返回低质量原因；空字符串表示通过质量检查。"""
    if record.get("target_tool") == "unknown":
        return ""
    summary = record.get("summary") or {}
    answer = str(summary.get("answer_preview") or "")
    if any(marker in answer for marker in BAD_ANSWER_MARKERS):
        return "low_quality_fallback"
    if int(summary.get("answer_length") or 0) < 12:
        return "answer_too_short"
    return ""


# ── 主流程 ────────────────────────────────────────────────

def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tz = timezone(timedelta(hours=8))  # CST

    print("=" * 70)
    print("SightSage Agent 功能测试套件")
    print(f"后端: {BASE_URL}")
    print(f"开始时间: {datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # 0. 健康检查
    print("\n[0] 健康检查...")
    status = check_backend()
    if status is None:
        print("❌ 后端不可达，请先启动 backend: cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000")
        return
    print(f"✅ LLM: {status.get('llm_status', '?')} | "
          f"Amap: {status.get('amap_mcp_status', '?')} | "
          f"Tools: {len(status.get('available_tools', []))}")

    # 1. 构建测试用例
    cases = build_test_cases()
    print(f"\n[1] 测试用例: {len(cases)} 个")

    # 2. 执行
    results: list[dict] = []
    session_id = f"test-{uuid.uuid4().hex[:8]}"
    passed = 0
    failed = 0

    for i, tc in enumerate(cases):
        print(f"\n[{tc.id}] {tc.category}/{tc.target_tool} — {tc.text[:60]}...", end=" ", flush=True)
        record = run_one_test(tc, session_id)
        results.append(record)

        if tc.text.strip() == "" and record.get("http_status") == 422:
            print("✅ expected HTTP 422 for empty input")
            record["expected_error"] = True
            passed += 1
        elif record["error"]:
            print(f"❌ {record['error'][:80]}")
            failed += 1
        else:
            s = record["summary"]
            status_icon = "✅" if s["ok"] else "⚠️"
            tools_str = "+".join(s["tools_used"]) if s["tools_used"] else "fast-path"
            quality_issue = _quality_issue(record)
            if quality_issue:
                status_icon = "❌"
            print(f"{status_icon} [{s['intent'] or 'greeting'}] {tools_str} | "
                  f"{s['answer_length']}chars | {record['elapsed_ms']:.0f}ms"
                  f"{' | ' + quality_issue if quality_issue else ''}")
            if s["ok"] and not quality_issue:
                passed += 1
            else:
                failed += 1

        if i < len(cases) - 1:
            time.sleep(BETWEEN_CALLS)

    # 3. 保存结果
    run_id = datetime.now(tz).strftime("%Y%m%d_%H%M%S")
    results_path = OUTPUT_DIR / f"test_run_{run_id}.json"
    summary_path = OUTPUT_DIR / f"test_summary_{run_id}.json"

    # 完整结果
    full_output = {
        "meta": {
            "run_id": run_id,
            "base_url": BASE_URL,
            "backend_status": status,
            "session_id": session_id,
            "total": len(cases),
            "passed": passed,
            "failed": failed,
            "started_at": results[0]["timestamp"] if results else "",
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": results,
    }
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(full_output, f, ensure_ascii=False, indent=2)
    print(f"\n📄 完整结果: {results_path} ({results_path.stat().st_size / 1024:.1f} KB)")

    # 摘要
    summaries = []
    for r in results:
        summaries.append({
            "test_id": r["test_id"],
            "category": r["category"],
            "target_tool": r["target_tool"],
            "note": r["note"],
            "input_text": r["input_text"][:100],
            "elapsed_ms": r["elapsed_ms"],
            "error": r["error"],
            "expected_error": r.get("expected_error", False),
            "quality_issue": _quality_issue(r),
            **r["summary"],
        })
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summaries, f, ensure_ascii=False, indent=2)
    print(f"📊 测试摘要: {summary_path}")

    # 4. 终报
    print(f"\n{'=' * 70}")
    print(f"测试完成: {passed} 通过 / {failed} 失败 / {len(cases)} 总计")
    print(f"通过率: {passed / len(cases) * 100:.1f}%")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
