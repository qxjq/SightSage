from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass
class LocationStatus:
    usable: bool
    quality: str
    message: str
    lat: float | None = None
    lng: float | None = None
    coord_type: str = ""
    accuracy_m: float | None = None
    source: str = ""
    timestamp: str = ""
    age_seconds: float | None = None
    display_name: str = ""
    search_anchor: str = ""
    province: str = ""
    city: str = ""
    district: str = ""
    street: str = ""
    poi: str = ""
    full_address: str = ""

    def coord_text(self) -> str:
        if self.lat is None or self.lng is None:
            return ""
        return f"{self.lat:.6f},{self.lng:.6f}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "usable": self.usable,
            "quality": self.quality,
            "message": self.message,
            "lat": self.lat,
            "lng": self.lng,
            "coord_type": self.coord_type,
            "accuracy_m": self.accuracy_m,
            "source": self.source,
            "timestamp": self.timestamp,
            "age_seconds": self.age_seconds,
            "display_name": self.display_name,
            "search_anchor": self.search_anchor,
            "province": self.province,
            "city": self.city,
            "district": self.district,
            "street": self.street,
            "poi": self.poi,
            "full_address": self.full_address,
        }


def evaluate_location(location: dict[str, Any] | str | None) -> LocationStatus:
    if not location:
        return LocationStatus(False, "missing", "当前未提供定位，能做景点问答和推荐，但路线能力会退化。")

    if isinstance(location, str):
        lat_lng = _parse_coord_text(location)
        if lat_lng:
            return LocationStatus(
                True,
                "medium",
                "已收到坐标位置，但没有精度信息。",
                lat=lat_lng[0],
                lng=lat_lng[1],
                coord_type="gcj02",
                source="text_coord",
                display_name=location,
                search_anchor=location,
            )
        return LocationStatus(
            False,
            "landmark",
            "收到的是地点名称，可作为弱定位参考。",
            source="landmark",
            display_name=location.strip(),
            search_anchor=location.strip(),
            full_address=location.strip(),
        )

    lat = _to_float(location.get("lat") or location.get("latitude"))
    lng = _to_float(location.get("lng") or location.get("longitude"))
    coord_type = str(location.get("coord_type") or location.get("coordType") or "gcj02").lower()
    accuracy_m = _to_float(location.get("accuracy_m") or location.get("accuracy") or location.get("horizontalAccuracy"))
    timestamp = str(location.get("timestamp") or location.get("time") or "")
    age_seconds = _location_age_seconds(timestamp)
    source = str(location.get("source") or location.get("provider") or "gps")

    province = str(location.get("province") or "").strip()
    city = str(location.get("city") or "").strip()
    district = str(location.get("district") or "").strip()
    street = str(location.get("street") or "").strip()
    poi = str(location.get("poi") or location.get("campus") or location.get("name") or "").strip()
    full_address = str(location.get("full_address") or location.get("address") or "").strip()
    display_name = _display_name(province, city, district, street, poi, full_address)
    search_anchor = _search_anchor(province, city, district, street, poi, full_address)

    if lat is None or lng is None:
        return LocationStatus(
            False,
            "missing",
            "定位缺少经纬度，建议重新上传定位。",
            coord_type=coord_type,
            accuracy_m=accuracy_m,
            source=source,
            timestamp=timestamp,
            age_seconds=age_seconds,
            display_name=display_name,
            search_anchor=search_anchor,
            province=province,
            city=city,
            district=district,
            street=street,
            poi=poi,
            full_address=full_address,
        )

    quality = "medium"
    message = "定位可用。"
    usable = True
    supported_coord_types = {"gcj02", "gcj02"}
    if coord_type not in supported_coord_types:
        usable = False
        quality = "coord_type_unsupported"
        message = f"当前坐标类型是 {coord_type}，未按受支持坐标处理，路线结果可能不可靠。"
    elif age_seconds is not None and age_seconds > 600:
        usable = False
        quality = "stale"
        message = "定位时间超过 10 分钟，已视为过期。"
    elif accuracy_m is None:
        quality = "medium"
        message = "定位可用，但没有精度信息。"
    elif accuracy_m <= 50:
        quality = "high"
        message = "定位精度较好，可用于附近检索和路线建议。"
    elif accuracy_m <= 200:
        quality = "medium"
        message = "定位可用，但路线可能有一定偏差。"
    else:
        quality = "low"
        usable = False
        message = "GPS 精度偏弱，建议手动确认起点。"

    if search_anchor:
        if usable:
            message = f"{message} 已识别主位置锚点：{search_anchor}"
        else:
            message = f"{message} 当前位置锚点：{search_anchor}"

    return LocationStatus(
        usable=usable,
        quality=quality,
        message=message,
        lat=lat,
        lng=lng,
        coord_type=coord_type,
        accuracy_m=accuracy_m,
        source=source,
        timestamp=timestamp,
        age_seconds=age_seconds,
        display_name=display_name,
        search_anchor=search_anchor,
        province=province,
        city=city,
        district=district,
        street=street,
        poi=poi,
        full_address=full_address,
    )


def _display_name(province: str, city: str, district: str, street: str, poi: str, full_address: str) -> str:
    return " ".join(part for part in [poi, district, street] if part).strip() or full_address or " ".join(
        part for part in [city, district] if part
    ).strip()


def _search_anchor(province: str, city: str, district: str, street: str, poi: str, full_address: str) -> str:
    return " ".join(part for part in [province, city, district, poi or street] if part).strip() or full_address


def _parse_coord_text(value: str) -> tuple[float, float] | None:
    if "," not in value:
        return None
    left, right = value.split(",", 1)
    lat = _to_float(left)
    lng = _to_float(right)
    if lat is None or lng is None:
        return None
    return lat, lng


def _to_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _location_age_seconds(timestamp: str) -> float | None:
    if not timestamp:
        return None
    try:
        normalized = timestamp.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            return None
        return max(0.0, (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds())
    except ValueError:
        return None
