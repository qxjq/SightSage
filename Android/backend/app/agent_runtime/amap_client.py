"""高德地图 Web 服务客户端。

提供高德 POI、地理编码、路线、天气、逆地理与路况能力。

约定：本模块对外接收 ``lat, lng``（与项目现有调用一致），
调用高德 API 时统一转换为高德要求的 ``lng,lat``。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .api_cache import (
    DIRECTIONS_TTL,
    PLACE_DETAILS_TTL,
    SEARCH_PLACES_TTL,
    WEATHER_TTL,
    directions_cache_key,
    get_api_cache,
    place_details_cache_key,
    search_places_cache_key,
    weather_cache_key,
)
from .config import DEFAULT_CITY, read_local_property
from .external_search import SearchHit, _to_float
from .place_search_base import PlaceSearchBase


DEFAULT_AMAP_BASE_URL = "https://restapi.amap.com"
DEFAULT_AMAP_TIMEOUT_SECONDS = 8.0


def _read_amap_key() -> str:
    return (os.getenv("AMAP_WEB_KEY") or read_local_property("AMAP_WEB_KEY")).strip()


def _read_amap_base_url() -> str:
    return (
        os.getenv("AMAP_BASE_URL")
        or read_local_property("AMAP_BASE_URL")
        or DEFAULT_AMAP_BASE_URL
    ).strip().rstrip("/")


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "".join(str(item) for item in value if item is not None).strip()
    return str(value).strip()


class _AmapHttpMixin:
    """高德 Web 服务 HTTP 调用与状态记录。"""

    key: str
    base_url: str
    timeout_seconds: float
    last_status: str
    last_infocode: str
    last_message: str

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    @property
    def active(self) -> bool:
        return self.enabled

    @property
    def mode(self) -> str:
        return "web_service"

    def status_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "active": self.active,
            "mode": self.mode,
            "base_url": self.base_url,
            "last_status": self.last_status,
            "last_infocode": self.last_infocode,
            "last_message": self.last_message,
        }

    @staticmethod
    def _is_success(data: dict[str, Any]) -> bool:
        if not isinstance(data, dict):
            return False
        return str(data.get("status") or "") == "1" and str(data.get("infocode") or "") == "10000"

    def _get_json(self, path: str, params: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        if not self.enabled:
            self.last_message = "amap_key_missing"
            return {}

        query = {key: value for key, value in params.items() if value is not None and value != ""}
        query["key"] = self.key
        url = f"{self.base_url}{path}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "SightSage-AmAP-WebService/1.0",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout_seconds) as response:
                payload = response.read().decode("utf-8", errors="replace")
            data = json.loads(payload)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError) as exc:
            self.last_status = ""
            self.last_infocode = ""
            self.last_message = f"request_failed:{type(exc).__name__}"
            return {}

        if not isinstance(data, dict):
            self.last_status = ""
            self.last_infocode = ""
            self.last_message = "invalid_json_object"
            return {}

        self.last_status = str(data.get("status") or "")
        self.last_infocode = str(data.get("infocode") or "")
        self.last_message = _clean_text(data.get("info"))
        return data

    @staticmethod
    def _parse_lnglat_pair(value: Any) -> tuple[float, float] | None:
        """解析高德 ``lng,lat`` 字符串，返回 ``(lat, lng)``。"""
        try:
            left, right = str(value or "").split(",", 1)
            lng = float(left.strip())
            lat = float(right.strip())
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return lat, lng
        except (TypeError, ValueError):
            return None
        return None

    @staticmethod
    def _parse_lat_lng_pair(value: Any) -> tuple[float, float] | None:
        """解析项目内部 ``lat,lng`` 字符串，返回 ``(lat, lng)``。"""
        try:
            left, right = str(value or "").split(",", 1)
            lat = float(left.strip())
            lng = float(right.strip())
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return lat, lng
        except (TypeError, ValueError):
            return None
        return None

    @staticmethod
    def _amap_location(lat: float, lng: float) -> str:
        return f"{float(lng):.6f},{float(lat):.6f}"

    @staticmethod
    def _city_hint(value: str) -> str:
        clean = _clean_text(value)
        if not clean or clean == DEFAULT_CITY or "," in clean:
            return ""
        return clean

    @staticmethod
    def _parse_polyline(raw: Any) -> list[list[float]]:
        """高德 polyline 格式 ``lng,lat;lng,lat`` → ``[[lat,lng], ...]``。"""
        if not raw:
            return []
        points: list[list[float]] = []
        for segment in str(raw).split(";"):
            parts = segment.strip().split(",")
            if len(parts) < 2:
                continue
            try:
                lng = float(parts[0].strip())
                lat = float(parts[1].strip())
            except (TypeError, ValueError):
                continue
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                points.append([lat, lng])
        return points

    @staticmethod
    def _amap_deeplink(*, origin: tuple[float, float], destination: tuple[float, float], mode: str) -> str:
        mode_map = {
            "walking": "walk",
            "driving": "car",
            "riding": "ride",
            "transit": "bus",
        }
        origin_lat, origin_lng = origin
        dest_lat, dest_lng = destination
        params = {
            "from": f"{origin_lng:.6f},{origin_lat:.6f},起点",
            "to": f"{dest_lng:.6f},{dest_lat:.6f},终点",
            "mode": mode_map.get(mode, "walk"),
            "policy": "1",
            "src": "SightSage",
            "coordinate": "gaode",
            "callnative": "1",
        }
        return "https://uri.amap.com/navigation?" + urllib.parse.urlencode(params)


class AmapPlaceClient(_AmapHttpMixin, PlaceSearchBase):
    """高德 POI / 地理编码 / 路线客户端。

    继承 ``PlaceSearchBase`` 以复用候选打分、查询归一化、
    ``resolve_place`` / ``nearby_service`` 逻辑；网络方法均为高德实现。
    """

    def __init__(self) -> None:
        self.key = _read_amap_key()
        self.base_url = _read_amap_base_url()
        self.timeout_seconds = DEFAULT_AMAP_TIMEOUT_SECONDS
        self.last_status = ""
        self.last_infocode = ""
        self.last_message = ""
        # 父类兼容字段（部分父类辅助方法会读取，实际不使用）
        self.ak = ""
        self.curl_bin = ""

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    @property
    def active(self) -> bool:
        return self.enabled

    @property
    def mode(self) -> str:
        return "web_service"

    def status_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "active": self.active,
            "mode": self.mode,
            "base_url": self.base_url,
            "last_status": self.last_status,
            "last_infocode": self.last_infocode,
            "last_message": self.last_message,
        }

    def search(
        self,
        anchor: str,
        question: str,
        *,
        lat: float | None = None,
        lng: float | None = None,
        region: str = "",
        radius: int | None = None,
        limit: int = 5,
    ) -> list[SearchHit]:
        if not self.enabled:
            return []
        query = self.normalize_query(question)
        raw_items = self.search_raw(
            query=query,
            region=region or anchor,
            lat=lat,
            lng=lng,
            radius=radius,
            limit=limit,
        )
        hits: list[SearchHit] = []
        for item in raw_items:
            name = _clean_text(item.get("name"))
            address = _clean_text(item.get("address"))
            area = _clean_text(item.get("area"))
            detail = item.get("detail_info") if isinstance(item.get("detail_info"), dict) else {}
            tag = _clean_text(detail.get("tag"))
            snippet_parts = [part for part in (address, area, tag) if part]
            hits.append(
                SearchHit(
                    title=name or query,
                    snippet=" / ".join(snippet_parts) or f"{anchor} 附近相关结果",
                    source="amap_place_search",
                    url="",
                )
            )
            if len(hits) >= limit:
                break
        return hits

    def search_raw(
        self,
        *,
        query: str,
        region: str = "",
        lat: float | None = None,
        lng: float | None = None,
        radius: int | None = None,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        clean_query = _clean_text(query)
        if not clean_query:
            return []

        page_size = max(1, min(int(limit or 8), 25))
        params: dict[str, Any] = {
            "keywords": clean_query,
            "offset": page_size,
            "page": 1,
            "extensions": "all",
        }
        if lat is not None and lng is not None:
            path = "/v3/place/around"
            params["location"] = self._amap_location(lat, lng)
            params["radius"] = max(1, min(int(radius or 3000), 50000))
            params["sortrule"] = "distance"
        else:
            path = "/v3/place/text"
            city_hint = self._city_hint(region)
            if city_hint:
                params["city"] = city_hint
                params["citylimit"] = "true"

        data = self._get_json(path, params)
        if not self._is_success(data):
            return []
        return [self._poi_to_compat(item) for item in data.get("pois") or [] if isinstance(item, dict)]

    def geocode(self, *, address: str, city: str = "") -> dict[str, Any]:
        if not self.enabled:
            return {}
        clean_address = _clean_text(address)
        if not clean_address:
            return {}
        params: dict[str, Any] = {"address": clean_address}
        city_hint = self._city_hint(city)
        if city_hint:
            params["city"] = city_hint
        data = self._get_json("/v3/geocode/geo", params)
        if not self._is_success(data):
            return {}
        geocodes = data.get("geocodes") or []
        if not isinstance(geocodes, list) or not geocodes:
            return {}
        first = geocodes[0] if isinstance(geocodes[0], dict) else {}
        coord = self._parse_lnglat_pair(first.get("location"))
        if coord is None:
            return {}
        lat, lng = coord
        return {
            "name": clean_address,
            "address": _clean_text(first.get("formatted_address")) or clean_address,
            "lat": lat,
            "lng": lng,
            "confidence": None,
            "precise": 1.0,
            "comprehension": 1.0,
            "level": _clean_text(first.get("level")),
            "source": "amap_geocoding",
            "city_hint": city_hint,
        }

    def place_details(self, place_name: str, anchor: str = "") -> dict[str, Any]:
        """查询地点详情，兼容 ``ScenicQaTool`` 的位置参数调用。"""
        clean_name = _clean_text(place_name)
        if not self.enabled or not clean_name:
            return {}

        cache = get_api_cache()
        cache_key = place_details_cache_key(clean_name, anchor)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        search_items = self.search_raw(query=clean_name, region=anchor, limit=3)
        poi_id = _clean_text(search_items[0].get("uid")) if search_items else ""
        detail_items: list[dict[str, Any]] = []
        if poi_id:
            data = self._get_json(
                "/v3/place/detail",
                {"id": poi_id, "extensions": "all"},
            )
            if self._is_success(data):
                detail_items = [item for item in data.get("pois") or [] if isinstance(item, dict)]

        poi = detail_items[0] if detail_items else (search_items[0] if search_items else {})
        if not isinstance(poi, dict) or not poi:
            return {}

        biz_ext = poi.get("biz_ext") if isinstance(poi.get("biz_ext"), dict) else {}
        cost = _clean_text(biz_ext.get("cost"))
        opening = _clean_text(biz_ext.get("opentime")) or _clean_text(biz_ext.get("opentime2"))
        result = {
            "name": _clean_text(poi.get("name")) or clean_name,
            "address": _clean_text(poi.get("address")),
            "phone": _clean_text(poi.get("tel")),
            "opening_hours": opening,
            "business_hours": opening,
            "price": cost,
            "ticket": cost,
            "rating": _clean_text(biz_ext.get("rating")),
            "type": _clean_text(poi.get("type")),
            "location": poi.get("location"),
            "source": "amap_place_detail",
        }
        cache.set(cache_key, result, PLACE_DETAILS_TTL)
        return result

    def direction_payload(
        self,
        *,
        origin: str,
        destination: str,
        mode: str = "walking",
        city: str = "",
    ) -> dict[str, Any]:
        if not self.enabled:
            return {}
        cache = get_api_cache()
        cache_key = directions_cache_key(origin, destination, mode, city)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        origin_coord = self._resolve_location(origin, city)
        dest_coord = self._resolve_location(destination, city)
        if origin_coord is None or dest_coord is None:
            return {}

        data = self._fetch_direction_data(origin_coord, dest_coord, mode=mode, city=city)
        if not data:
            return {}

        path = self._first_route_path(data, mode)
        if not path:
            return {}

        payload = self._path_to_payload(
            path,
            mode=mode,
            origin_coord=origin_coord,
            dest_coord=dest_coord,
            index=0,
        )
        route = payload.get("route") if isinstance(payload.get("route"), dict) else {}
        summary = str(payload.get("summary") or "").strip()
        result = {
            "summary": summary,
            "route": {
                **route,
                "tts_tips": summary,
                "price": route.get("price"),
                "toll": route.get("toll"),
            },
            "results": [],
            "raw_text": "",
        }
        cache.set(cache_key, result, DIRECTIONS_TTL)
        return result

    def directions_route_options(
        self,
        *,
        origin: str,
        destination: str,
        mode: str = "walking",
        city: str = "",
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        origin_coord = self._resolve_location(origin, city)
        dest_coord = self._resolve_location(destination, city)
        if origin_coord is None or dest_coord is None:
            return []

        data = self._fetch_direction_data(origin_coord, dest_coord, mode=mode, city=city)
        if not data:
            return []

        raw_paths = self._raw_route_paths(data, mode)
        parsed: list[dict[str, Any]] = []
        for index, path in enumerate(raw_paths[: max(1, min(int(limit or 3), 5))]):
            payload = self._path_to_payload(
                path,
                mode=mode,
                origin_coord=origin_coord,
                dest_coord=dest_coord,
                index=index,
            )
            route = payload.get("route") if isinstance(payload.get("route"), dict) else {}
            parsed.append(
                {
                    "real_route_index": index,
                    "mode": mode,
                    "distance_meters": route.get("distance_meters"),
                    "duration_seconds": route.get("duration_seconds"),
                    "steps": route.get("steps") or [],
                    "polyline_points": route.get("polyline_points") or [],
                    "route_segments": route.get("route_segments") or [],
                    "walk_distance_meters": route.get("walk_distance_meters"),
                    "transfer_count": route.get("transfer_count"),
                    "summary": payload.get("summary") or "",
                    "deeplink_app_url": route.get("deeplink_app_url") or "",
                    "price": route.get("price"),
                    "toll": route.get("toll"),
                    "source": "amap_direction",
                    "is_live": True,
                }
            )
        return parsed

    def directions_polyline(
        self,
        *,
        origin: str,
        destination: str,
        mode: str = "walking",
        city: str = "",
    ) -> list[list[float]]:
        payload = self.direction_payload(origin=origin, destination=destination, mode=mode, city=city)
        route = payload.get("route") if isinstance(payload.get("route"), dict) else {}
        points = route.get("polyline_points")
        return points if isinstance(points, list) else []

    # ── 内部辅助 ──────────────────────────────────────────────

    def _poi_to_compat(self, poi: dict[str, Any]) -> dict[str, Any]:
        coord = self._parse_lnglat_pair(poi.get("location"))
        lat = coord[0] if coord else None
        lng = coord[1] if coord else None
        detail_info: dict[str, Any] = {
            "tag": _clean_text(poi.get("type")),
            "detail_url": "",
            "distance": poi.get("distance"),
        }
        if lat is not None and lng is not None:
            detail_info["navi_location"] = {"lat": lat, "lng": lng}
        return {
            "name": _clean_text(poi.get("name")),
            "uid": _clean_text(poi.get("id")),
            "address": _clean_text(poi.get("address")),
            "province": _clean_text(poi.get("pname")),
            "city": _clean_text(poi.get("cityname")),
            "area": _clean_text(poi.get("adname")),
            "location": {"lat": lat, "lng": lng},
            "detail": 1.0,
            "detail_info": detail_info,
        }

    def _resolve_location(self, value: str, city: str) -> tuple[float, float] | None:
        coord = self._parse_lat_lng_pair(value)
        if coord is not None:
            return coord
        geo = self.geocode(address=value, city=city)
        if not geo:
            return None
        lat = _to_float(geo.get("lat"))
        lng = _to_float(geo.get("lng"))
        if lat is None or lng is None:
            return None
        return lat, lng

    @staticmethod
    def _direction_path(mode: str) -> str:
        return {
            "walking": "/v3/direction/walking",
            "driving": "/v3/direction/driving",
            "riding": "/v3/direction/bicycling",
            "transit": "/v3/direction/transit/integrated",
        }.get(mode, "/v3/direction/walking")

    def _fetch_direction_data(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        *,
        mode: str,
        city: str,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "origin": self._amap_location(*origin),
            "destination": self._amap_location(*destination),
        }
        if mode in {"driving", "transit"}:
            params["extensions"] = "all"
        if mode == "driving":
            params["strategy"] = "0"
        if mode == "transit":
            city_hint = self._city_hint(city) or (DEFAULT_CITY if DEFAULT_CITY != "中国" else "")
            if city_hint:
                params["city"] = city_hint
                params["cityd"] = city_hint
            params["strategy"] = "0"
            params["nightflag"] = "0"

        data = self._get_json(self._direction_path(mode), params)
        if not self._is_success(data):
            return {}
        return data

    @staticmethod
    def _raw_route_paths(data: dict[str, Any], mode: str) -> list[dict[str, Any]]:
        route = data.get("route") if isinstance(data.get("route"), dict) else {}
        key = "transits" if mode == "transit" else "paths"
        items = route.get(key)
        if not isinstance(items, list):
            return []
        return [item for item in items if isinstance(item, dict)]

    def _first_route_path(self, data: dict[str, Any], mode: str) -> dict[str, Any] | None:
        items = self._raw_route_paths(data, mode)
        return items[0] if items else None

    def _path_to_payload(
        self,
        path: dict[str, Any],
        *,
        mode: str,
        origin_coord: tuple[float, float],
        dest_coord: tuple[float, float],
        index: int,
    ) -> dict[str, Any]:
        if mode == "transit":
            return self._transit_to_payload(
                path,
                origin_coord=origin_coord,
                dest_coord=dest_coord,
                index=index,
            )

        steps: list[dict[str, Any]] = []
        polyline_points: list[list[float]] = []
        raw_steps = path.get("steps") if isinstance(path.get("steps"), list) else []
        for step in raw_steps:
            if not isinstance(step, dict):
                continue
            points = self._parse_polyline(step.get("polyline"))
            if points:
                polyline_points.extend(points)
            steps.append(
                {
                    "road_name": _clean_text(step.get("instruction"))
                    or _clean_text(step.get("road"))
                    or "路线段",
                    "distance": int(_to_float(step.get("distance")) or 0),
                    "duration_seconds": int(_to_float(step.get("duration")) or 0),
                }
            )

        distance = int(_to_float(path.get("distance")) or 0)
        duration = int(_to_float(path.get("duration")) or 0)
        summary = self._build_summary(distance, duration)
        return {
            "summary": summary,
            "route": {
                "distance_meters": distance or None,
                "duration_seconds": duration or None,
                "steps": steps,
                "deeplink_app_url": self._amap_deeplink(
                    origin=origin_coord,
                    destination=dest_coord,
                    mode=mode,
                ),
                "polyline_points": polyline_points,
                "route_segments": [],
                "walk_distance_meters": None,
                "transfer_count": None,
                "price": None,
                "toll": None,
                "display_label": str(path.get("strategy") or ""),
            },
        }

    def _transit_to_payload(
        self,
        transit: dict[str, Any],
        *,
        origin_coord: tuple[float, float],
        dest_coord: tuple[float, float],
        index: int,
    ) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []
        polyline_points: list[list[float]] = []
        route_segments: list[dict[str, Any]] = []
        walk_distance = 0
        transfer_count = 0

        for segment in transit.get("segments") or []:
            if not isinstance(segment, dict):
                continue
            walking = segment.get("walking") if isinstance(segment.get("walking"), dict) else {}
            walking_points = self._parse_polyline(walking.get("polyline"))
            walking_distance = int(_to_float(walking.get("distance")) or 0)
            if walking_points or walking_distance:
                walk_distance += walking_distance
                polyline_points.extend(walking_points)
                route_segments.append(
                    {
                        "index": len(route_segments),
                        "type": "walk",
                        "mode": "walking",
                        "title": "步行",
                        "instruction": _clean_text(walking.get("instruction")) or "步行",
                        "distance_meters": walking_distance,
                        "duration_seconds": None,
                        "polyline_points": walking_points,
                        "bus_line": "",
                        "start_station": "",
                        "end_station": "",
                        "stop_count": None,
                    }
                )

            bus = segment.get("bus") if isinstance(segment.get("bus"), dict) else {}
            buslines = bus.get("buslines") if isinstance(bus.get("buslines"), list) else []
            if not buslines:
                continue
            busline = buslines[0] if isinstance(buslines[0], dict) else {}
            bus_name = _clean_text(busline.get("name"))
            bus_points = self._parse_polyline(busline.get("polyline"))
            bus_distance = int(_to_float(busline.get("distance")) or 0)
            transfer_count += 1
            polyline_points.extend(bus_points)
            steps.append(
                {
                    "road_name": bus_name or "公交路线",
                    "distance": bus_distance,
                    "duration_seconds": int(_to_float(busline.get("duration")) or 0),
                }
            )
            route_segments.append(
                {
                    "index": len(route_segments),
                    "type": "transit",
                    "mode": "transit",
                    "title": bus_name or "公交路线",
                    "instruction": bus_name or "乘坐公交",
                    "distance_meters": bus_distance,
                    "duration_seconds": int(_to_float(busline.get("duration")) or 0),
                    "polyline_points": bus_points,
                    "bus_line": bus_name,
                    "start_station": _clean_text(busline.get("departure_stop", {}).get("name") if isinstance(busline.get("departure_stop"), dict) else ""),
                    "end_station": _clean_text(busline.get("arrival_stop", {}).get("name") if isinstance(busline.get("arrival_stop"), dict) else ""),
                    "stop_count": busline.get("via_num"),
                }
            )

        distance = int(_to_float(transit.get("distance")) or 0)
        duration = int(_to_float(transit.get("duration")) or 0)
        summary = self._build_summary(distance, duration)
        return {
            "summary": summary,
            "route": {
                "distance_meters": distance or None,
                "duration_seconds": duration or None,
                "steps": steps,
                "deeplink_app_url": self._amap_deeplink(
                    origin=origin_coord,
                    destination=dest_coord,
                    mode="transit",
                ),
                "polyline_points": polyline_points,
                "route_segments": route_segments,
                "walk_distance_meters": walk_distance or None,
                "transfer_count": transfer_count or None,
                "price": _clean_text(transit.get("cost")),
                "toll": None,
                "display_label": str(transit.get("cost") or ""),
            },
        }

    @staticmethod
    def _build_summary(distance: int, duration: int) -> str:
        parts: list[str] = []
        if distance > 0:
            parts.append(f"全程约 {distance} 米")
        if duration > 0:
            if duration >= 60:
                parts.append(f"预计 {max(1, duration // 60)} 分钟")
            else:
                parts.append(f"预计 {duration} 秒")
        return "，".join(parts) if parts else "已获取路线方案"

    def reverse_geocode(self, *, lat: float, lng: float) -> dict[str, Any]:
        if not self.enabled:
            return {}
        data = self._get_json(
            "/v3/geocode/regeo",
            {
                "location": self._amap_location(lat, lng),
                "extensions": "all",
                "radius": 1000,
            },
        )
        if not self._is_success(data):
            return {}
        regeocode = data.get("regeocode") if isinstance(data.get("regeocode"), dict) else {}
        component = regeocode.get("addressComponent") if isinstance(regeocode.get("addressComponent"), dict) else {}
        pois = regeocode.get("pois") if isinstance(regeocode.get("pois"), list) else []
        poi_name = ""
        if pois and isinstance(pois[0], dict):
            poi_name = _clean_text(pois[0].get("name"))
        return {
            "address": _clean_text(regeocode.get("formatted_address")),
            "formatted_address": _clean_text(regeocode.get("formatted_address")),
            "poi": poi_name,
            "province": _clean_text(component.get("province")),
            "city": _clean_text(component.get("city")),
            "district": _clean_text(component.get("district")),
            "adcode": _clean_text(component.get("adcode")),
            "street": _clean_text(component.get("township")),
            "street_number": _clean_text(component.get("streetNumber", {}).get("number") if isinstance(component.get("streetNumber"), dict) else ""),
            "lat": lat,
            "lng": lng,
            "source": "amap_reverse_geocode",
        }

    def weather(
        self,
        *,
        lat: float | None = None,
        lng: float | None = None,
        location_name: str = "",
    ) -> dict[str, Any]:
        if not self.enabled:
            return {}

        city = ""
        if lat is not None and lng is not None:
            cache = get_api_cache()
            cache_key = weather_cache_key(lat, lng)
            cached = cache.get(cache_key)
            if cached is not None:
                return cached
            geo = self.reverse_geocode(lat=lat, lng=lng)
            city = _clean_text(geo.get("adcode")) if geo else ""
        if not city:
            city = self._city_hint(location_name)
        if not city:
            return {}

        data = self._get_json(
            "/v3/weather/weatherInfo",
            {"city": city, "extensions": "base"},
        )
        if not self._is_success(data):
            return {}
        lives = data.get("lives") if isinstance(data.get("lives"), list) else []
        if not lives or not isinstance(lives[0], dict):
            return {}

        live = lives[0]
        city_name = _clean_text(live.get("city")) or _clean_text(location_name)
        weather_text = _clean_text(live.get("weather"))
        temperature = _to_float(live.get("temperature"))
        wind_direction = _clean_text(live.get("winddirection"))
        wind_power = _clean_text(live.get("windpower"))
        humidity = _clean_text(live.get("humidity"))
        report_time = _clean_text(live.get("reporttime"))

        summary_parts = [f"{city_name}当前{weather_text or '天气未知'}"]
        if temperature is not None:
            summary_parts.append(f"气温约 {temperature:.0f}°C")
        if wind_direction or wind_power:
            summary_parts.append(f"{wind_direction}风{wind_power}级")
        if humidity:
            summary_parts.append(f"湿度 {humidity}%")
        summary = "，".join(part for part in summary_parts if part) + "。"

        payload = {
            "summary": summary,
            "display_name": city_name,
            "weather_text": weather_text,
            "temperature_c": temperature,
            "wind_speed_kmh": None,
            "advice": "出行前请留意天气变化，注意防晒或携带雨具。",
            "humidity": humidity,
            "wind_direction": wind_direction,
            "wind_power": wind_power,
            "report_time": report_time,
            "source": "amap_weather",
        }
        if lat is not None and lng is not None:
            cache = get_api_cache()
            cache.set(weather_cache_key(lat, lng), payload, WEATHER_TTL)
        return payload

    def road_traffic(self, *, anchor: str, location_text: str = "") -> dict[str, Any]:
        if not self.enabled:
            return {}

        coord = self._parse_lat_lng_pair(anchor)
        if coord is None and location_text:
            geo = self.geocode(address=location_text, city="")
            if geo:
                lat = _to_float(geo.get("lat"))
                lng = _to_float(geo.get("lng"))
                if lat is not None and lng is not None:
                    coord = (lat, lng)

        if coord is not None:
            data = self._get_json(
                "/v3/traffic/status/circle",
                {
                    "location": self._amap_location(*coord),
                    "radius": 3000,
                    "extensions": "all",
                },
            )
        else:
            city_hint = self._city_hint(location_text) or (DEFAULT_CITY if DEFAULT_CITY != "中国" else "")
            data = self._get_json(
                "/v3/traffic/status/road",
                {"name": location_text or anchor, "city": city_hint},
            )

        if not self._is_success(data):
            return {}

        traffic = data.get("trafficinfo") if isinstance(data.get("trafficinfo"), dict) else {}
        description = _clean_text(traffic.get("description"))
        evaluation = traffic.get("evaluation") if isinstance(traffic.get("evaluation"), dict) else {}
        return {
            "summary": description or "已获取到路况信息。",
            "description": description,
            "evaluation": evaluation,
            "status": _clean_text(evaluation.get("status")),
            "source": "amap_traffic",
            "raw": data,
        }


class AmapServiceClient(_AmapHttpMixin):
    """高德综合服务客户端。"""

    def __init__(self) -> None:
        self.place = AmapPlaceClient()
        self.key = self.place.key
        self.base_url = self.place.base_url
        self.timeout_seconds = self.place.timeout_seconds
        self.last_status = ""
        self.last_infocode = ""
        self.last_message = ""

    @property
    def enabled(self) -> bool:
        return self.place.enabled

    @property
    def active(self) -> bool:
        return self.place.active

    @property
    def mode(self) -> str:
        return self.place.mode

    def status_payload(self) -> dict[str, Any]:
        return self.place.status_payload()

    def search_places(
        self,
        *,
        query: str,
        anchor: str,
        lat: float | None = None,
        lng: float | None = None,
        region: str = "",
        radius: int | None = None,
        limit: int = 5,
    ) -> list[SearchHit]:
        if not self.enabled:
            return []
        cache = get_api_cache()
        cache_key = search_places_cache_key(query, lat, lng, region or anchor)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached[:limit]

        raw_items = self.place.search_raw(
            query=query,
            region=region or anchor,
            lat=lat,
            lng=lng,
            radius=radius,
            limit=limit,
        )
        hits: list[SearchHit] = []
        for item in raw_items:
            name = _clean_text(item.get("name"))
            address = _clean_text(item.get("address"))
            detail = item.get("detail_info") if isinstance(item.get("detail_info"), dict) else {}
            tag = _clean_text(detail.get("tag"))
            snippet = " / ".join(part for part in (address, tag) if part) or f"{anchor} 附近相关结果"
            hits.append(
                SearchHit(
                    title=name or query,
                    snippet=snippet,
                    source="amap_place_search",
                    url="",
                )
            )
            if len(hits) >= limit:
                break
        cache.set(cache_key, hits, SEARCH_PLACES_TTL)
        return hits

    def place_details(self, *, place_name: str, anchor: str = "") -> dict[str, Any]:
        return self.place.place_details(place_name, anchor=anchor)

    def directions(
        self,
        *,
        origin: str,
        destination: str,
        city: str = "",
        mode: str = "walking",
    ) -> dict[str, Any]:
        return self.place.direction_payload(
            origin=origin,
            destination=destination,
            mode=mode,
            city=city,
        )

    def weather(
        self,
        *,
        lat: float | None = None,
        lng: float | None = None,
        location_name: str = "",
    ) -> dict[str, Any]:
        return self.place.weather(lat=lat, lng=lng, location_name=location_name)

    def reverse_geocode(self, *, lat: float, lng: float) -> dict[str, Any]:
        return self.place.reverse_geocode(lat=lat, lng=lng)

    def road_traffic(self, *, anchor: str, location_text: str = "") -> dict[str, Any]:
        return self.place.road_traffic(anchor=anchor, location_text=location_text)


class AmapAiMapClient(_AmapHttpMixin):
    """设施 POI 精简客户端。"""

    def __init__(self) -> None:
        self.place = AmapPlaceClient()
        self.key = self.place.key
        self.base_url = self.place.base_url
        self.timeout_seconds = self.place.timeout_seconds
        self.last_status = ""
        self.last_infocode = ""
        self.last_message = ""

    @property
    def enabled(self) -> bool:
        return self.place.enabled

    @property
    def active(self) -> bool:
        return self.place.active

    @property
    def mode(self) -> str:
        return "place_around"

    def status_payload(self) -> dict[str, Any]:
        payload = self.place.status_payload()
        payload["mode"] = self.mode
        return payload

    def search_places(
        self,
        *,
        query: str,
        region: str = "",
        lat: float | None = None,
        lng: float | None = None,
        radius: int = 3000,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        if not self.active:
            return []
        raw_items = self.place.search_raw(
            query=query,
            region=region,
            lat=lat,
            lng=lng,
            radius=radius,
            limit=limit,
        )
        compact: list[dict[str, Any]] = []
        for item in raw_items[: max(1, min(int(limit or 8), 10))]:
            if not isinstance(item, dict):
                continue
            location = item.get("location") if isinstance(item.get("location"), dict) else {}
            detail = item.get("detail_info") if isinstance(item.get("detail_info"), dict) else {}
            compact.append(
                {
                    "name": _clean_text(item.get("name")),
                    "uid": _clean_text(item.get("uid")),
                    "address": _clean_text(item.get("address")),
                    "location": {
                        "lat": _to_float(location.get("lat")),
                        "lng": _to_float(location.get("lng")),
                    },
                    "distance": detail.get("distance"),
                    "type": _clean_text(detail.get("tag")),
                    "tag": _clean_text(detail.get("tag")),
                }
            )
        return compact