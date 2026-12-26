"""tools.emergency"""
from __future__ import annotations

# ── Shared imports, constants, and base types ──
from ._common import *


class EmergencyTool:
    name = "emergency_tool"

    def run(self, question: str) -> ToolResult:
        # 走失/走丢/找不到人 —— 必须优先于"丢了"(失物)
        if any(term in question for term in ("走失", "走丢", "失联", "找不到孩子", "找不到人", "孩子")):
            message = "请先留在原地并联系景区游客中心或现场工作人员，同时描述走失人员衣着、年龄和最后出现位置。如情况紧急请直接拨打110。"
        elif any(term in question for term in ("受伤", "急救", "晕倒", "中暑")):
            message = "请优先联系现场工作人员；如有人身安全风险，请立即拨打 120。"
        elif any(term in question for term in ("丢了", "遗失", "失物")):
            message = "建议尽快联系景区游客中心或失物招领点登记。"
        else:
            message = "这是应急类问题，建议优先联系景区现场工作人员处理。"
        return ToolResult(self.name, True, message, data={"emergency_guidance": message})

