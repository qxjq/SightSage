"""tools.conversation"""
from __future__ import annotations

# ── Shared imports, constants, and base types ──
from ._common import *


class GreetingTool:
    name = "greeting_tool"

    def run(self, question: str) -> ToolResult:
        clean = str(question or "").strip()
        suggestions = [
            "附近有什么适合拍照的景点？",
            "从我这里去最近的游客中心怎么走？",
            "今天天气适合游玩吗？",
        ]
        if any(term in clean for term in ("谢谢", "辛苦")):
            message = "不客气。你还可以继续问我景点介绍、附近服务、路线规划或天气信息。"
        elif any(term in clean for term in ("你是谁", "你是干什么的", "你是做什么的")):
            message = "我是 SightSage 导游助手，可以结合本地知识、高德地图和联网结果，帮你回答景点、路线、附近服务和天气问题。"
        elif any(term in clean for term in ("你会什么", "能做什么")):
            message = "我可以帮你介绍景点、找附近服务、规划路线、看天气，也能按你的问题做联网搜索和综合回答。"
        else:
            message = "你好，我是 SightSage 导游助手。我可以结合本地知识、高德地图和联网结果，帮你问景点、找附近服务、规划路线和看天气。"
        return ToolResult(
            self.name,
            True,
            message,
            data={
                "assistant_mode": "greeting",
                "suggestions": suggestions,
            },
        )


class ProfileTool:
    name = "profile_tool"

    def run(self, profile: dict[str, Any] | None = None, context: dict[str, Any] | None = None) -> ToolResult:
        """Display authenticated behavior profile when present, otherwise session preferences."""
        lines: list[str] = []
        ctx = context or {}
        prefs = ctx.get("preferences", {})
        user_profile = ctx.get("user_profile", {})
        behavior_profile = profile or ctx.get("behavior_profile") or {}

        if behavior_profile:
            nickname = str(behavior_profile.get("nickname") or "").strip()
            if nickname:
                lines.append(f"登录画像：{nickname}。")
            demographics = behavior_profile.get("demographics") or {}
            age_range = str(demographics.get("age_range") or behavior_profile.get("age_range") or "").strip()
            gender = str(demographics.get("gender") or behavior_profile.get("gender") or "").strip()
            demo_parts = [part for part in (age_range, gender) if part]
            if demo_parts:
                lines.append("基础特征：" + "、".join(demo_parts) + "。")
            preferred_types = list(behavior_profile.get("preferred_types") or [])
            if preferred_types:
                lines.append("历史偏好类型：" + "、".join(preferred_types[:4]) + "。")
            travel_style_from_profile = list(behavior_profile.get("travel_style") or [])
            if travel_style_from_profile:
                lines.append("历史出游风格：" + "、".join(travel_style_from_profile[:4]) + "。")
            group_from_profile = str(behavior_profile.get("group_type") or "").strip()
            if group_from_profile:
                lines.append(f"常见出游方式：{group_from_profile}。")
            consumption = str(behavior_profile.get("consumption_level") or "").strip()
            if consumption:
                lines.append(f"消费倾向：{consumption}。")

        interests = list(prefs.get("interests") or [])
        if interests:
            lines.append("根据聊天推测的兴趣偏好：" + "、".join(interests[:5]) + "。")

        group_type = str(user_profile.get("group_type") or "")
        if group_type:
            lines.append(f"出游群体：{group_type}。")

        travel_style = list(user_profile.get("travel_style") or [])
        if travel_style:
            lines.append("旅行风格：" + "、".join(travel_style[:3]) + "。")

        mobility = str(user_profile.get("mobility") or "")
        if mobility:
            lines.append(f"体力偏好：{mobility}。")

        photo = list(user_profile.get("photo_preference") or [])
        if photo:
            lines.append("拍照偏好：" + "、".join(photo[:3]) + "。")

        budget = str(prefs.get("budget_level") or "")
        if budget:
            lines.append(f"预算水平：{budget}。")

        group_size = prefs.get("group_size")
        if group_size:
            lines.append(f"同行人数：约{group_size}人。")

        time_budget = prefs.get("time_budget_hours")
        if time_budget:
            lines.append(f"可用时间：约{time_budget}小时。")

        if not lines:
            return ToolResult(
                self.name, False,
                "暂时还没有从聊天中获取到足够的偏好信息。多和我聊聊你想去哪玩、喜欢什么类型吧！",
            )

        lines.insert(0, "我当前了解到这些偏好信息：")
        return ToolResult(self.name, True, "\n".join(lines), data={"profile": behavior_profile or ctx})



