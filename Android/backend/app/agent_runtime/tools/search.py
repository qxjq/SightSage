"""tools.search"""
from __future__ import annotations

# ── Shared imports, constants, and base types ──
from ._common import *
from ._common import (
    _contains_any,
    _dedupe_hits,
    _dedupe_texts,
    _has_rich_hits,
    _sources_from_hits,
    _summarize_hits,
)
from .scenic import ScenicPlaceResolverTool, ScenicRecommendationComposer
from ..amap_client import AmapAiMapClient, AmapPlaceClient, AmapServiceClient


class OpenWebSearchTool:
    name = "open_web_search_tool"

    # 美食/餐厅查询关键词
    FOOD_TERMS = ("米粉", "餐厅", "美食", "小吃", "吃饭", "好吃", "哪家店", "哪家", "推荐店",
                  "啤酒鱼", "田螺", "扣肉", "糍粑", "油茶", "糕点", "火锅", "烧烤",
                  "早餐", "午餐", "晚餐", "夜宵", "老店", "口碑", "正宗")

    def __init__(self) -> None:
        self.web_client = GenericWebSearchClient()
        self.answer_client = OpenAICompatibleAnswerClient()
        self.composer = ScenicRecommendationComposer()

    @classmethod
    def _is_food_query(cls, question: str) -> bool:
        """检测是否为美食/餐厅查询。"""
        return any(term in question for term in cls.FOOD_TERMS)

    @classmethod
    def _build_food_query_variants(cls, question: str) -> list[str]:
        """为美食查询构建增强搜索词，重点获取具体店名和地址。"""
        city_match = re.search(r"([\u4e00-\u9fa5]{2,12}(?:市|区|县|镇|新区|自治县))", question)
        city = city_match.group(1) if city_match else (DEFAULT_CITY if DEFAULT_CITY != "中国" else "")
        prefix = f"{city} " if city else ""
        variants = [
            f"{prefix}{question} 推荐 店名 地址",
            f"{prefix}本地人推荐 {question} 老店",
        ]
        return variants

    def run(
        self,
        question: str,
        local_chunks: list[RetrievedChunk] | None = None,
        query_variants: list[str] | None = None,
    ) -> ToolResult:
        hits = self.web_client.search(question, limit=5)

        # 美食查询增强：如果初始搜索结果不够丰富，追加美食专用搜索词
        if self._is_food_query(question) and (len(hits) < 3 or not _has_rich_hits(hits)):
            food_variants = self._build_food_query_variants(question)
            for vq in food_variants:
                hits.extend(self.web_client.search(vq, limit=4))
            hits = _dedupe_hits(hits, limit=8)
        elif (len(hits) < 3 or not _has_rich_hits(hits)) and query_variants:
            queries = _dedupe_texts(list(query_variants), limit=3)
            for query in queries:
                hits.extend(self.web_client.search(query, limit=4))
            hits = _dedupe_hits(hits, limit=6)
        if not hits:
            return ToolResult(self.name, False, "当前联网搜索没有返回稳定结果。")
        sources = _sources_from_hits(hits, source_type="web_search")

        structured_recommendation = self.composer.build_from_hits(question, hits)
        if structured_recommendation:
            return ToolResult(
                self.name,
                True,
                structured_recommendation,
                data={
                    "results": [hit.__dict__ for hit in hits[:5]],
                    "answer_mode": "structured_web_recommendation",
                    "llm_status": self.answer_client.config_status,
                },
                sources=sources,
            )

        llm_answer = self.answer_client.answer_from_search(
            question, hits, local_chunks=local_chunks or [],
            is_food_query=self._is_food_query(question),
        )
        if llm_answer:
            return ToolResult(
                self.name,
                True,
                llm_answer.text,
                data={
                    "results": [hit.__dict__ for hit in hits[:3]],
                    "answer_mode": "llm_search_synthesis",
                    "llm_model": llm_answer.model,
                    "llm_status": self.answer_client.config_status,
                },
                sources=sources,
            )
        message, _ = _summarize_hits(
            hits,
            title=f"关于「{question}」，我先根据联网检索整理到这些可参考信息：",
            source_type="web_search",
        )
        return ToolResult(
            self.name,
            True,
            message,
            data={
                "results": [hit.__dict__ for hit in hits[:3]],
                "answer_mode": "web_summary",
                "llm_status": self.answer_client.config_status,
            },
            sources=sources,
        )




class FacilityPoiTool:
    name = "facility_poi_tool"

    _QUERY_MAP: dict[str, tuple[str, ...]] = {
        "toilet": ("卫生间", "厕所", "洗手间", "公共厕所", "公厕"),
        "restaurant": ("餐厅", "美食", "吃饭", "米粉", "面馆", "小吃", "饭店", "火锅", "烧烤", "咖啡店", "奶茶店"),
        "parking": ("停车场", "停车点", "停车位"),
        "exit": ("出口", "出入口", "大门"),
        "visitor_center": ("游客中心", "服务台", "咨询台", "服务中心"),
        "medical": ("医务室", "医疗点", "急救点", "医院", "诊所", "卫生院", "药房", "药店"),
        "rest_area": ("休息区", "休息点", "长椅"),
        "mother_baby": ("母婴室", "哺乳室"),
        "charging": ("充电点", "充电宝", "充电桩", "充电设备", "共享充电", "手机充电"),
        "water": ("饮水点", "直饮水", "自动售卖机", "便利店", "超市", "小卖部"),
        "bus_station": ("公交站", "车站", "公交", "地铁站"),
        "atm": ("ATM", "取款机", "银行"),
        "facility": ("服务设施",),
    }

    def __init__(
        self,
        *,
        resolver_tool: ScenicPlaceResolverTool,
        ai_map_client: AmapAiMapClient | None = None,
        amap_service_client: AmapServiceClient | None = None,
        place_client: AmapPlaceClient | None = None,
    ) -> None:
        self.resolver_tool = resolver_tool
        self.ai_map_client = ai_map_client or AmapAiMapClient()
        self.amap_service_client = amap_service_client or AmapServiceClient()
        self.place_client = place_client or AmapPlaceClient()

    def run(
        self,
        *,
        question: str,
        session_id: str,
        location_status: LocationStatus,
        resolved_place: dict[str, Any] | None = None,
    ) -> ToolResult:
        search_type = self._search_type(question)
        place = resolved_place if isinstance(resolved_place, dict) and resolved_place else None
        if not place:
            resolver_result = self.resolver_tool.run(
                text=question,
                session_id=session_id,
                location_status=location_status,
                allow_map_lookup=True,
            )
            candidate = resolver_result.data.get("place") if isinstance(resolver_result.data, dict) else None
            if resolver_result.ok and isinstance(candidate, dict):
                place = candidate

        anchor = self._anchor(place, location_status)
        center_lat = self._to_float((place or {}).get("lat"))
        center_lng = self._to_float((place or {}).get("lng"))
        if center_lat is None:
            center_lat = location_status.lat
        if center_lng is None:
            center_lng = location_status.lng

        candidates = self._search_candidates(
            search_type=search_type,
            question=question,
            anchor=anchor,
            lat=center_lat,
            lng=center_lng,
            radius=self._radius_for(search_type, question),
            city=location_status.city,
        )
        candidates = self._filter_candidates_for_type(candidates, search_type=search_type)
        heuristic_only = False
        if not candidates:
            candidates = self._heuristic_candidates(search_type)
            heuristic_only = True
        ranked = self._rank_candidates(candidates, search_type=search_type, question=question)
        if not ranked:
            return ToolResult(
                self.name,
                False,
                f"我暂时没有帮你找到稳定的{self._label(search_type)}结果。你可以补充更具体的位置，或者直接告诉我要找哪个门、哪个景点附近。",
                data={
                    "search_type": search_type,
                    "search_anchor": anchor,
                    "resolved_place": place or {},
                    "results": [],
                },
            )

        ranked = self._finalize_candidates(
            ranked,
            search_type=search_type,
            anchor=anchor,
            origin_lat=center_lat,
            origin_lng=center_lng,
            location_status=location_status,
            resolved_place=place,
        )
        top = ranked[0]
        summary = self._message(search_type=search_type, ranked=ranked, anchor=anchor)
        # heuristic_only：高德 API 无实时结果，返回 False 触发 NearbySearchTool → web_search 三级兜底
        if heuristic_only:
            return ToolResult(
                self.name,
                False,
                summary + f"\n（以上为推测结果，正在尝试联网搜索更准确的{self._label(search_type)}位置...）",
                data={
                    "summary": summary,
                    "search_type": search_type,
                    "display_label": self._label(search_type),
                    "search_anchor": anchor,
                    "resolved_place": place or {},
                    "results": ranked[:5],
                },
            )
        return ToolResult(
            self.name,
            True,
            summary,
            data={
                "summary": summary,
                "search_type": search_type,
                "display_label": self._label(search_type),
                "search_anchor": anchor,
                "resolved_place": place or {},
                "selected_index": int(top.get("index") or 0),
                "selected": top,
                "results": ranked[:5],
                "top_candidates": ranked[:3],
                "suggestions": self._suggestions(search_type, anchor),
            },
            sources=[
                {
                    "source": str(top.get("source") or "facility_search"),
                    "type": "facility",
                    "attraction_name": str(top.get("name") or anchor),
                }
            ],
        )

    def _search_type(self, question: str) -> str:
        mapping = (
            ("toilet", ("厕所", "洗手间", "卫生间", "方便", "公厕", "WC")),
            ("restaurant", ("餐厅", "吃饭", "美食", "咖啡", "食堂", "米粉", "面馆", "小吃", "饭店", "火锅", "烧烤", "好吃的", "好吃", "哪家店", "奶茶")),
            ("parking", ("停车", "停车场", "车位")),
            ("exit", ("出口", "出入口", "离园", "哪个门", "最近的门")),
            ("visitor_center", ("游客中心", "服务台", "咨询台", "服务中心")),
            ("medical", ("医务室", "医疗", "急救", "医院", "诊所", "卫生院", "药房", "药店", "药")),
            ("rest_area", ("休息区", "休息", "长椅", "坐会")),
            ("mother_baby", ("母婴", "哺乳", "婴儿")),
            ("charging", ("充电宝", "充电", "手机没电", "充电桩", "充电设备", "共享充电")),
            ("water", ("饮水", "直饮水", "买水", "便利店", "超市", "小卖部", "买东西")),
            ("bus_station", ("公交站", "车站", "公交", "地铁站", "大巴")),
            ("atm", ("ATM", "取款", "银行", "取钱")),
        )
        for facility_type, terms in mapping:
            if any(term in question for term in terms):
                return facility_type
        return "facility"

    def _anchor(self, place: dict[str, Any] | None, location_status: LocationStatus) -> str:
        for value in (
            (place or {}).get("search_anchor"),
            (place or {}).get("parent_place"),
            (place or {}).get("resolved_name"),
            location_status.search_anchor,
            location_status.display_name,
            location_status.city,
            DEFAULT_CITY,
        ):
            clean = str(value or "").strip()
            if clean:
                return clean
        return DEFAULT_CITY

    def _search_candidates(
        self,
        *,
        search_type: str,
        question: str,
        anchor: str,
        lat: float | None,
        lng: float | None,
        radius: int,
        city: str = "",
    ) -> list[dict[str, Any]]:
        candidates: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        # 高德 POI API 要求 region 尽量是有效城市名；没有城市时不再回落到参考项目城市。
        _api_region = (city or "").strip() or (DEFAULT_CITY if DEFAULT_CITY != "中国" else "全国")
        if lat is not None and lng is not None:
            for query in self._queries_for(search_type, question)[:3]:
                for raw_item in self.ai_map_client.search_places(
                    query=query,
                    region=_api_region,
                    lat=lat,
                    lng=lng,
                    radius=radius,
                    limit=8,
                ):
                    item = self._candidate_from_ai_map_result(raw_item, lat=lat, lng=lng)
                    key = (str(item.get("name") or "").strip(), str(item.get("address") or "").strip())
                    if key in seen:
                        continue
                    seen.add(key)
                    candidates.append(item)
                if len(candidates) >= 4:
                    return candidates[:8]
            coord_text = f"{lat:.6f},{lng:.6f}"
            for raw_item in self.place_client.nearby_service(
                location=coord_text,
                service_type=search_type,
                radius=radius,
                limit=8,
            ):
                item = self._candidate_from_place_result(raw_item, lat=lat, lng=lng)
                key = (str(item.get("name") or "").strip(), str(item.get("address") or "").strip())
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(item)
            if len(candidates) >= 4:
                return candidates[:8]

        for query in self._queries_for(search_type, question):
            for item in self._search_place_api(query=query, anchor=anchor, lat=lat, lng=lng, radius=radius):
                key = (str(item.get("name") or "").strip(), str(item.get("address") or "").strip())
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(item)
            if len(candidates) >= 6:
                break

        if len(candidates) < 3:
            for query in self._queries_for(search_type, question)[:2]:
                for item in self._search_mcp_hits(query=query, anchor=anchor, lat=lat, lng=lng, radius=radius):
                    key = (str(item.get("name") or "").strip(), str(item.get("address") or "").strip())
                    if key in seen:
                        continue
                    seen.add(key)
                    candidates.append(item)
                if len(candidates) >= 6:
                    break
        return candidates[:8]

    def _queries_for(self, search_type: str, question: str) -> list[str]:
        queries = list(self._QUERY_MAP.get(search_type, self._QUERY_MAP["facility"]))
        normalized = self.place_client.normalize_query(question)
        if normalized and normalized not in queries:
            queries.append(normalized)
        clean_question = re.sub(r"[，。！？!?]+", "", question).strip()
        if clean_question and len(clean_question) <= 24 and clean_question not in queries:
            queries.append(clean_question)
        return queries[:4]

    def _filter_candidates_for_type(
        self,
        candidates: list[dict[str, Any]],
        *,
        search_type: str,
    ) -> list[dict[str, Any]]:
        if search_type != "toilet":
            return candidates
        positives: list[dict[str, Any]] = []
        filtered: list[dict[str, Any]] = []
        positive_terms = ("厕所", "洗手间", "卫生间", "公厕")
        excluded_terms = ("卫生室", "门诊", "诊所", "医院", "医务室")
        for candidate in candidates:
            haystack = " ".join(
                [
                    str(candidate.get("name") or "").strip(),
                    str(candidate.get("address") or "").strip(),
                    " ".join(str(item) for item in candidate.get("tags") or []),
                ]
            )
            if any(term in haystack for term in excluded_terms) and not any(term in haystack for term in positive_terms):
                continue
            filtered.append(candidate)
            if any(term in haystack for term in positive_terms):
                positives.append(candidate)
        return positives or filtered

    def _search_place_api(
        self,
        *,
        query: str,
        anchor: str,
        lat: float | None,
        lng: float | None,
        radius: int,
    ) -> list[dict[str, Any]]:
        if not self.place_client.enabled:
            return []

        payload_items = self.place_client.search_raw(
            query=query,
            region=anchor or DEFAULT_CITY,
            lat=lat,
            lng=lng,
            radius=radius,
            limit=8,
        )
        results: list[dict[str, Any]] = []
        for item in payload_items:
            results.append(self._candidate_from_place_result(item, lat=lat, lng=lng))
        return [item for item in results if str(item.get("name") or "").strip()]

    def _candidate_from_ai_map_result(
        self,
        item: dict[str, Any],
        *,
        lat: float | None,
        lng: float | None,
    ) -> dict[str, Any]:
        location = item.get("location") or {}
        poi_lat = self._to_float(location.get("lat"))
        poi_lng = self._to_float(location.get("lng"))
        distance = self._to_float(item.get("distance"))
        if distance is None and lat is not None and lng is not None and poi_lat is not None and poi_lng is not None:
            distance = int(self._distance_meters(lat, lng, poi_lat, poi_lng))
        tag_text = " ".join(
            part
            for part in [str(item.get("tag") or "").strip(), str(item.get("type") or "").strip()]
            if part
        )
        return {
            "name": str(item.get("name") or "").strip(),
            "address": str(item.get("address") or "").strip(),
            "distance_meters": distance,
            "lat": poi_lat,
            "lng": poi_lng,
            "tags": self._tags_from_text(
                " ".join(
                    part
                    for part in [
                        str(item.get("name") or "").strip(),
                        str(item.get("address") or "").strip(),
                        tag_text,
                    ]
                    if part
                )
            ),
            "source": "amap_ai_map",
        }

    def _candidate_from_place_result(
        self,
        item: dict[str, Any],
        *,
        lat: float | None,
        lng: float | None,
    ) -> dict[str, Any]:
        location = item.get("location") or {}
        poi_lat = self._to_float(location.get("lat"))
        poi_lng = self._to_float(location.get("lng"))
        distance = None
        if lat is not None and lng is not None and poi_lat is not None and poi_lng is not None:
            distance = int(self._distance_meters(lat, lng, poi_lat, poi_lng))
        detail = item.get("detail_info") or {}
        tag_text = " ".join(
            part for part in [str(detail.get("tag") or "").strip(), str(item.get("area") or "").strip()] if part
        )
        return {
            "name": str(item.get("name") or "").strip(),
            "address": str(item.get("address") or "").strip(),
            "distance_meters": distance,
            "lat": poi_lat,
            "lng": poi_lng,
            "tags": self._tags_from_text(
                " ".join(
                    part
                    for part in [
                        str(item.get("name") or "").strip(),
                        str(item.get("address") or "").strip(),
                        tag_text,
                    ]
                    if part
                )
            ),
            "source": "amap_place_search",
        }

    def _search_mcp_hits(
        self,
        *,
        query: str,
        anchor: str,
        lat: float | None,
        lng: float | None,
        radius: int,
    ) -> list[dict[str, Any]]:
        hits = self.amap_service_client.search_places(
            query=query,
            anchor=anchor,
            lat=lat,
            lng=lng,
            region=anchor,
            radius=radius,
            limit=5,
        )
        return [
            {
                "name": str(hit.title or "").strip(),
                "address": str(hit.snippet or "").strip(),
                "distance_meters": None,
                "lat": None,
                "lng": None,
                "tags": self._tags_from_text(" ".join(part for part in [hit.title, hit.snippet] if part)),
                "source": str(hit.source or "amap_place_search"),
            }
            for hit in hits
        ]

    def _rank_candidates(
        self,
        candidates: list[dict[str, Any]],
        *,
        search_type: str,
        question: str,
    ) -> list[dict[str, Any]]:
        ranked: list[dict[str, Any]] = []
        for candidate in candidates:
            distance = self._to_float(candidate.get("distance_meters"))
            score = 58.0
            reasons: list[str] = []
            if distance is not None:
                score += max(0.0, 34.0 - min(distance / 30.0, 34.0))
                reasons.append(f"距离约{int(distance)}米")
            else:
                score += 10.0
            tags = list(candidate.get("tags") or [])
            match_bonus = self._match_bonus(search_type, question, candidate, tags)
            score += match_bonus
            if match_bonus > 0:
                reasons.append("匹配设施类型更准确")
            if "无障碍" in question and "无障碍" in tags:
                score += 10.0
                reasons.append("更适合无障碍需求")
            if any(term in question for term in ("母婴", "婴儿", "带娃")) and "母婴友好" in tags:
                score += 10.0
                reasons.append("更适合带娃场景")
            ranked.append(
                {
                    **candidate,
                    "score": round(score, 2),
                    "rank_reasons": reasons[:3],
                }
            )
        ranked.sort(
            key=lambda item: (
                -float(item.get("score") or 0.0),
                float(item.get("distance_meters") or 999999.0),
                str(item.get("name") or ""),
            )
        )
        return ranked

    def _finalize_candidates(
        self,
        ranked: list[dict[str, Any]],
        *,
        search_type: str,
        anchor: str,
        origin_lat: float | None,
        origin_lng: float | None,
        location_status: LocationStatus,
        resolved_place: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        label = self._label(search_type)
        origin_ref = self._origin_ref(
            anchor=anchor,
            origin_lat=origin_lat,
            origin_lng=origin_lng,
            location_status=location_status,
            resolved_place=resolved_place,
        )
        region = location_status.city or location_status.district or anchor or DEFAULT_CITY
        results: list[dict[str, Any]] = []
        for index, candidate in enumerate(ranked[:5]):
            finalized = dict(candidate)
            finalized["index"] = index
            finalized["display_label"] = label
            finalized["summary"] = self._candidate_summary(candidate, label)
            finalized["deeplink_app_url"] = self._candidate_deeplink(
                candidate,
                origin_ref=origin_ref,
                region=region,
            )
            results.append(finalized)
        return results

    def _origin_ref(
        self,
        *,
        anchor: str,
        origin_lat: float | None,
        origin_lng: float | None,
        location_status: LocationStatus,
        resolved_place: dict[str, Any] | None,
    ) -> str:
        if origin_lat is not None and origin_lng is not None:
            return f"{origin_lat:.6f},{origin_lng:.6f}"
        if isinstance(resolved_place, dict):
            coord_text = str(resolved_place.get("coord_text") or "").strip()
            if coord_text:
                return coord_text
        coord_text = location_status.coord_text()
        if coord_text:
            return coord_text
        return anchor or location_status.search_anchor or location_status.display_name or DEFAULT_CITY

    def _candidate_summary(self, candidate: dict[str, Any], label: str) -> str:
        distance = self._to_float(candidate.get("distance_meters"))
        parts = [str(candidate.get("name") or "").strip() or label]
        if distance is not None:
            parts.append(f"约 {int(distance)} 米")
        address = str(candidate.get("address") or "").strip()
        if address:
            parts.append(address)
        return " | ".join(parts)

    def _candidate_deeplink(
        self,
        candidate: dict[str, Any],
        *,
        origin_ref: str,
        region: str,
    ) -> str:
        destination = self._candidate_destination_ref(candidate)
        if not origin_ref or not destination:
            return ""

        def parse_coord(value: str) -> tuple[float, float] | None:
            try:
                left, right = str(value or "").split(",", 1)
                lat, lng = float(left.strip()), float(right.strip())
                if -90 <= lat <= 90 and -180 <= lng <= 180:
                    return lat, lng
            except (TypeError, ValueError):
                return None
            return None

        origin_coord = parse_coord(origin_ref)
        dest_coord = parse_coord(destination)
        if origin_coord is None or dest_coord is None:
            return ""
        params = {
            "from": f"{origin_coord[1]:.6f},{origin_coord[0]:.6f},起点",
            "to": f"{dest_coord[1]:.6f},{dest_coord[0]:.6f},终点",
            "mode": "walk",
            "policy": "1",
            "src": "SightSage",
            "coordinate": "gaode",
            "callnative": "1",
        }
        return "https://uri.amap.com/navigation?" + urllib.parse.urlencode(params)

    def _candidate_destination_ref(self, candidate: dict[str, Any]) -> str:
        lat = self._to_float(candidate.get("lat"))
        lng = self._to_float(candidate.get("lng"))
        if lat is not None and lng is not None:
            return f"{lat:.6f},{lng:.6f}"
        for value in (candidate.get("name"), candidate.get("address")):
            clean = str(value or "").strip()
            if clean:
                return clean
        return ""

    def _match_bonus(
        self,
        search_type: str,
        question: str,
        candidate: dict[str, Any],
        tags: list[str],
    ) -> float:
        haystack = " ".join(
            [
                str(candidate.get("name") or ""),
                str(candidate.get("address") or ""),
                " ".join(tags),
                question,
            ]
        )
        direct_terms = self._QUERY_MAP.get(search_type, ())
        bonus = 0.0
        if any(term in haystack for term in direct_terms):
            bonus += 12.0
        if search_type == "parking" and any(term in haystack for term in ("车位", "停车")):
            bonus += 5.0
        if search_type == "visitor_center" and any(term in haystack for term in ("服务", "咨询")):
            bonus += 4.0
        if search_type == "toilet" and any(term in haystack for term in ("无障碍", "室内")):
            bonus += 3.0
        return bonus

    def _message(self, *, search_type: str, ranked: list[dict[str, Any]], anchor: str) -> str:
        label = self._label(search_type)
        approximate = any(bool(item.get("approximate")) for item in ranked[:1])
        if approximate:
            lines = [f"现场 {label} 的实时 POI 暂时不稳定，我先给你一个保守找法："]
        else:
            lines = [f"我先帮你整理了 {anchor} 附近更合适的{label}："]
        for index, item in enumerate(ranked[:3], start=1):
            distance = self._to_float(item.get("distance_meters"))
            distance_text = f"约 {int(distance)} 米" if distance is not None else "距离待确认"
            address = str(item.get("address") or "").strip()
            reasons = "，".join(str(reason) for reason in item.get("rank_reasons") or [] if str(reason).strip())
            parts = [f"{index}. {item.get('name') or label}", distance_text]
            if address:
                parts.append(address)
            if reasons:
                parts.append(reasons)
            lines.append("，".join(parts))
        if approximate:
            lines.append(self._heuristic_hint(search_type))
            lines.append(f"这不是高德地图实时查到的精确设施点位。如果你现在就需要最准确结果，建议直接打开高德地图搜索「{self._label(search_type)}」。")
        lines.append("如果你愿意，我还可以继续帮你看怎么走过去。")
        return "\n".join(lines)

    def _suggestions(self, search_type: str, anchor: str) -> list[str]:
        if search_type == "toilet":
            return [f"{anchor or '这里'}附近还有没有游客中心？", f"从这里去最近的出口怎么走？"]
        if search_type == "parking":
            return [f"{anchor or '这里'}哪个出口离停车场更近？", "现在路况怎么样？"]
        return [f"{anchor or '这里'}附近还有什么吃的？", f"从这里去游客中心怎么走？"]

    def _tags_from_text(self, text: str) -> list[str]:
        mapping = (
            ("无障碍", "无障碍"),
            ("母婴", "母婴友好"),
            ("亲子", "亲子友好"),
            ("室内", "室内"),
            ("停车", "停车"),
            ("服务台", "服务"),
            ("咨询", "咨询"),
            ("游客中心", "游客中心"),
        )
        tags: list[str] = []
        for token, label in mapping:
            if token in text and label not in tags:
                tags.append(label)
        return tags

    def _radius_for(self, search_type: str, question: str) -> int:
        del question
        radii = {
            "toilet": 3000,
            "restaurant": 3000,
            "parking": 3000,
            "exit": 3000,
            "visitor_center": 3000,
            "medical": 3000,
            "rest_area": 3000,
            "mother_baby": 3000,
            "charging": 3000,
            "water": 3000,
            "facility": 3000,
        }
        return radii.get(search_type, 3000)

    def _heuristic_candidates(self, search_type: str) -> list[dict[str, Any]]:
        heuristic: dict[str, list[dict[str, Any]]] = {
            "toilet": [
                {"name": "游客中心洗手间", "distance_meters": 220, "address": "优先查看游客中心、服务台或室内休息区一带", "tags": ["室内", "无障碍"], "source": "heuristic_facility_layout", "approximate": True},
                {"name": "主入口/东门洗手间", "distance_meters": 360, "address": "沿主通道、闸机或入口两侧优先找", "tags": ["主通道"], "source": "heuristic_facility_layout", "approximate": True},
                {"name": "停车场一侧公共卫生间", "distance_meters": 520, "address": "如果你在园区外围，优先看停车区边缘", "tags": ["外围"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "parking": [
                {"name": "主停车场", "distance_meters": 260, "address": "优先查看主入口或园区外围导览牌", "tags": ["外围"], "source": "heuristic_facility_layout", "approximate": True},
                {"name": "东门停车区", "distance_meters": 420, "address": "如果你靠近东门或次入口，可先往那边找", "tags": ["入口"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "visitor_center": [
                {"name": "游客中心/咨询台", "distance_meters": 200, "address": "通常靠近主入口、检票区或核心服务区", "tags": ["服务", "咨询"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "exit": [
                {"name": "主入口/主出口", "distance_meters": 280, "address": "优先沿主通道、票务区或导览牌方向走", "tags": ["入口"], "source": "heuristic_facility_layout", "approximate": True},
                {"name": "东门/侧门出口", "distance_meters": 480, "address": "如果你在园区边缘，可留意侧门或停车区一侧", "tags": ["侧门"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "medical": [
                {"name": "游客中心医务点", "distance_meters": 240, "address": "优先联系游客中心、服务台或现场工作人员", "tags": ["服务"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "rest_area": [
                {"name": "游客中心休息区", "distance_meters": 210, "address": "室内服务区通常更容易先找到休息点", "tags": ["室内"], "source": "heuristic_facility_layout", "approximate": True},
                {"name": "主通道长椅区", "distance_meters": 320, "address": "沿主通道、景区导览牌附近多留意", "tags": ["主通道"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "mother_baby": [
                {"name": "游客中心母婴室", "distance_meters": 220, "address": "优先查看游客中心、服务台或大型室内服务区", "tags": ["母婴友好", "室内"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "charging": [
                {"name": "游客中心充电点", "distance_meters": 220, "address": "优先查看游客中心、服务台或自动售卖机附近", "tags": ["室内"], "source": "heuristic_facility_layout", "approximate": True},
            ],
            "water": [
                {"name": "游客中心饮水点", "distance_meters": 220, "address": "优先查看游客中心、服务台或室内休息区", "tags": ["室内"], "source": "heuristic_facility_layout", "approximate": True},
                {"name": "主入口售卖点", "distance_meters": 360, "address": "如果找不到直饮水，可先看售卖机或便利点", "tags": ["入口"], "source": "heuristic_facility_layout", "approximate": True},
            ],
        }
        return list(heuristic.get(search_type) or [])

    def _heuristic_hint(self, search_type: str) -> str:
        hints = {
            "toilet": "我暂时没查到当前位置附近的高德地图实时厕所 POI。优先顺着主通道往游客中心、服务台、主入口方向找，通常这些位置最容易先找到洗手间。",
            "parking": "我暂时没查到当前位置附近的高德地图实时停车场 POI。如果你是准备离园或找车，先往主入口、外侧道路和导览牌集中的方向看。",
            "visitor_center": "我暂时没查到当前位置附近的高德地图实时游客中心 POI。游客中心通常靠近主入口、检票口、导览牌或服务台最集中的区域。",
            "exit": "我暂时没查到当前位置附近的高德地图实时出口 POI。先看导览牌和主通道，出口一般会和检票区、停车区或外侧道路方向一致。",
            "medical": "我暂时没查到当前位置附近的高德地图实时医务点 POI。如果是身体不适或受伤，优先直接找工作人员，不要只靠地图搜索。",
        }
        return hints.get(search_type, "我暂时没查到当前位置附近的高德地图实时设施 POI。如果现场电子地图没有刷新，优先沿主通道、游客中心和主入口一带排查。")

    def _label(self, search_type: str) -> str:
        labels = {
            "toilet": "厕所/洗手间",
            "restaurant": "餐饮点",
            "parking": "停车场",
            "exit": "出口",
            "visitor_center": "游客中心",
            "medical": "医务点",
            "rest_area": "休息点",
            "mother_baby": "母婴室",
            "charging": "充电点",
            "water": "饮水点",
            "facility": "服务设施",
        }
        return labels.get(search_type, "服务设施")

    def _distance_meters(self, lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        radius = 6371000.0
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        d_phi = math.radians(lat2 - lat1)
        d_lambda = math.radians(lng2 - lng1)
        a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
        return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def _to_float(self, value: Any) -> float | None:
        try:
            if value in (None, ""):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None


class NearbySearchTool:
    name = "nearby_search_tool"

    def __init__(self) -> None:
        self.amap_service_client = AmapServiceClient()
        self.place_client = AmapPlaceClient()
        self.web_client = GenericWebSearchClient()
        self.answer_client = OpenAICompatibleAnswerClient()
        self.composer = ScenicRecommendationComposer()

    def run(
        self,
        question: str,
        location_status: LocationStatus,
        resolved_place: dict[str, Any] | None = None,
        query_variants: list[str] | None = None,
        search_mode: str = "auto",
    ) -> ToolResult:
        resolved_place = resolved_place if isinstance(resolved_place, dict) else {}
        anchor = self._anchor_for_query(location_status, resolved_place=resolved_place, question=question)
        scenic_discovery = self._is_scenic_discovery(question)
        resolved_type = str(resolved_place.get("place_type") or "").strip().lower()
        query_anchor_search = str(location_status.source or "").strip() == "query_anchor"
        if resolved_place and resolved_type not in {"current_location", "internal_poi"}:
            query_anchor_search = True
        resolved_lat = self._resolved_float(resolved_place.get("lat"))
        resolved_lng = self._resolved_float(resolved_place.get("lng"))
        has_coordinates = (
            (resolved_lat is not None and resolved_lng is not None)
            or (location_status.lat is not None and location_status.lng is not None)
        )
        effective_lat = resolved_lat if resolved_lat is not None else location_status.lat
        effective_lng = resolved_lng if resolved_lng is not None else location_status.lng
        current_location_search = not query_anchor_search and has_coordinates
        search_radius = NEARBY_SEARCH_RADIUS_METERS if current_location_search else None
        region = (
            str(resolved_place.get("parent_place") or "").strip()
            or location_status.city
            if scenic_discovery and location_status.city
            else location_status.district
            or location_status.city
            or location_status.province
            or str(resolved_place.get("search_anchor") or "").strip()
            or location_status.search_anchor
            or anchor
        )
        precise_fact_query = self._looks_like_precise_fact_query(question)
        requested_count = self._extract_requested_count(question)
        target_hit_count = max(3, min((requested_count or 4) if scenic_discovery else (requested_count or 3), 6))
        place_query_limit = 1 if current_location_search else 3
        if not anchor:
            return ToolResult(self.name, False, "当前还没有可用的位置锚点，暂时无法做附近检索。")

        mcp_status = self.amap_service_client.status_payload()
        place_queries = self._build_place_queries(question, query_variants=query_variants)

        mcp_hits: list[SearchHit] = []
        if not current_location_search:
            for place_query in place_queries[:place_query_limit]:
                mcp_hits.extend(
                    self.amap_service_client.search_places(
                        query=place_query,
                        anchor=anchor,
                        lat=effective_lat,
                        lng=effective_lng,
                        region=region,
                        radius=search_radius,
                        limit=min(target_hit_count, 4),
                    )
                )
                if len(_dedupe_hits(mcp_hits, limit=target_hit_count)) >= target_hit_count:
                    break

        place_hits = self._search_place_hits(
            anchor=anchor,
            queries=place_queries[:place_query_limit],
            lat=effective_lat,
            lng=effective_lng,
            region=region,
            use_location=current_location_search,
            radius=search_radius,
            target_hit_count=target_hit_count,
        )
        if scenic_discovery and len(place_hits) < 3 and not current_location_search:
            place_hits.extend(
                self._search_place_hits(
                    anchor=anchor,
                    queries=self._regional_queries(place_queries),
                    lat=effective_lat,
                    lng=effective_lng,
                    region=region,
                    use_location=False,
                    radius=None,
                    target_hit_count=target_hit_count,
                )
            )
        place_hits = _dedupe_hits(place_hits, limit=max(6, target_hit_count + 1))
        place_status = self.place_client.status_payload()

        enriched_details = self._details_snippet(mcp_hits, anchor=anchor) if query_anchor_search else ""
        if enriched_details and mcp_hits:
            mcp_hits[0] = SearchHit(
                title=mcp_hits[0].title,
                snippet=f"{mcp_hits[0].snippet} / {enriched_details}".strip(" /"),
                source=mcp_hits[0].source,
                url=mcp_hits[0].url,
            )

        web_hits: list[SearchHit] = []
        needs_web_fallback = len(_dedupe_hits(mcp_hits + place_hits, limit=target_hit_count)) < target_hit_count
        force_web_enrichment = (not current_location_search) and query_anchor_search and (
            scenic_discovery or precise_fact_query or requested_count is not None
        )
        if (search_mode == "web_search" and not current_location_search) or force_web_enrichment or (
            needs_web_fallback and not current_location_search
        ):
            web_hits = self._web_fallback_hits(question, location_status, anchor, query_variants=query_variants)

        preferred_hits = _dedupe_hits(mcp_hits + place_hits + web_hits, limit=max(6, target_hit_count + 2))
        if not preferred_hits:
            place_error = str(place_status.get("last_message") or "").strip()
            diagnostics = f" 高德地点检索状态：{place_error}。" if place_error and place_error != "request_failed" else ""
            if current_location_search:
                message = (
                    "我按你当前定位 20km 内暂时没有检索到稳定的相关结果。"
                    f"{diagnostics}如果你愿意，我也可以继续帮你扩大到全城或更大范围。"
                )
            elif query_anchor_search:
                message = (
                    f"围绕「{anchor}」暂时没有检索到稳定结果。"
                    f"{diagnostics}你可以补充更具体的景点名，或者告诉我改成联网搜索。"
                )
            else:
                message = f"围绕「{anchor}」暂时没有检索到稳定结果。{diagnostics}你可以补充更具体的地点名或需求类型。"
            return ToolResult(
                self.name,
                False,
                message,
                data={
                    "search_anchor": anchor,
                    "display_name": location_status.display_name,
                    "amap_mcp_enabled": mcp_status["enabled"],
                    "amap_mcp_active": mcp_status["active"],
                    "amap_mcp_mode": mcp_status["mode"],
                    "amap_place_enabled": self.place_client.enabled,
                    "amap_place_last_status": place_status.get("last_status"),
                    "amap_place_last_message": place_status.get("last_message"),
                    "region": region,
                    "place_queries": place_queries,
                    "search_radius_m": search_radius,
                    "scope": "current_location_20km" if current_location_search else "query_anchor",
                    "results": [],
                },
            )

        structured_recommendation = None
        if scenic_discovery and not precise_fact_query:
            structured_recommendation = self.composer.build_from_hits(
                question,
                preferred_hits,
                anchor="" if current_location_search else anchor,
                current_location_search=current_location_search,
                requested_count=requested_count,
            )
        if structured_recommendation:
            answer_text = self._with_radius_note(structured_recommendation, current_location_search=current_location_search)
            return ToolResult(
                self.name,
                True,
                answer_text,
                data={
                    "search_anchor": anchor,
                    "display_name": location_status.display_name,
                    "amap_mcp_enabled": mcp_status["enabled"],
                    "amap_mcp_active": mcp_status["active"],
                    "amap_mcp_mode": mcp_status["mode"],
                    "amap_place_enabled": self.place_client.enabled,
                    "amap_place_last_status": place_status.get("last_status"),
                    "amap_place_last_message": place_status.get("last_message"),
                    "region": region,
                    "place_queries": place_queries,
                    "search_radius_m": search_radius,
                    "scope": "current_location_20km" if current_location_search else "query_anchor",
                    "results": [hit.__dict__ for hit in preferred_hits[:target_hit_count]],
                    "answer_mode": "structured_location_recommendation",
                },
                sources=_sources_from_hits(
                    preferred_hits,
                    source_type="location_aware_search",
                    limit=min(target_hit_count, 4),
                ),
            )

        source_label = "当前检索"
        if mcp_hits and place_hits:
            source_label = "高德地图 MCP 和地点检索"
        elif mcp_hits and not place_hits and not web_hits:
            source_label = "高德地图 MCP"
        elif place_hits and not web_hits:
            source_label = "高德地点检索"
        elif web_hits and not mcp_hits and not place_hits:
            source_label = "联网搜索"

        if current_location_search:
            title = f"我按你当前定位 20km 内，先整理到这些相关地点，结果主要来自{source_label}："
        elif query_anchor_search:
            title = f"围绕「{anchor}」，我先整理到这些相关地点，结果主要来自{source_label}："
        else:
            title = f"围绕「{anchor}」，我先整理到这些相关信息，结果主要来自{source_label}："
        if _contains_any(question, SERVICE_TERMS) and current_location_search:
            title = f"我按你当前定位 20km 内，先找到这些相关服务点，结果主要来自{source_label}："
        elif _contains_any(question, SERVICE_TERMS):
            title = f"围绕「{anchor}」，我先找到这些相关服务点，结果主要来自{source_label}："

        allow_llm_synthesis = not current_location_search and (query_anchor_search or search_mode == "web_search")
        llm_answer = self.answer_client.answer_from_search(question, preferred_hits) if allow_llm_synthesis else None
        if llm_answer:
            answer_text = self._with_radius_note(llm_answer.text, current_location_search=current_location_search)
            return ToolResult(
                self.name,
                True,
                answer_text,
                data={
                    "search_anchor": anchor,
                    "display_name": location_status.display_name,
                    "amap_mcp_enabled": mcp_status["enabled"],
                    "amap_mcp_active": mcp_status["active"],
                    "amap_mcp_mode": mcp_status["mode"],
                    "amap_place_enabled": self.place_client.enabled,
                    "amap_place_last_status": place_status.get("last_status"),
                    "amap_place_last_message": place_status.get("last_message"),
                    "region": region,
                    "place_queries": place_queries,
                    "search_radius_m": search_radius,
                    "scope": "current_location_20km" if current_location_search else "query_anchor",
                    "results": [hit.__dict__ for hit in preferred_hits[:target_hit_count]],
                    "answer_mode": "llm_location_search_synthesis",
                    "llm_model": llm_answer.model,
                    "llm_status": self.answer_client.config_status,
                },
                sources=_sources_from_hits(
                    preferred_hits,
                    source_type="location_aware_search",
                    limit=min(target_hit_count, 4),
                ),
            )

        message, sources = _summarize_hits(
            preferred_hits,
            title=title,
            source_type="location_aware_search",
            limit=target_hit_count,
        )
        message = self._with_radius_note(message, current_location_search=current_location_search)
        return ToolResult(
            self.name,
            True,
            message,
            data={
                "search_anchor": anchor,
                "display_name": location_status.display_name,
                "amap_mcp_enabled": mcp_status["enabled"],
                "amap_mcp_active": mcp_status["active"],
                "amap_mcp_mode": mcp_status["mode"],
                "amap_place_enabled": self.place_client.enabled,
                "amap_place_last_status": place_status.get("last_status"),
                "amap_place_last_message": place_status.get("last_message"),
                "region": region,
                "place_queries": place_queries,
                "search_radius_m": search_radius,
                "scope": "current_location_20km" if current_location_search else "query_anchor",
                "results": [hit.__dict__ for hit in preferred_hits[:target_hit_count]],
            },
            sources=sources,
        )

    def _anchor_for_query(
        self,
        location_status: LocationStatus,
        *,
        resolved_place: dict[str, Any] | None = None,
        question: str = "",
    ) -> str:
        resolved_place = resolved_place if isinstance(resolved_place, dict) else {}
        for value in (
            resolved_place.get("search_anchor"),
            resolved_place.get("resolved_name"),
            resolved_place.get("parent_place"),
        ):
            clean = str(value or "").strip()
            if clean:
                return clean
        if _contains_any(question, SERVICE_TERMS):
            for value in (location_status.search_anchor, location_status.display_name, location_status.poi, location_status.city):
                clean = str(value or "").strip()
                if clean:
                    return clean
        for value in (location_status.poi, location_status.display_name, location_status.search_anchor, location_status.city):
            clean = str(value or "").strip()
            if clean:
                return clean
        if location_status.lat is not None and location_status.lng is not None:
            geo = self.amap_service_client.reverse_geocode(lat=location_status.lat, lng=location_status.lng)
            address = str(geo.get("address") or geo.get("poi") or "").strip()
            if address:
                return address
        return DEFAULT_CITY

    def _is_scenic_discovery(self, question: str) -> bool:
        scenic_terms = ("景点", "景区", "好玩", "游玩", "玩的地方", "值得去", "值得游玩", "攻略", "一日游", "两日游")
        return any(term in question for term in scenic_terms) and not _contains_any(question, SERVICE_TERMS)

    def _search_place_hits(
        self,
        *,
        anchor: str,
        queries: list[str],
        lat: float | None,
        lng: float | None,
        region: str,
        use_location: bool,
        radius: int | None = None,
        target_hit_count: int = 4,
    ) -> list[SearchHit]:
        hits: list[SearchHit] = []
        effective_queries = queries[:2] if use_location else queries[:4]
        per_query_limit = 3 if use_location else 4
        effective_radius = radius
        if effective_radius is None and any(self._is_scenic_discovery(query) for query in effective_queries):
            effective_radius = NEARBY_SEARCH_RADIUS_METERS
        for place_query in effective_queries:
            hits.extend(
                self.place_client.search(
                    anchor=anchor,
                    question=place_query,
                    lat=lat if use_location else None,
                    lng=lng if use_location else None,
                    region=region,
                    radius=effective_radius,
                    limit=per_query_limit,
                )
            )
            if len(_dedupe_hits(hits, limit=target_hit_count)) >= target_hit_count:
                break
        return hits

    def _resolved_float(self, value: Any) -> float | None:
        try:
            if value in (None, ""):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    def _regional_queries(self, base_queries: list[str]) -> list[str]:
        expanded = list(base_queries)
        for query in ("旅游景点", "景区", "热门景点", "值得去的地方"):
            if query not in expanded:
                expanded.append(query)
        return expanded[:5]

    def _web_fallback_hits(
        self,
        question: str,
        location_status: LocationStatus,
        anchor: str,
        query_variants: list[str] | None = None,
    ) -> list[SearchHit]:
        queries = [f"{anchor} {question}"]
        for place_name in self._extract_named_places(question)[:2]:
            queries.append(f"{anchor} {place_name} {question}")
        for variant in query_variants or []:
            clean = str(variant or "").strip()
            if clean and clean != question:
                queries.append(f"{anchor} {clean}")
        normalized = self.place_client.normalize_query(question)
        city = str(location_status.city or location_status.district or "").strip()
        if self._is_scenic_discovery(question):
            if city:
                queries.append(f"{city} {anchor} 景点推荐")
            queries.append(f"{anchor} 景点推荐")
        elif normalized:
            queries.append(f"{anchor} {normalized}")

        hits: list[SearchHit] = []
        for query in _dedupe_texts(queries, limit=5):
            hits.extend(self.web_client.search(query, limit=4))
            if len(_dedupe_hits(hits, limit=4)) >= 3:
                break
        return _dedupe_hits(hits, limit=5)

    def _with_radius_note(self, message: str, *, current_location_search: bool) -> str:
        clean = str(message or "").strip()
        if not current_location_search:
            return clean
        note = "以上结果按你当前定位 20km 内整理。如果你愿意，我也可以继续帮你扩大到全城或更大范围。"
        if note in clean:
            return clean
        return f"{clean}\n\n{note}" if clean else note

    def _build_place_queries(self, question: str, query_variants: list[str] | None = None) -> list[str]:
        queries: list[str] = []
        for place_name in self._extract_named_places(question):
            if place_name not in queries:
                queries.append(place_name)

        for variant in query_variants or []:
            clean_variant = str(variant or "").strip()
            if not clean_variant:
                continue
            for place_name in self._extract_named_places(clean_variant):
                if place_name not in queries:
                    queries.append(place_name)
            normalized_variant = self.place_client.normalize_query(clean_variant)
            if normalized_variant and normalized_variant not in queries:
                queries.append(normalized_variant)
            if len(clean_variant) <= 24 and clean_variant not in queries:
                queries.append(clean_variant)

        normalized = self.place_client.normalize_query(question)
        if normalized and normalized not in queries:
            queries.append(normalized)

        short_question = re.sub(r"[？?。！!，,]+", "", question).strip()
        short_question = re.sub(
            r"(附近|周边|周围|这里|哪里|哪儿|有什么|有哪些|给我推荐|门票|票价|多少钱|开放时间|营业时间|预约|地址|电话)",
            "",
            short_question,
        ).strip()
        if short_question and len(short_question) <= 24 and short_question not in queries:
            queries.append(short_question)

        if self._is_scenic_discovery(question):
            for query in ("旅游景点", "景区", "热门景点"):
                if query not in queries:
                    queries.append(query)

        deduped: list[str] = []
        seen: set[str] = set()
        for query in queries:
            clean_query = str(query or "").strip()
            if not clean_query or clean_query in seen:
                continue
            seen.add(clean_query)
            deduped.append(clean_query)
        return deduped[:5] or [normalized or "旅游景点"]

    def _extract_named_places(self, question: str) -> list[str]:
        candidates: list[str] = []
        patterns = (
            r"([\u4e00-\u9fa5A-Za-z0-9]{2,18}(?:景区|景点|公园|古镇|古街|博物馆|美术馆|乐园|动物园|植物园|园林|寺|塔|桥|湖|山|江|河|岛|洞))",
            r"([\u4e00-\u9fa5A-Za-z0-9]{2,18})(?:门票|票价|多少钱|开放时间|营业时间|预约|地址|电话)",
        )
        for pattern in patterns:
            for match in re.findall(pattern, question):
                clean = str(match or "").strip(" ，。；：:()（）[]【】")
                clean = re.sub(r"^(给我推荐|帮我推荐|推荐|给我|帮我|看看|想去)", "", clean).strip()
                clean = re.sub(r"(的?\d+个.*|的?[一二两三四五六七八九十]+个.*)$", "", clean).strip()
                clean = clean.rstrip("的")
                if (
                    clean
                    and clean not in candidates
                    and not any(token in clean for token in ("给我", "推荐", "有什么", "有哪些", "地方"))
                    and not re.search(r"[一二两三四五六七八九十\d]+个", clean)
                ):
                    candidates.append(clean)
        return candidates[:4]

    def _details_snippet(self, hits: list[SearchHit], *, anchor: str) -> str:
        if not hits:
            return ""
        details = self.amap_service_client.place_details(place_name=hits[0].title, anchor=anchor)
        parts = [
            str(details.get("summary") or "").strip(),
            str(details.get("address") or "").strip(),
            str(details.get("description") or "").strip(),
        ]
        return " / ".join(part for part in parts if part)[:120]

    def _looks_like_precise_fact_query(self, question: str) -> bool:
        fact_terms = ("门票", "票价", "多少钱", "收费", "开放时间", "营业时间", "预约", "电话", "地址")
        return any(term in question for term in fact_terms)

    def _extract_requested_count(self, question: str) -> int | None:
        digit_match = re.search(r"(\d+)\s*(?:个|处|家)?(?:景点|地方|景区)?", question)
        if digit_match:
            value = int(digit_match.group(1))
            return max(1, min(value, 10))

        chinese_match = re.search(r"([一二两三四五六七八九十])\s*(?:个|处|家)?(?:景点|地方|景区)?", question)
        if chinese_match:
            value = CHINESE_NUMBER_MAP.get(chinese_match.group(1))
            if value:
                return max(1, min(value, 10))
        return None



