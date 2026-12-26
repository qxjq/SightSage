from __future__ import annotations

from functools import lru_cache
from typing import Any

from .local_agent import get_local_agent_service


@lru_cache(maxsize=1)
def get_tourist_agent() -> Any:
    return get_local_agent_service()


def build_agent_location_payload(
    location_name: str | None,
    latitude: float | None,
    longitude: float | None,
    location: dict[str, Any] | None = None,
) -> dict[str, Any] | str | None:
    if location:
        payload = dict(location)
        if latitude is not None and longitude is not None:
            payload.setdefault("lat", latitude)
            payload.setdefault("lng", longitude)
        clean_name = (location_name or "").strip()
        if clean_name and not payload.get("name"):
            payload["name"] = clean_name
        payload.setdefault("coord_type", "gcj02")
        payload.setdefault("source", "sightsage_app")
        return payload
    if latitude is not None and longitude is not None:
        payload = {
            "lat": latitude,
            "lng": longitude,
            "coord_type": "gcj02",
            "source": "sightsage_app",
        }
        clean_name = (location_name or "").strip()
        if clean_name:
            payload["name"] = clean_name
        return payload
    clean_name = (location_name or "").strip()
    if clean_name:
        return clean_name
    return None
