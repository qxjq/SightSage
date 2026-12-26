from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import TOURIST_PROFILE_PATH


class TouristBehaviorProfileStore:
    def __init__(self, path: str | Path = TOURIST_PROFILE_PATH):
        self.path = Path(path)
        self._data: dict[str, Any] | None = None

    def load(self) -> dict[str, Any]:
        if self._data is not None:
            return self._data
        if not self.path.exists():
            self._data = {"profiles": {}}
            return self._data
        self._data = json.loads(self.path.read_text(encoding="utf-8"))
        return self._data

    def get(self, tourist_id: str | None) -> dict[str, Any] | None:
        if not tourist_id:
            return None
        return self.load().get("profiles", {}).get(tourist_id)


def summarize_behavior_profile(profile: dict[str, Any] | None) -> dict[str, Any]:
    if not profile:
        return {}
    return {
        "tourist_id": profile.get("tourist_id", ""),
        "age_range": profile.get("demographics", {}).get("age_range", ""),
        "gender": profile.get("demographics", {}).get("gender", ""),
        "preferred_types": list(profile.get("preferred_types", [])[:4]),
        "travel_style": list(profile.get("travel_style", [])[:4]),
        "group_type": profile.get("group_type", ""),
        "consumption_level": profile.get("consumption_level", ""),
        "avg_satisfaction": profile.get("avg_satisfaction"),
        "top_attractions": list(profile.get("top_attractions", [])[:3]),
    }
