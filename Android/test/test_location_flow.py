#!/usr/bin/env python3
"""
测试"附近/周围"类查询的位置传递链路。
验证: 用户说"附近厕所" → location 是否正确传入 → 工具是否正确使用坐标。
"""

from __future__ import annotations

import json, sys, time, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_URL = "http://localhost:8000"
CHAT_URL = f"{BASE_URL}/api/v1/agent/chat"

tz = timezone(timedelta(hours=8))

# 3 组不同位置，验证返回结果中是否用到真实坐标
TEST_CASES = [
    {
        "label": "天一阁-附近厕所",
        "text": "附近有厕所吗",
        "location": {"location_name": "宁波天一阁", "latitude": 29.8738, "longitude": 121.5358},
    },
    {
        "label": "故宫-附近厕所",
        "text": "附近有厕所吗",
        "location": {"location_name": "北京故宫", "latitude": 39.9163, "longitude": 116.3972},
    },
    {
        "label": "天一阁-周围停车场",
        "text": "这周围有停车场吗",
        "location": {"location_name": "宁波天一阁", "latitude": 29.8738, "longitude": 121.5358},
    },
    {
        "label": "天一阁-附近游客中心",
        "text": "附近有没有游客中心",
        "location": {"location_name": "宁波天一阁", "latitude": 29.8738, "longitude": 121.5358},
    },
    {
        "label": "天一阁-附近好吃的",
        "text": "天一阁附近有什么好吃的",
        "location": {"location_name": "宁波天一阁", "latitude": 29.8738, "longitude": 121.5358},
    },
    {
        "label": "故宫-附近景点",
        "text": "故宫周围有什么景点",
        "location": {"location_name": "北京故宫", "latitude": 39.9163, "longitude": 116.3972},
    },
    {
        "label": "天一阁-附近公交站",
        "text": "去最近的公交站怎么走",
        "location": {"location_name": "宁波天一阁", "latitude": 29.8738, "longitude": 121.5358},
    },
    {
        "label": "无位置-附近厕所",
        "text": "附近有厕所吗",
        "location": None,  # 不传位置
    },
]

print("=" * 70)
print("位置传递链路测试")
print(f"时间: {datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 70)

for i, tc in enumerate(TEST_CASES):
    sid = f"loc-test-{uuid.uuid4().hex[:6]}"
    payload: dict = {
        "session_id": sid,
        "text": tc["text"],
        "search_mode": "auto",
    }
    loc = tc["location"]
    if loc:
        payload["location"] = loc
        payload["location_name"] = loc["location_name"]
        payload["latitude"] = loc["latitude"]
        payload["longitude"] = loc["longitude"]

    t0 = time.perf_counter()
    try:
        resp = requests.post(CHAT_URL, json=payload, timeout=60)
        body = resp.json() if resp.status_code == 200 else None
        ms = (time.perf_counter() - t0) * 1000
    except Exception as e:
        body = None
        ms = 0
        print(f"\n[{tc['label']}] ❌ {e}")
        continue

    if body is None:
        print(f"\n[{tc['label']}] ❌ HTTP {resp.status_code}")
        continue

    decision = body.get("decision", {})
    answer = body.get("answer", "")
    location_status = body.get("location_status", {})
    tool_results = body.get("tool_results", [])
    route_plan = body.get("route_plan")
    facility_plan = body.get("facility_plan")

    # 提取关键证据
    tools_used = decision.get("resolved_tools", decision.get("tools", []))
    decision_source = decision.get("decision_source", "")

    # 检查位置状态
    loc_poi = location_status.get("poi", "")
    loc_display = location_status.get("display_name", "")
    loc_coord = f"{location_status.get('lat', '?')},{location_status.get('lng', '?')}"

    # 从回答中搜索坐标/距离关键词
    has_distance = any(kw in answer for kw in ["米", "公里", "km", "m", "距离", "远"])
    has_specific_name = any(kw in answer for kw in ["郎官", "天一", "月湖", "故宫", "东华", "午门", "海曙", "东城"])

    # 从 tool_results 检查底层数据
    tool_data_summary = []
    for tr in tool_results:
        td = tr.get("data", tr)
        if isinstance(td, dict):
            # 找坐标或距离信息
            route = td.get("route", {})
            if isinstance(route, dict):
                dist = route.get("distance_meters") or route.get("distance")
                dest = route.get("destination", "")
                if dist or dest:
                    tool_data_summary.append(f"route(dist={dist}, dest={dest})")
            results = td.get("results", [])
            if isinstance(results, list) and results:
                tool_data_summary.append(f"results({len(results)}条)")
            summary = td.get("summary", "")
            if summary:
                tool_data_summary.append(f"summary={str(summary)[:80]}")

    print(f"\n{'─' * 60}")
    print(f"[{tc['label']}]")
    print(f"  tools: {tools_used}  src: {decision_source}  {ms:.0f}ms")
    print(f"  location_status: poi={loc_poi} coord={loc_coord}")
    print(f"  answer: {answer[:200]}")
    print(f"  has_distance: {has_distance}  has_specific_name: {has_specific_name}")
    if tool_data_summary:
        print(f"  tool_data: {' | '.join(tool_data_summary[:3])}")

    if i < len(TEST_CASES) - 1:
        time.sleep(0.8)

print(f"\n{'=' * 70}")
print("测试完成")
