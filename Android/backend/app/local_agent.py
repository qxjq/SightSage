from __future__ import annotations

from .agent_runtime import get_agent_service


def get_local_agent_service():
    return get_agent_service()
