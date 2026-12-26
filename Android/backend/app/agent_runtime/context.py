from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import MAX_RECENT_TURNS, MAX_SUMMARY_CHARS, MAX_TURN_TEXT_CHARS, SESSION_CONTEXT_DIR
from .profiles import summarize_behavior_profile


INTEREST_KEYWORDS = {
    "历史文化": ["历史", "文化", "古镇", "博物馆", "人文", "文物", "园林"],
    "自然风光": ["自然", "风景", "公园", "森林", "湿地", "湖", "花海"],
    "亲子游": ["孩子", "小孩", "亲子", "带娃", "儿童", "家庭"],
    "拍照打卡": ["拍照", "打卡", "出片", "夜景", "观景", "地标"],
    "轻松休闲": ["不累", "轻松", "少走路", "休闲", "慢慢逛"],
    "科技科普": ["科技", "科普", "航海", "展馆", "学习"],
}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _safe_session_id(session_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", session_id or "default")


def _merge_unique(existing: list[str], new_values: list[str]) -> list[str]:
    result = list(existing or [])
    for value in new_values:
        if value and value not in result:
            result.append(value)
    return result


def _clip_text(text: str, limit: int = MAX_TURN_TEXT_CHARS) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(clean) <= limit:
        return clean
    return clean[: max(limit - 3, 0)].rstrip() + "..."


def _turn_summary(turn: dict[str, Any]) -> str:
    user = _clip_text(str(turn.get("user") or ""), 160)
    assistant = _clip_text(str(turn.get("assistant") or ""), 220)
    if user and assistant:
        return f"用户问：{user}；助手答：{assistant}"
    if user:
        return f"用户问：{user}"
    if assistant:
        return f"助手答：{assistant}"
    return ""


def _merge_summary(prior_summary: str, overflow_turns: list[dict[str, Any]], limit: int = MAX_SUMMARY_CHARS) -> str:
    pieces = [_clip_text(prior_summary, limit)] if str(prior_summary or "").strip() else []
    pieces.extend(item for item in (_turn_summary(turn) for turn in overflow_turns) if item)
    merged = "；".join(pieces)
    if len(merged) <= limit:
        return merged
    return merged[-limit:].lstrip("；")


class FileContextStore:
    def __init__(self, storage_dir: str | Path = SESSION_CONTEXT_DIR, max_recent_turns: int = MAX_RECENT_TURNS):
        self.storage_dir = Path(storage_dir)
        self.max_recent_turns = max_recent_turns
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> Path:
        return self.storage_dir / f"{_safe_session_id(session_id)}.json"

    def default_context(self, session_id: str) -> dict[str, Any]:
        return {
            "session_id": session_id,
            "summary": "",
            "preferences": {
                "interests": [],
                "budget_level": "",
                "time_budget_hours": None,
                "group_size": None,
            },
            "user_profile": {
                "group_type": "",
                "travel_style": [],
                "mobility": "",
                "photo_preference": [],
            },
            "behavior_profile": {},
            "current_focus": {
                "attraction_name": "",
                "attraction_type": "",
                "intent": "",
            },
            "recent_turns": [],
            "updated_at": _now(),
        }

    def load(self, session_id: str) -> dict[str, Any]:
        path = self._path(session_id)
        if not path.exists():
            return self.default_context(session_id)
        context = json.loads(path.read_text(encoding="utf-8"))
        context.setdefault("session_id", session_id)
        context.setdefault("preferences", {})
        context.setdefault("user_profile", {})
        context.setdefault("behavior_profile", {})
        context.setdefault("current_focus", {})
        context.setdefault("recent_turns", [])
        return context

    def save(self, context: dict[str, Any]) -> None:
        context["updated_at"] = _now()
        self._path(context["session_id"]).write_text(
            json.dumps(context, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def update_from_user_text(
        self,
        session_id: str,
        user_text: str,
        attraction_names: list[str] | None = None,
    ) -> dict[str, Any]:
        context = self.load(session_id)
        preferences = context["preferences"]
        user_profile = context["user_profile"]

        interests = [
            label for label, keywords in INTEREST_KEYWORDS.items() if any(keyword in user_text for keyword in keywords)
        ]
        preferences["interests"] = _merge_unique(preferences.get("interests", []), interests)

        if any(word in user_text for word in ["便宜", "省钱", "免费", "预算低"]):
            preferences["budget_level"] = "低"
        elif any(word in user_text for word in ["高端", "贵一点", "体验好", "不差钱"]):
            preferences["budget_level"] = "高"
        elif any(word in user_text for word in ["预算", "性价比", "适中"]):
            preferences["budget_level"] = "中"

        hours_match = re.search(r"(\d+(?:\.\d+)?)\s*(小时|h|H)", user_text)
        if hours_match:
            preferences["time_budget_hours"] = float(hours_match.group(1))

        group_match = re.search(r"(\d+)\s*(个人|人)", user_text)
        if group_match:
            preferences["group_size"] = int(group_match.group(1))

        if any(word in user_text for word in ["亲子", "孩子", "小孩", "带娃"]):
            user_profile["group_type"] = "亲子"
        elif any(word in user_text for word in ["情侣", "对象"]):
            user_profile["group_type"] = "情侣"
        elif any(word in user_text for word in ["朋友", "同学", "同事"]):
            user_profile["group_type"] = "朋友同行"
        elif any(word in user_text for word in ["一个人", "独自"]):
            user_profile["group_type"] = "独自出行"

        if any(word in user_text for word in ["不累", "轻松", "少走路", "老人", "腿脚"]):
            user_profile["mobility"] = "低步行强度"
        elif any(word in user_text for word in ["徒步", "多走走", "爬山"]):
            user_profile["mobility"] = "高步行强度"

        photo_tags = []
        if "夜景" in user_text:
            photo_tags.append("夜景")
        if any(word in user_text for word in ["观景", "地标", "城市"]):
            photo_tags.append("城市地标")
        if any(word in user_text for word in ["园林", "古风", "汉服"]):
            photo_tags.append("古风园林")
        if any(word in user_text for word in ["湖", "森林", "花海", "自然"]):
            photo_tags.append("自然风光")
        user_profile["photo_preference"] = _merge_unique(user_profile.get("photo_preference", []), photo_tags)

        if any(word in user_text for word in ["拍照", "打卡", "出片"]):
            user_profile["travel_style"] = _merge_unique(user_profile.get("travel_style", []), ["拍照打卡"])
        if any(word in user_text for word in ["历史", "文化", "博物馆", "讲解"]):
            user_profile["travel_style"] = _merge_unique(user_profile.get("travel_style", []), ["文化深度"])
        if any(word in user_text for word in ["慢慢逛", "休闲", "轻松"]):
            user_profile["travel_style"] = _merge_unique(user_profile.get("travel_style", []), ["轻松休闲"])

        if attraction_names:
            for name in attraction_names:
                if name and name in user_text:
                    context["current_focus"]["attraction_name"] = name
                    break

        self.save(context)
        return context

    def apply_behavior_profile(self, session_id: str, profile: dict[str, Any] | None) -> dict[str, Any]:
        context = self.load(session_id)
        context["behavior_profile"] = summarize_behavior_profile(profile)
        self.save(context)
        return context

    def clear_behavior_profile(self, session_id: str) -> dict[str, Any]:
        context = self.load(session_id)
        context["behavior_profile"] = {}
        self.save(context)
        return context

    def update_focus(self, session_id: str, attraction_name: str = "", attraction_type: str = "", intent: str = "") -> dict[str, Any]:
        context = self.load(session_id)
        if attraction_name:
            context["current_focus"]["attraction_name"] = attraction_name
        if attraction_type:
            context["current_focus"]["attraction_type"] = attraction_type
        if intent:
            context["current_focus"]["intent"] = intent
        self.save(context)
        return context

    def clear_focus(self, session_id: str) -> dict[str, Any]:
        context = self.load(session_id)
        context["current_focus"] = {"attraction_name": "", "attraction_type": "", "intent": ""}
        self.save(context)
        return context

    def add_turn(self, session_id: str, user_text: str, assistant_text: str) -> dict[str, Any]:
        context = self.load(session_id)
        context["recent_turns"].append({
            "user": _clip_text(user_text),
            "assistant": _clip_text(assistant_text),
            "time": _now(),
        })
        if len(context["recent_turns"]) > self.max_recent_turns:
            overflow = context["recent_turns"][:-self.max_recent_turns]
            prior_summary = context.get("summary", "").strip()
            context["summary"] = _merge_summary(prior_summary, overflow)
            context["recent_turns"] = context["recent_turns"][-self.max_recent_turns :]
        self.save(context)
        return context
