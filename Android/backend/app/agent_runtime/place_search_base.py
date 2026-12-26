from __future__ import annotations

import re
from typing import Any

from .external_search import _to_float


class PlaceSearchBase:
    """通用地点候选排序、查询归一化与周边设施逻辑。"""

    def resolve_place(
        self,
        *,
        query: str,
        region: str = "",
        city: str = "",
        limit: int = 6,
    ) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        clean_query = str(query or "").strip()
        if not clean_query:
            return []

        candidates: list[dict[str, Any]] = []
        seen: set[str] = set()
        query_variants = self._query_variants(clean_query)
        region_hints = self._region_hints(query=clean_query, region=region, city=city)

        for query_variant in query_variants:
            for region_hint in region_hints:
                for item in self.search_raw(query=query_variant, region=region_hint, limit=limit):
                    candidate = self._place_candidate(item, query=clean_query, region_hint=region_hint)
                    if not candidate:
                        continue
                    key = self._candidate_key(candidate)
                    if key in seen:
                        continue
                    seen.add(key)
                    candidates.append(candidate)
            for city_hint in self._city_hints(region_hints):
                geocode_candidate = self._geocode_candidate(query=clean_query, city=city_hint)
                if not geocode_candidate:
                    continue
                key = self._candidate_key(geocode_candidate)
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(geocode_candidate)

        candidates.sort(key=lambda item: float(item.get("score") or 0.0), reverse=True)
        return candidates[: max(1, min(limit, 10))]

    def nearby_service(
        self,
        *,
        location: str,
        service_type: str,
        radius: int = 3000,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        lat_lng = self._parse_coord_text(location)
        if lat_lng is None:
            return []
        return self.search_raw(
            query=self._service_query(service_type),
            lat=lat_lng[0],
            lng=lat_lng[1],
            radius=radius,
            limit=limit,
        )

    def normalize_query(self, question: str) -> str:
        normalized = question.strip()
        regex_mappings = (
            (r"(好吃|吃的|小吃|夜宵|早餐|午饭|晚饭)", "餐厅"),
            (r"(喝的|奶茶|咖啡)", "咖啡店"),
            (r"(拍照|出片|打卡)", "适合拍照"),
            (r"(好玩|景点|景区|游玩|逛)", "旅游景点"),
        )
        for pattern, value in regex_mappings:
            if re.search(pattern, normalized):
                return value
        mappings = (
            (("卫生间", "厕所", "洗手间"), "卫生间"),
            (("宿舍",), "宿舍"),
            (("教学楼",), "教学楼"),
            (("食堂", "吃饭", "美食", "餐厅"), "餐厅"),
            (("咖啡", "奶茶"), "咖啡店"),
            (("拍照", "打卡"), "适合拍照"),
            (("景区", "景点", "好玩", "推荐"), "旅游景点"),
        )
        for terms, value in mappings:
            if any(term in normalized for term in terms):
                return value
        return normalized[:32] if normalized else "旅游景点"

    def _radius_for(self, question: str) -> int:
        if any(term in question for term in ("宿舍", "教学楼", "卫生间", "厕所", "洗手间")):
            return 3000
        if any(term in question for term in ("餐厅", "吃饭", "美食", "咖啡")):
            return 3000
        if any(term in question for term in ("景区", "景点", "好玩", "推荐", "游玩", "逛", "公园", "博物馆")):
            return 20000
        return 5000

    def _query_variants(self, query: str) -> list[str]:
        variants: list[str] = []
        seen: set[str] = set()
        for candidate in (
            str(query or "").strip(),
            re.sub(r"[（(].*?[)）]", "", str(query or "")).strip(),
            re.sub(r"(怎么走|如何去|路线规划|路线推荐|导航)$", "", str(query or "")).strip(),
        ):
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            variants.append(candidate)
        return variants or [str(query or "").strip()]

    def _region_hints(self, *, query: str, region: str, city: str) -> list[str]:
        hints: list[str] = []
        seen: set[str] = set()

        def add(value: str) -> None:
            clean = str(value or "").strip()
            if not clean or clean in seen:
                return
            seen.add(clean)
            hints.append(clean)

        add(city)
        add(region)
        municipality_match = re.match(r"^(北京|上海|天津|重庆)", str(query or "").strip())
        if municipality_match:
            add(f"{municipality_match.group(1)}市")
        for match in re.findall(r"([\u4e00-\u9fff]{2,12}(?:省|市|自治区|特别行政区|区|县))", str(query or "")):
            add(match)
            city_match = re.search(r"([\u4e00-\u9fff]{2,12}市)", match)
            if city_match:
                add(city_match.group(1))
        add("")
        return hints

    def _city_hints(self, region_hints: list[str]) -> list[str]:
        hints: list[str] = []
        seen: set[str] = set()
        for hint in region_hints + [""]:
            clean = str(hint or "").strip()
            if not clean:
                if hints:
                    continue
                if "" not in seen:
                    seen.add("")
                    hints.append("")
                continue
            city_match = re.search(r"([\u4e00-\u9fff]{2,12}市)", clean)
            city_hint = city_match.group(1) if city_match else clean if clean.endswith(("市", "区", "县")) else ""
            if city_hint in seen:
                continue
            seen.add(city_hint)
            hints.append(city_hint)
        return hints

    def _place_candidate(self, item: dict[str, Any], *, query: str, region_hint: str) -> dict[str, Any] | None:
        location = item.get("location") if isinstance(item.get("location"), dict) else {}
        detail = item.get("detail_info") if isinstance(item.get("detail_info"), dict) else {}
        navi_location = detail.get("navi_location") if isinstance(detail.get("navi_location"), dict) else {}
        lat = _to_float(navi_location.get("lat"))
        lng = _to_float(navi_location.get("lng"))
        if lat is None or lng is None:
            lat = _to_float(location.get("lat"))
            lng = _to_float(location.get("lng"))
        if lat is None or lng is None:
            return None
        name = str(item.get("name") or "").strip()
        address = str(item.get("address") or "").strip()
        province = str(item.get("province") or "").strip()
        city = str(item.get("city") or "").strip()
        area = str(item.get("area") or "").strip()
        tag = str(detail.get("tag") or "").strip()
        score = self._candidate_score(
            query=query,
            name=name,
            address=address,
            region_hint=region_hint,
            tag=tag,
            precise=_to_float(item.get("detail")),
            confidence=_to_float(detail.get("overall_rating")),
        )
        return {
            "name": name or query,
            "address": address,
            "province": province,
            "city": city,
            "area": area,
            "lat": lat,
            "lng": lng,
            "tag": tag,
            "uid": str(item.get("uid") or "").strip(),
            "detail_url": str(detail.get("detail_url") or "").strip(),
            "source": "amap_place_search",
            "score": score,
        }

    def _geocode_candidate(self, *, query: str, city: str) -> dict[str, Any] | None:
        payload = self.geocode(address=query, city=city)
        if not payload:
            return None
        confidence = _to_float(payload.get("confidence")) or 0.0
        precise = _to_float(payload.get("precise")) or 0.0
        comprehension = _to_float(payload.get("comprehension")) or 0.0
        payload["score"] = 72.0 + min(confidence, 100.0) * 0.18 + precise * 8.0 + comprehension * 0.04
        return payload

    def _candidate_score(
        self,
        *,
        query: str,
        name: str,
        address: str,
        region_hint: str,
        tag: str,
        precise: float | None,
        confidence: float | None,
    ) -> float:
        normalized_query = self._normalized_text(query)
        haystack = self._normalized_text(" ".join(part for part in (name, address, tag) if part))
        score = 40.0
        if normalized_query and normalized_query in haystack:
            score += 35.0
        if haystack and haystack in normalized_query:
            score += 12.0
        for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", query):
            token_norm = self._normalized_text(token)
            if token_norm and token_norm in haystack:
                score += min(10.0, float(len(token) * 2))
        if region_hint and region_hint in f"{address}{name}":
            score += 8.0
        score += (precise or 0.0) * 3.0
        score += min(confidence or 0.0, 5.0)
        penalty_terms = ("公交", "停车场", "出入口", "检票", "售票", "大堂")
        if any(term in f"{name}{tag}" for term in penalty_terms) and any(term in query for term in ("酒店", "度假区", "乐园")):
            score -= 18.0
        return score

    def _candidate_key(self, candidate: dict[str, Any]) -> str:
        lat = _to_float(candidate.get("lat"))
        lng = _to_float(candidate.get("lng"))
        name = str(candidate.get("name") or "").strip()
        if lat is not None and lng is not None:
            return f"{name}|{lat:.6f},{lng:.6f}"
        return name

    def _normalized_text(self, value: str) -> str:
        clean = re.sub(r"\s+", "", str(value or "").strip())
        return clean.lower()

    def _service_query(self, service_type: str) -> str:
        query_map = {
            "toilet": "厕所",
            "restaurant": "餐饮",
            "parking": "停车场",
            "medical": "医务室",
            "visitor_center": "游客中心",
            "exit": "出口",
            "rest_area": "休息区",
            "mother_baby": "母婴室",
            "charging": "充电点",
            "water": "饮水点",
        }
        return query_map.get(service_type, service_type)

    def _parse_coord_text(self, value: str) -> tuple[float, float] | None:
        try:
            left, right = str(value or "").split(",", 1)
            return float(left.strip()), float(right.strip())
        except Exception:
            return None

