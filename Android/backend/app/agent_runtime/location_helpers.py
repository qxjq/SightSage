from __future__ import annotations

from .config import DEFAULT_CITY
from .location import LocationStatus


def build_simple_location(hint: str, *, default_city: str = "") -> LocationStatus:
    """从字符串描述构建最小 LocationStatus，供需要定位的工具使用。"""
    clean_hint = str(hint or "").strip()
    city = str(default_city or DEFAULT_CITY or "").strip()
    return LocationStatus(
        lat=None,
        lng=None,
        coord_type="gcj02",
        accuracy_m=None,
        source="query_anchor",
        timestamp="",
        age_seconds=0.0,
        usable=True,
        quality="approximate",
        message=f"查询锚点: {clean_hint or city}",
        display_name=clean_hint or city,
        search_anchor=clean_hint or city,
        province="",
        city=city,
        district="",
        street="",
        poi=clean_hint,
        full_address=clean_hint or city,
    )
