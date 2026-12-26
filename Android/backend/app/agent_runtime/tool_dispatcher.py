from __future__ import annotations

import json
from typing import Any

from .config import (
    AGENT_MAX_FACILITY_ROUTE_WORKERS,
    AGENT_MAX_PARALLEL_TOOLS,
    AGENT_RECOMMEND_TOP_K,
    AGENT_RETRIEVE_TOP_K,
    AGENT_ROUTE_RETRIEVE_TOP_K,
    AGENT_TOOL_LLM_MAX_TOKENS,
)
from .llm_contracts import TOOL_DEFINITIONS
from .logging_config import get_agent_logger
from .location import LocationStatus
from .location_helpers import build_simple_location as _build_simple_location
from .tools import ToolResult, ToolSpec


logger = get_agent_logger("tools")


def _amap_deeplink(origin_ref: str, dest_ref: str, mode: str, city: str) -> str:
    """生成高德导航/搜索链接，坐标参数使用 lng,lat。"""
    import urllib.parse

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
    dest_coord = parse_coord(dest_ref)
    if origin_coord is not None and dest_coord is not None:
        mode_map = {"walking": "walk", "driving": "car", "riding": "ride", "transit": "bus"}
        params = {
            "from": f"{origin_coord[1]:.6f},{origin_coord[0]:.6f},起点",
            "to": f"{dest_coord[1]:.6f},{dest_coord[0]:.6f},终点",
            "mode": mode_map.get(mode, "walk"),
            "policy": "1",
            "src": "SightSage",
            "coordinate": "gaode",
            "callnative": "1",
        }
        return "https://uri.amap.com/navigation?" + urllib.parse.urlencode(params)

    params: dict[str, str] = {"keyword": dest_ref or origin_ref, "src": "SightSage"}
    if city and city != "中国":
        params["city"] = city
    return "https://uri.amap.com/search?" + urllib.parse.urlencode(params)


class AgentToolDispatcherMixin:
    def _call_llm_with_tools(
        self,
        messages: list[dict[str, Any]],
        *,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
    ) -> dict[str, Any] | None:
        """调用 LLM 选择工具（优化：max_tokens=512, temperature=0）。"""
        if not self.llm.enabled:
            return None

        payload: dict[str, Any] = {
            "model": self.llm.model,
            "messages": messages,
            "tools": TOOL_DEFINITIONS,
            "tool_choice": "auto",
            "max_tokens": AGENT_TOOL_LLM_MAX_TOKENS,
            "temperature": 0,     # 确定性输出，加速推理
        }
        return self.llm._post_request(payload, timeout_seconds=timeout_seconds, max_retries=max_retries)

    @staticmethod
    def _extract_tool_calls(data: dict[str, Any]) -> list[dict[str, Any]]:
        """从 chat/completions 响应中提取 tool_calls。"""
        choices = data.get("choices") or []
        if not choices:
            return []
        choice = choices[0] if isinstance(choices[0], dict) else {}
        message = choice.get("message") or {}
        tool_calls = message.get("tool_calls") or []
        if isinstance(tool_calls, list) and tool_calls:
            return [tc for tc in tool_calls if isinstance(tc, dict)]
        return []

    @staticmethod
    def _extract_text_from_response(data: dict[str, Any]) -> str:
        """从 chat/completions 响应中提取文本内容。"""
        choices = data.get("choices") or []
        if not choices:
            return ""
        choice = choices[0] if isinstance(choices[0], dict) else {}
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
        return ""

    @staticmethod
    def _build_assistant_message(data: dict[str, Any]) -> dict[str, Any]:
        """从 LLM 响应中提取 assistant 消息（含 tool_calls），用于注入对话历史。"""
        choices = data.get("choices") or []
        if not choices:
            return {"role": "assistant", "content": ""}
        choice = choices[0] if isinstance(choices[0], dict) else {}
        message = choice.get("message") or {}
        # 保留原始结构
        return {
            "role": "assistant",
            "content": message.get("content") or "",
            "tool_calls": message.get("tool_calls") or [],
        }

    # ── 工具执行 ──────────────────────────────────────────────

    def _execute_tool_calls(
        self,
        tool_calls: list[dict[str, Any]],
        location_status: LocationStatus | None = None,
        behavior_profile: dict[str, Any] | None = None,
        session_id: str = "",
    ) -> list[ToolResult]:
        """执行 tool_calls，返回 ToolResult 列表（多工具时并行执行）。

        _dispatch() 可能返回单个 ToolResult 或 ToolResult 列表（如 search_nearby
        自动串联 plan_route），此处统一展平。
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        # 解析所有 tool_calls 的参数
        parsed: list[dict[str, Any]] = []
        for tc in tool_calls:
            func = tc.get("function") or {}
            name = func.get("name", "")
            args = func.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            parsed.append({"name": name, "args": args})

        # 单工具：直接串行，无线程开销
        if len(parsed) <= 1:
            results: list[ToolResult] = []
            for p in parsed:
                logger.debug("_dispatch tool=%s args=%s", p["name"], p["args"])
                result = self._dispatch(
                    p["name"],
                    p["args"],
                    location_status=location_status,
                    behavior_profile=behavior_profile,
                    session_id=session_id,
                )
                if isinstance(result, list):
                    results.extend(result)
                else:
                    results.append(result)
            return results

        # 多工具：并行执行
        logger.debug("_execute_tool_calls: parallel dispatch of %s tools", len(parsed))
        results: list[ToolResult] = []
        with ThreadPoolExecutor(max_workers=min(len(parsed), AGENT_MAX_PARALLEL_TOOLS)) as executor:
            future_map = {}
            for p in parsed:
                future = executor.submit(self._dispatch, p["name"], p["args"], location_status, behavior_profile, session_id)
                future_map[future] = p["name"]

            for future in as_completed(future_map):
                name = future_map[future]
                try:
                    result = future.result(timeout=20)
                    if isinstance(result, list):
                        logger.debug("_dispatch(%s) returned list of %s results", name, len(result))
                        results.extend(result)
                    else:
                        logger.debug("_dispatch(%s) returned: %s ok=%s", name, result.tool, result.ok)
                        results.append(result)
                except Exception as exc:
                    logger.warning("_dispatch(%s) failed: %s", name, exc)
                    results.append(ToolResult(name, False, f"并行执行失败: {exc}"))

        return results

    def _dispatch(
        self,
        name: str,
        args: dict[str, Any],
        location_status: LocationStatus | None = None,
        behavior_profile: dict[str, Any] | None = None,
        session_id: str = "",
    ) -> ToolResult | list[ToolResult]:
        """Dispatch function calls through ToolSpec declarations.

        Tools declare their exposed function name, argument mapping, and runtime
        dependencies in ToolSpec. The dispatcher prepares those dependencies and
        invokes the tool without adding a new branch for every ordinary tool.
        """
        entry = self.registry.get_by_function(name)
        if entry is None:
            return ToolResult(name, False, f"未知工具: {name}")

        spec, tool = entry
        try:
            if spec.handler:
                handler = getattr(self, f"_dispatch_{spec.handler}", None)
                if handler is None:
                    return ToolResult(spec.name, False, f"工具 handler 未实现: {spec.handler}")
                return handler(
                    spec=spec,
                    args=args,
                    location_status=location_status,
                    behavior_profile=behavior_profile,
                    session_id=session_id,
                )

            kwargs, injected = self._build_tool_kwargs(
                spec=spec,
                args=args,
                location_status=location_status,
                behavior_profile=behavior_profile,
                session_id=session_id,
            )
            result = tool.run(**kwargs)
            if (
                spec.name == "scenic_qa_tool"
                and isinstance(result, ToolResult)
                and not result.ok
                and not injected.get("chunks")
            ):
                return self.registry.get("open_web_search_tool").run(
                    question=self._render_spec_query(spec, args) or str(args.get("question") or "")
                )
            return result
        except Exception as exc:
            return ToolResult(spec.name, False, f"工具执行失败: {exc}")

    def _build_tool_kwargs(
        self,
        *,
        spec: ToolSpec,
        args: dict[str, Any],
        location_status: LocationStatus | None,
        behavior_profile: dict[str, Any] | None,
        session_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        kwargs: dict[str, Any] = dict(spec.default_kwargs)
        injected: dict[str, Any] = {}

        query = self._render_spec_query(spec, args)
        for target, source in spec.argument_aliases.items():
            kwargs[target] = self._resolve_argument_alias(source, args, query)

        if "chunks" in spec.dependencies:
            top_k = AGENT_RECOMMEND_TOP_K if spec.name == "recommend_tool" else AGENT_RETRIEVE_TOP_K
            chunks = self.retriever.retrieve(query, top_k=top_k) if query else []
            kwargs["chunks"] = chunks
            injected["chunks"] = chunks

        if "behavior_profile" in spec.dependencies:
            if spec.name == "profile_tool":
                kwargs["profile"] = behavior_profile
            else:
                kwargs["profile"] = behavior_profile

        if "context" in spec.dependencies:
            kwargs["context"] = self.context_store.load(session_id) if session_id else {}

        if "session_id" in spec.dependencies:
            kwargs["session_id"] = session_id

        if "location_status" in spec.dependencies:
            hint = str(args.get(spec.location_arg or "location") or "")
            kwargs["location_status"] = self._best_location_status(location_status, hint)

        if "weather_date" in spec.dependencies:
            kwargs["date_hint"] = self._extract_weather_date(args)

        return kwargs, injected

    def _render_spec_query(self, spec: ToolSpec, args: dict[str, Any]) -> str:
        if spec.chunk_query:
            try:
                query = spec.chunk_query.format(**{key: str(value or "") for key, value in args.items()})
            except Exception:
                query = " ".join(str(value or "") for value in args.values())
        else:
            query = str(args.get("question") or args.get("query") or args.get("location") or "").strip()
        query = " ".join(query.split())
        if not query and spec.name == "recommend_tool":
            query = "本地景点推荐"
        return query

    @staticmethod
    def _resolve_argument_alias(source: str, args: dict[str, Any], rendered_query: str) -> Any:
        if source == "_empty":
            return ""
        if source == "_none":
            return None
        if source == "_query":
            return rendered_query
        return args.get(source)

    def _best_location_status(self, location_status: LocationStatus | None, hint: str) -> LocationStatus:
        if location_status and location_status.usable:
            return location_status
        return _build_simple_location(
            hint or self._default_location_name(),
            default_city=self._default_city_name(),
        )

    @staticmethod
    def _extract_weather_date(args: dict[str, Any]) -> str:
        text = str(args)
        if any(w in text for w in ("明天", "明日")):
            return "tomorrow"
        if any(w in text for w in ("昨天", "昨日")):
            return "yesterday"
        if any(w in text for w in ("这几天", "这周", "一周", "最近几天")):
            return "multi_day"
        return ""

    def _dispatch_search_nearby(
        self,
        *,
        spec: ToolSpec,
        args: dict[str, Any],
        location_status: LocationStatus | None,
        behavior_profile: dict[str, Any] | None,
        session_id: str,
    ) -> ToolResult | list[ToolResult]:
        loc_hint = args.get("location", "")
        facility_type = args.get("facility_type", "")
        query = f"{loc_hint} {facility_type}".strip()
        loc = self._best_location_status(location_status, str(loc_hint or ""))
        fr = self.registry.get("facility_poi_tool").run(question=query, session_id=session_id, location_status=loc)
        if fr.ok:
            if bool(args.get("include_route")):
                route_result = self._plan_route_to_facility(fr, loc, str(loc_hint or ""), query)
                if route_result is not None:
                    return [fr, route_result]
            return fr
        if isinstance(fr.data, dict) and fr.data.get("results"):
            return fr
        nr = self.registry.get("nearby_search_tool").run(question=query, location_status=loc)
        if nr.ok:
            return nr
        return fr if fr.message else nr

    def _dispatch_plan_route(
        self,
        *,
        spec: ToolSpec,
        args: dict[str, Any],
        location_status: LocationStatus | None,
        behavior_profile: dict[str, Any] | None,
        session_id: str,
    ) -> ToolResult:
        origin = args.get("origin", "")
        destination = args.get("destination", "")
        mode = args.get("mode", "transit")
        query = f"从{origin}到{destination} {mode}"
        loc = self._best_location_status(location_status, str(origin or ""))
        chunks = self.retriever.retrieve(str(destination or ""), top_k=AGENT_ROUTE_RETRIEVE_TOP_K)
        route_result = self.registry.get("route_tool").run(
            question=query,
            location_status=loc,
            chunks=chunks,
            location=None,
        )
        if route_result.ok:
            route_payload = route_result.data.get("route") if isinstance(route_result.data, dict) else None
            already_arrived = bool(route_result.data.get("already_arrived")) if isinstance(route_result.data, dict) else False
            if isinstance(route_payload, dict):
                already_arrived = already_arrived or bool(route_payload.get("already_arrived"))
            if not already_arrived:
                personalize_result = self.registry.get("route_personalize_tool").run(
                    route_result=route_result,
                    question=query,
                    profile=behavior_profile,
                )
                if personalize_result.ok:
                    selected_option = personalize_result.data.get("selected_option")
                    if isinstance(route_payload, dict) and isinstance(selected_option, dict):
                        route_payload["selected_option"] = selected_option
                        route_payload["selected_mode"] = str(selected_option.get("mode") or "")
                        route_payload["mode"] = str(selected_option.get("mode") or route_payload.get("mode") or "")
                        route_payload["tts_tips"] = str(selected_option.get("summary") or route_payload.get("tts_tips") or "")
                        route_payload["deeplink_app_url"] = str(
                            selected_option.get("deeplink_app_url") or route_payload.get("deeplink_app_url") or ""
                        )
                        route_payload["distance_meters"] = selected_option.get("distance_meters")
                        route_payload["duration_seconds"] = selected_option.get("duration_seconds")
                        route_payload["steps"] = list(selected_option.get("steps") or route_payload.get("steps") or [])
                        route_payload["personalization_score"] = selected_option.get("personalization_score")
                        route_payload["personalization_reasons"] = list(selected_option.get("personalization_reasons") or [])
                        route_payload["ranked_options"] = list(personalize_result.data.get("ranked_options") or [])
                        if selected_option.get("price") not in (None, ""):
                            route_payload["price"] = selected_option.get("price")
                        if selected_option.get("toll") not in (None, ""):
                            route_payload["toll"] = selected_option.get("toll")
                    route_result.message = personalize_result.message or route_result.message
                from concurrent.futures import ThreadPoolExecutor as _FutExec2, TimeoutError as _FutTimeout2
                _enrich_exec2 = _FutExec2(max_workers=1)
                try:
                    _enrich_fut2 = _enrich_exec2.submit(
                        self.registry.get("route_tool").enrich_selected_real_routes,
                        route_result=route_result,
                        question=query,
                        profile=behavior_profile,
                    )
                    try:
                        real_route_result = _enrich_fut2.result(timeout=5.0)
                        if real_route_result and real_route_result.ok:
                            route_result.message = real_route_result.message or route_result.message
                    except _FutTimeout2:
                        pass
                finally:
                    _enrich_exec2.shutdown(wait=False, cancel_futures=True)
        if not route_result.ok:
            fallback = self.registry.get("open_web_search_tool").run(
                question=f"从{origin}到{destination}怎么走 {mode}",
            )
            fallback.tool = "route_tool"
            return fallback
        return route_result


    # ── B4.6: 设施搜索自动串联路线规划（多候选 + 四模式） ─────────

    # 四模式定义（内部 mode → 显示标签）
    _FACILITY_ROUTE_MODES: list[tuple[str, str]] = [
        ("walking", "步行"),
        ("riding", "骑行"),
        ("driving", "驾车"),
        ("transit", "公交/地铁"),
    ]

    @staticmethod
    def _smart_route_modes(distance_meters: float | None) -> list[tuple[str, str]]:
        """根据距离智能选择出行模式，减少不必要的 API 调用。

        规则：骑行和公共交通始终保留；仅步行和驾车根据距离取舍。
        - 距离未知 → 全模式（4 种）
        - < 500m → 步行 + 骑行 + 公交（驾车无意义）
        - < 3000m → 全模式（步行仍可行）
        - >= 3000m → 骑行 + 驾车 + 公交（步行太远）
        """
        if distance_meters is None:
            # 未知距离：全模式，让用户自己选
            return [("walking", "步行"), ("riding", "骑行"), ("driving", "驾车"), ("transit", "公交/地铁")]
        d = float(distance_meters)
        if d < 500:
            # 很近：步行可达，跳过驾车
            return [("walking", "步行"), ("riding", "骑行"), ("transit", "公交/地铁")]
        if d < 3000:
            # 适中：全模式
            return [("walking", "步行"), ("riding", "骑行"), ("driving", "驾车"), ("transit", "公交/地铁")]
        # 较远（>= 3000m）：跳过步行
        return [("riding", "骑行"), ("driving", "驾车"), ("transit", "公交/地铁")]

    @staticmethod
    def _user_preferred_mode(question: str) -> str:
        """从用户问题中提取出行方式偏好，无明确意图时返回空字符串。"""
        q = str(question or "").lower()
        if any(t in q for t in ("公交站", "车站", "地铁站")) and not any(t in q for t in ("坐公交", "坐地铁", "公共交通")):
            return "walking"
        # 步行意图
        if any(t in q for t in ("走过去", "步行去", "走路去", "步行路线", "走到", "走着去", "walking")):
            return "walking"
        # 驾车意图
        if any(t in q for t in ("开车去", "开车", "自驾", "打车去", "打车", "网约车", "出租车", "驾车", "driving")):
            return "driving"
        # 公交意图
        if any(t in q for t in ("公交", "地铁", "坐车去", "公共交通", "通勤", "高铁", "动车", "火车", "transit")):
            return "transit"
        # 骑行意图
        if any(t in q for t in ("骑车去", "骑行", "自行车", "电瓶车", "骑过去", "riding")):
            return "riding"
        return ""

    def _plan_route_to_facility(
        self,
        facility_result: ToolResult,
        location_status: LocationStatus,
        origin_hint: str = "",
        question: str = "",
    ) -> ToolResult | None:
        """B4.6: 为 search_nearby 结果生成多候选 + 四模式路线。

        - 提取 top 2-3 个设施
        - 每个设施并行请求 4 种出行方式（步行/骑行/驾车/公交）
        - 生成高德地图 deeplink_app_url 供外部导航跳转
        - ThreadPoolExecutor 并行所有 API 调用（最多 12 个并发）
        """
        import time as _time
        import urllib.parse
        from concurrent.futures import ThreadPoolExecutor, as_completed

        _t0 = _time.time()

        data = facility_result.data if isinstance(facility_result.data, dict) else {}
        results = data.get("results") or data.get("top_candidates") or []
        if not results:
            logger.debug("_plan_route_to_facility: no facilities found")
            return None

        # ── 提取 top 2-3 设施 ──
        facilities: list[dict[str, Any]] = []
        for r in results[:3]:
            name = str(r.get("name") or "").strip()
            if not name:
                continue
            facilities.append({
                "name": name,
                "lat": r.get("lat"),
                "lng": r.get("lng"),
                "address": str(r.get("address") or "").strip(),
                "distance_meters": r.get("distance_meters"),
            })
        if not facilities:
            logger.debug("_plan_route_to_facility: no valid facility names")
            return None

        # ── 用户位置 ──
        origin_lat = location_status.lat
        origin_lng = location_status.lng
        origin_text = location_status.display_name or location_status.search_anchor or "我的位置"
        if not origin_lat or not origin_lng:
            logger.debug("_plan_route_to_facility: no origin GPS, skipping route")
            return None

        origin_ref = f"{origin_lat},{origin_lng}"
        route_tool = self.registry.get("route_tool")
        map_client = route_tool.amap_service_client
        city = location_status.city or self._default_city_name()

        # ── 设施类型标签（用于 destination 字段） ──
        search_type = str(data.get("search_type") or "")
        display_label = str(data.get("display_label") or "")
        facility_category = display_label or search_type or "设施"
        if facility_category.endswith("POI"):
            facility_category = facility_category[:-3]

        logger.debug(
            "_plan_route_to_facility: %s facilities x %s modes",
            len(facilities),
            len(self._FACILITY_ROUTE_MODES),
        )

        user_mode = self._user_preferred_mode(question) or "walking"
        label_map = {"walking": "步行", "riding": "骑行", "driving": "驾车", "transit": "公交/地铁"}
        mode_label = label_map.get(user_mode, "步行")
        candidates: list[dict[str, Any]] = []
        for fi, facility in enumerate(facilities):
            dest_ref = f"{facility['lat']},{facility['lng']}" if facility.get("lat") and facility.get("lng") else facility["name"]
            deeplink_url = _amap_deeplink(origin_ref, dest_ref, user_mode, city)
            dist_meters = facility.get("distance_meters")
            dist_text = f"约{int(dist_meters)}米" if dist_meters else "距离以地图导航为准"
            polyline_points: list[list[float]] = []
            real_distance_m: int | None = None
            real_duration_s: int | None = None
            real_steps: list[dict[str, Any]] = []
            is_live_route = False
            if fi == 0:
                place_client = getattr(route_tool, "place_client", None)
                if place_client:
                    try:
                        real_options = place_client.directions_route_options(
                            origin=origin_ref,
                            destination=dest_ref,
                            mode=user_mode,
                            city=city,
                            limit=1,
                        )
                    except Exception:
                        real_options = []
                    if real_options:
                        real_option = real_options[0]
                        polyline_points = list(real_option.get("polyline_points") or [])
                        real_distance_m = real_option.get("distance_meters")
                        real_duration_s = real_option.get("duration_seconds")
                        real_steps = list(real_option.get("steps") or [])
                        is_live_route = bool(polyline_points)
            try:
                dest_lat = float(facility["lat"]) if facility.get("lat") is not None else None
                dest_lng = float(facility["lng"]) if facility.get("lng") is not None else None
                if not polyline_points and dest_lat is not None and dest_lng is not None:
                    polyline_points = [[float(origin_lat), float(origin_lng)], [dest_lat, dest_lng]]
            except (TypeError, ValueError):
                polyline_points = []
            final_distance_m = int(real_distance_m) if real_distance_m else (int(dist_meters) if dist_meters else None)
            final_duration_s = int(real_duration_s) if real_duration_s else None
            final_dist_text = (
                f"约{final_distance_m / 1000:.1f}公里"
                if final_distance_m and final_distance_m >= 1000
                else (f"约{final_distance_m}米" if final_distance_m else "距离以地图导航为准")
            )
            if final_duration_s:
                minutes = max(1, round(final_duration_s / 60))
                summary = f"{mode_label}{final_dist_text}可到达{facility['name']}，预计约{minutes}分钟。"
            else:
                summary = f"{mode_label}{final_dist_text}可到达{facility['name']}，可打开地图继续导航。"
            option = {
                "index": 0,
                "mode": user_mode,
                "display_label": mode_label,
                "summary": summary,
                "distance_meters": final_distance_m,
                "duration_seconds": final_duration_s,
                "steps": real_steps or [
                    {"road_name": f"从{origin_text}出发", "distance": 0},
                    {"road_name": f"前往{facility['name']}", "distance": final_distance_m or 0},
                ],
                "deeplink_app_url": deeplink_url,
                "polyline_points": polyline_points,
                "is_live": is_live_route,
                "source": "amap_direction" if is_live_route else "nearby_distance_estimate",
            }
            candidates.append({
                "index": fi,
                "name": facility["name"],
                "address": facility["address"],
                "lat": facility["lat"],
                "lng": facility["lng"],
                "distance_meters": facility["distance_meters"],
                "route_options": [option],
                "selected_option_index": 0,
            })

        if candidates:
            first_candidate = candidates[0]
            first_option = first_candidate["route_options"][0]
            first_name = first_candidate["name"]
            return ToolResult(
                "route_tool",
                True,
                f"找到{len(candidates)}个附近{facility_category}，最近{first_name}，{first_option.get('summary', '')}",
                data={
                    "origin": origin_text,
                    "destination": f"附近{facility_category}",
                    "location": origin_text,
                    "candidates": candidates,
                    "selected_candidate_index": 0,
                    "route": {
                        "route_options": first_candidate["route_options"],
                        "selected_option": first_option,
                        "selected_option_index": 0,
                        "selected_mode": first_option.get("mode", "walking"),
                        "mode": first_option.get("mode", "walking"),
                        "destination_lat": first_candidate.get("lat"),
                        "destination_lng": first_candidate.get("lng"),
                        "destination_address": first_candidate.get("address", ""),
                        "distance_meters": first_option.get("distance_meters"),
                        "duration_seconds": first_option.get("duration_seconds"),
                        "steps": first_option.get("steps", []),
                        "polyline_points": first_option.get("polyline_points", []),
                        "tts_tips": first_option.get("summary", ""),
                        "deeplink_app_url": first_option.get("deeplink_app_url", ""),
                    },
                },
            )

        # ── 单路线拉取函数 ──
        def _fetch_one_route(fi: int, facility: dict, mode_key: str, mode_label: str) -> dict[str, Any]:
            """拉取一个 facility+mode 组合的路线，失败时返回 fallback option。"""
            dest_ref = f"{facility['lat']},{facility['lng']}" if facility.get("lat") and facility.get("lng") else facility["name"]

            # 生成高德地图跳转链接（与 RouteTool._deeplink 同格式）
            deeplink_url = _amap_deeplink(origin_ref, dest_ref, mode_key, city)

            dist_meters = facility.get("distance_meters")

            # ── 尝试实时 API ──
            try:
                route_payload = map_client.directions(
                    origin=origin_ref,
                    destination=dest_ref,
                    city=city,
                    mode=mode_key,
                )
            except Exception as exc:
                logger.debug("_fetch_one_route[%s][%s]: API exception %s", fi, mode_key, exc)
                route_payload = None

            if route_payload:
                route_block = route_payload.get("route") if isinstance(route_payload.get("route"), dict) else {}
                api_distance = route_block.get("distance_meters") or route_block.get("distance") or 0
                api_duration = route_block.get("duration_seconds") or route_block.get("duration") or 0

                # 解析步骤
                steps: list[dict[str, Any]] = []
                steps_raw = route_block.get("steps") or []
                if isinstance(steps_raw, list):
                    for step in steps_raw[:8]:
                        if isinstance(step, dict):
                            steps.append({
                                "road_name": str(step.get("road_name") or step.get("instruction") or step.get("name") or "路线段"),
                                "distance": int(step.get("distance") or 0),
                            })

                # polyline 路径点
                polyline_points = route_block.get("polyline_points") or []

                # ── 方案 A 回退：MCP 无 polyline 时调用 Direction API v2 ──
                if not polyline_points:
                    place_client = getattr(route_tool, "place_client", None)
                    if place_client:
                        try:
                            polyline_points = place_client.directions_polyline(
                                origin=origin_ref,
                                destination=dest_ref,
                                mode=mode_key,
                                city=city,
                            )
                        except Exception:
                            pass  # polyline 回退失败不影响路线结果

                distance_m = int(api_distance) if api_distance else (int(dist_meters) if dist_meters else None)
                duration_s = int(api_duration) if api_duration else None

                # 构建 summary
                summary_parts: list[str] = []
                if distance_m:
                    if distance_m >= 1000:
                        summary_parts.append(f"约{distance_m / 1000:.1f}公里")
                    else:
                        summary_parts.append(f"{distance_m}米")
                if duration_s:
                    mins = max(1, duration_s // 60)
                    summary_parts.append(f"{mode_label}约{mins}分钟")
                summary = "，".join(summary_parts) if summary_parts else f"{mode_label}前往{facility['name']}"

                # API 返回的 deeplink 优先
                api_deeplink = str(route_block.get("deeplink_app_url") or "")
                final_deeplink = api_deeplink if api_deeplink else deeplink_url

                return {
                    "index": -1,  # 后续统一赋值
                    "mode": mode_key,
                    "display_label": mode_label,
                    "summary": summary,
                    "distance_meters": distance_m,
                    "duration_seconds": duration_s,
                    "steps": steps,
                    "deeplink_app_url": final_deeplink,
                    "polyline_points": polyline_points,
                    "is_live": True,
                    "source": "高德地图",
                }

            # ── API 失败 → fallback option ──
            dist_text = f"{int(dist_meters)}米" if dist_meters else "不远"
            return {
                "index": -1,
                "mode": mode_key,
                "display_label": mode_label,
                "summary": f"{mode_label}约{dist_text}即可到达{facility['name']}",
                "distance_meters": int(dist_meters) if dist_meters else None,
                "duration_seconds": None,
                "steps": [],
                "deeplink_app_url": deeplink_url,
                "is_live": False,
                "source": "附近距离估算",
            }

        # ── 并行拉取所有路线（智能模式选择：距离感知） ──
        mode_order: dict[str, int] = {m: i for i, (m, _) in enumerate(self._FACILITY_ROUTE_MODES)}
        facility_options: dict[int, list[dict[str, Any]]] = {i: [] for i in range(len(facilities))}

        # 用户意图感知：如果用户明确指定出行方式，只保留该模式
        user_mode = self._user_preferred_mode(question)
        # 为每个设施计算智能模式列表
        facility_modes: dict[int, list[tuple[str, str]]] = {}
        for fi, facility in enumerate(facilities):
            modes = self._smart_route_modes(facility.get("distance_meters"))
            if user_mode:
                # 用户明确指定模式 → 只保留该模式（如"开车去"→仅 driving）
                modes = [(m, l) for (m, l) in modes if m == user_mode]
                if not modes:
                    # 指定模式不在智能范围内（如 300m 想开车），保留用户选择
                    label_map = {"walking": "步行", "riding": "骑行", "driving": "驾车", "transit": "公交/地铁"}
                    modes = [(user_mode, label_map.get(user_mode, user_mode))]
            facility_modes[fi] = modes
        total_modes = sum(len(modes) for modes in facility_modes.values())

        max_workers = min(total_modes, AGENT_MAX_FACILITY_ROUTE_WORKERS)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map: dict[Any, tuple[int, str]] = {}
            for fi, facility in enumerate(facilities):
                for mode_key, mode_label in facility_modes.get(fi, self._FACILITY_ROUTE_MODES[:2]):
                    future = executor.submit(_fetch_one_route, fi, facility, mode_key, mode_label)
                    future_map[future] = (fi, mode_key)

            for future in as_completed(future_map):
                fi, mode_key = future_map[future]
                try:
                    option = future.result(timeout=15)
                    facility_options[fi].append(option)
                except Exception as exc:
                    logger.debug("_plan_route_to_facility: future failed for facility[%s] mode=%s: %s", fi, mode_key, exc)

        # ── 组装 candidates ──
        candidates: list[dict[str, Any]] = []
        for fi, facility in enumerate(facilities):
            opts = facility_options.get(fi, [])
            # 按 walking→riding→driving→transit 排序
            opts.sort(key=lambda o: mode_order.get(o.get("mode", ""), 99))
            # 统一赋 index
            for oi, opt in enumerate(opts):
                opt["index"] = oi

            candidates.append({
                "index": fi,
                "name": facility["name"],
                "address": facility["address"],
                "lat": facility["lat"],
                "lng": facility["lng"],
                "distance_meters": facility["distance_meters"],
                "route_options": opts,
                "selected_option_index": 0,
            })

        _t1 = _time.time()
        live_count = sum(1 for c in candidates for o in c["route_options"] if o.get("is_live"))
        logger.debug(
            "_plan_route_to_facility: %s candidates x smart modes (%s total), %s live, took %.1fs",
            len(candidates),
            total_modes,
            live_count,
            _t1 - _t0,
        )

        if not candidates:
            return None

        first_candidate = candidates[0]
        first_option = first_candidate["route_options"][0] if first_candidate["route_options"] else {}
        first_name = facilities[0]["name"]

        return ToolResult(
            "route_tool",
            True,
            f"找到{len(candidates)}个附近{facility_category}，最近{first_name}，{first_option.get('summary', '')}",
            data={
                "origin": origin_text,
                "destination": f"附近{facility_category}",
                "location": origin_text,
                # ── 新结构：多候选 ──
                "candidates": candidates,
                "selected_candidate_index": 0,
                # ── 兼容字段（旧客户端读取 route.* 路径） ──
                "route": {
                    "route_options": first_candidate["route_options"],
                    "selected_option": first_option,
                    "selected_option_index": 0,
                    "selected_mode": first_option.get("mode", "walking"),
                    "mode": first_option.get("mode", "walking"),
                    "destination_lat": first_candidate.get("lat"),
                    "destination_lng": first_candidate.get("lng"),
                    "destination_address": first_candidate.get("address", ""),
                    "distance_meters": first_option.get("distance_meters"),
                    "duration_seconds": first_option.get("duration_seconds"),
                    "steps": first_option.get("steps", []),
                    "tts_tips": first_option.get("summary", ""),
                },
            },
        )

