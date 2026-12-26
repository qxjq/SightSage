#!/usr/bin/env python3
"""
口语化 + 长句 Agent 测试
=========================
模拟真实游客对话风格：啰嗦、口语、带上下文。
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
OUTPUT_FILE = Path(__file__).resolve().parent / "results" / "colloquial_test.json"
tz = timezone(timedelta(hours=8))
BAD_ANSWER_MARKERS = (
    "抱歉，我没能理解",
    "换个方式问",
    "工具执行失败",
    "系统查询时出现了技术故障",
    "未能成功调用",
    "无法获取您附近",
    "工具暂时不可用",
)

POS_TIYIGE = {"location_name": "宁波天一阁", "latitude": 29.8738, "longitude": 121.5358}
POS_GUGONG = {"location_name": "北京故宫", "latitude": 39.9163, "longitude": 116.3972}

# ═══════════════════════════════════════════════════════════
# 35 个口语化 / 长句测试
# ═══════════════════════════════════════════════════════════
CASES = [
    # ── 问候/闲聊 ──
    ("嗨你好呀，我第一次来这边玩，你能给我简单介绍一下你能帮我干啥吗", POS_TIYIGE),
    ("哎你好，我跟朋友一起来的，我们俩都不太熟这里，有啥推荐的吗", POS_TIYIGE),

    # ── 门票/时间 ──
    ("我想问一下天一阁那个门票现在多少钱啊，学生的话有没有优惠", POS_TIYIGE),
    ("你好我想了解一下天一阁大概几点开门几点关门，我怕去晚了进不去", POS_TIYIGE),
    ("天一阁星期一开不开门的，我听说好多博物馆星期一都休息", POS_TIYIGE),

    # ── 历史/知识 ──
    ("我对古建筑特别感兴趣，你能给我详细讲讲天一阁这个楼本身有什么讲究吗，听说它跟风水有关", POS_TIYIGE),
    ("天一阁里面有哪些是必看的，就是那种不去就等于白来的地方，帮我列一下", POS_TIYIGE),
    ("听说天一阁是中国最老的私家藏书楼，它跟别的藏书楼比起来有什么特别的", POS_TIYIGE),

    # ── 推荐 ──
    ("我比较喜欢那种有文化底蕴的地方，不太喜欢纯商业化的景点，宁波这边有没有类似天一阁这种历史感比较强的推荐", POS_TIYIGE),
    ("我们一家三口来的，有个小孩五岁，有没有适合亲子的景点推荐，最好不要太累的那种", POS_TIYIGE),
    ("我想在宁波玩两天，能帮我规划一下吗，一天去历史文化类的，一天去自然风光类的", POS_TIYIGE),

    # ── 附近/周围 — 口语化长句 ──
    ("不好意思我憋不住了，帮我看看这附近哪儿有厕所，最近的就行", POS_TIYIGE),
    ("我们开车来的，这边附近有没有能停车的地方，最好是离天一阁近一点的停车场", POS_TIYIGE),
    ("逛了半天有点累了，这周围有没有那种能坐一坐喝杯咖啡休息一下的地方", POS_TIYIGE),
    ("我妈妈腿不太好走不了太远，附近有没有那种比较近的、不用走很多路的景点", POS_TIYIGE),

    # ── 路线 ──
    ("我从天一阁出来以后想去月湖那边逛逛，走路过去远不远，大概要多久", POS_TIYIGE),
    ("帮我查一下从天一阁到宁波火车站怎么走最方便，我们拖着行李不想走太多路", POS_TIYIGE),
    ("从这边去东钱湖的话坐地铁方便还是打车方便，大概要多长时间", POS_TIYIGE),
    ("我明天要去普陀山，你帮我看看从天一阁这里出发到普陀山那边怎么过去比较快", POS_TIYIGE),

    # ── 天气 ──
    ("今天这天看着不太好啊，你帮我查查会不会下雨，我要不要带伞", POS_TIYIGE),
    ("明天宁波的天气适不适合出去玩，我想带小孩去户外的那种景点", POS_TIYIGE),
    ("这周末宁波天气怎么样，我想挑一天不下雨的出去逛", POS_TIYIGE),

    # ── 故宫组（异地位置测试）──
    ("我现在在故宫这边，刚逛完太和殿，附近哪里有厕所", POS_GUGONG),
    ("故宫太大了逛得好累，这附近有没有能吃午饭的地方，别太贵的", POS_GUGONG),
    ("故宫逛完了接下来去天安门广场怎么走，是不是出神武门就行了", POS_GUGONG),

    # ── 多工具组合 ──
    ("我打算下午去天一阁，你帮我看看下午天气怎么样，顺便告诉我天一阁几点关门，我怕逛一半被赶出来", POS_TIYIGE),
    ("帮我找一下天一阁附近的停车场，然后再帮我看看从停车场走到天一阁大门要多久", POS_TIYIGE),
    ("推荐一个宁波适合拍照的地方，最好是那种人少景美的，顺便看看明天天气好不好", POS_TIYIGE),

    # ── 应急 ──
    ("我手机快没电了然后也找不到出口了怎么办，我好像在天一阁里面迷路了", POS_TIYIGE),
    ("我朋友刚才在景区里面不小心崴了脚，这附近有没有医院或者诊所", POS_TIYIGE),

    # ── 边界/混合 ──
    ("我刚到宁波，对这边完全不了解，你能给我当个导游吗，先告诉我这边有什么必玩的，然后今天天气适不适合出门", POS_TIYIGE),
    ("I'm a foreign tourist and I want to know more about Tianyi Pavilion, can you tell me its history and how to get there", POS_TIYIGE),
    ("那个我想问一下就是天一阁那个地方嘛它到底值不值得去，我朋友说没啥好看的但是我看网上评价还不错，你客观评价一下", POS_TIYIGE),
    ("你好，我在天一阁，想在附近找个厕所，然后去月湖，再找个地方吃饭，最后回天一阁停车场，帮我规划一下顺序", POS_TIYIGE),
    ("请问天一阁的藏书现在还在不在里面，那些古籍还能看到吗，还是说现在只是个空壳子", POS_TIYIGE),
]

# ── 执行 ──
print("=" * 70)
print("口语化+长句 Agent 测试")
print(f"开始: {datetime.now(tz).strftime('%H:%M:%S')}  |  {len(CASES)} 条")
print("=" * 70)

results = []
passed = 0
session_id = f"colloq-{uuid.uuid4().hex[:6]}"


def quality_issue(answer: str) -> str:
    if any(marker in answer for marker in BAD_ANSWER_MARKERS):
        return "low_quality_fallback"
    if len(answer.strip()) < 12:
        return "answer_too_short"
    return ""

for i, (text, loc) in enumerate(CASES):
    payload = {
        "session_id": session_id,
        "text": text,
        "search_mode": "auto",
        "location": loc,
        "location_name": loc.get("location_name", ""),
        "latitude": loc.get("latitude"),
        "longitude": loc.get("longitude"),
    }

    t0 = time.perf_counter()
    try:
        resp = requests.post(CHAT_URL, json=payload, timeout=90)
        body = resp.json() if resp.status_code == 200 else None
        ms = (time.perf_counter() - t0) * 1000
    except Exception as e:
        results.append({"no": i+1, "text": text[:100], "error": str(e)})
        print(f"[{i+1:02d}] ❌ {e}")
        continue

    if body is None:
        results.append({"no": i+1, "text": text[:100], "error": f"HTTP {resp.status_code}"})
        print(f"[{i+1:02d}] ❌ HTTP {resp.status_code}")
        continue

    answer = body.get("answer", "")
    decision = body.get("decision", {})
    loc_status = body.get("location_status", {})
    tools = decision.get("resolved_tools", decision.get("tools", []))
    src = decision.get("decision_source", "")
    q_issue = quality_issue(answer)
    ok = body.get("status") == "ok" and not q_issue
    if ok:
        passed += 1

    # 提取回答中的关键信息
    has_dist = any(w in answer for w in ["米", "公里", "距离", "约", "分钟"])
    has_place = any(w in answer for w in ["天一", "月湖", "故宫", "郎官", "海曙", "东城", "天安门", "神武门"])
    preview = answer[:180].replace("\n", " ")

    results.append({
        "no": i+1,
        "text": text[:120],
        "ok": ok,
        "ms": round(ms, 1),
        "tools": tools,
        "src": src,
        "answer_len": len(answer),
        "answer_preview": preview,
        "quality_issue": q_issue,
        "has_distance": has_dist,
        "has_place_name": has_place,
        "loc_poi": loc_status.get("poi", ""),
        "loc_coord": f"{loc_status.get('lat','?')},{loc_status.get('lng','?')}",
    })

    icon = "✅" if ok else "❌"
    src_short = src.replace("rule_fast_path","快通").replace("llm_function_calling","LLM")
    print(f"[{i+1:02d}] {icon} [{src_short}] {'+'.join(tools) if tools else '无工具'} | {ms:.0f}ms"
          f"{' | ' + q_issue if q_issue else ''} | {preview[:120]}...")

    if i < len(CASES) - 1:
        time.sleep(0.6)

# ── 终报 ──
total = len(CASES)
print(f"\n{'=' * 70}")
print(f"完成: {passed}/{total} ({passed/total*100:.1f}%)")
print(f"快通命中: {sum(1 for r in results if r['src']=='rule_fast_path')}/{total}")
print(f"LLM路由: {sum(1 for r in results if r['src']=='llm_function_calling')}/{total}")
print(f"含距离信息: {sum(1 for r in results if r['has_distance'])}/{total}")
print(f"含具体地名: {sum(1 for r in results if r['has_place_name'])}/{total}")

# 按工具统计
from collections import Counter
tool_counter = Counter()
for r in results:
    for t in r["tools"]:
        tool_counter[t] += 1
print(f"\n工具调用分布:")
for tool, count in tool_counter.most_common():
    print(f"  {tool}: {count}")

OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    json.dump({
        "meta": {"total": total, "passed": passed, "session": session_id,
                 "time": datetime.now(timezone.utc).isoformat()},
        "results": results,
    }, f, ensure_ascii=False, indent=2)
print(f"\n📄 {OUTPUT_FILE}")
print(f"{'=' * 70}")
