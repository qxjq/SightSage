"""tools.route"""
from __future__ import annotations

import json
from pathlib import Path

# ── Shared imports, constants, and base types ──
from ._common import *
from ._common import (
    _format_distance_text,
    _format_duration_text,
    _route_mode_from_text,
    _route_mode_label,
    _route_option_label,
)
from ..amap_client import AmapPlaceClient, AmapServiceClient


class RouteTool:
    name = "route_tool"

    def __init__(self) -> None:
        self.amap_service_client = AmapServiceClient()
        self.place_client = AmapPlaceClient()
        self._guilin_districts: dict[str, Any] = self._load_guilin_districts()

    def run(
        self,
        question: str,
        location_status: LocationStatus,
        chunks: list[RetrievedChunk],
        location: dict[str, Any] | str | None,
        resolved_place: dict[str, Any] | None = None,
    ) -> ToolResult:
        destination = self._extract_destination(question)
        if not destination:
            destination = self._resolved_destination(resolved_place)
        if not destination and chunks:
            destination = str(chunks[0].metadata.get("attraction_name") or "").strip()
        if not destination:
            return ToolResult(self.name, False, "我还没识别到明确的目的地。你可以直接说「带我去XXX」或「去某个地方怎么走」。")

        origin = self._origin_text(location_status, location)
        if self._matches_current_location(destination, location_status):
            return self._already_arrived_result(
                question=question,
                destination=destination,
                origin=origin,
                location_status=location_status,
            )
        mcp_status = self.amap_service_client.status_payload()
        origin_ref = location_status.coord_text() or origin
        destination_candidates, route_scope = self._destination_candidates(
            destination=destination,
            resolved_place=resolved_place,
            chunks=chunks,
            location_status=location_status,
        )
        strategy = self._route_strategy(question, route_scope=route_scope)
        candidate_modes = list(strategy.get("live_modes") or [])
        destination_candidates = self._prune_destination_candidates(destination_candidates, route_scope=route_scope)
        primary_destination_ref = (
            str(destination_candidates[0].get("ref") or "").strip() if destination_candidates else destination
        )
        route_options, live_payloads = self._build_route_options_with_budget(
            origin=origin,
            destination=destination,
            origin_ref=origin_ref,
            destination_candidates=destination_candidates,
            candidate_modes=candidate_modes,
            city=location_status.city or DEFAULT_CITY,
            strategy=strategy,
            primary_destination_ref=primary_destination_ref,
        )
        live_option_count = sum(1 for item in route_options if item.get("is_live"))
        if False:
            route_options = []
            live_payloads = []
        for mode in ():
            index = len(route_options)
            option = self._fallback_route_option(
                origin=origin,
                destination=destination,
                destination_ref=primary_destination_ref,
                mode=mode,
                city=location_status.city or DEFAULT_CITY,
                origin_ref=origin_ref,
                index=index,
            )
            for candidate in destination_candidates:
                destination_ref = str(candidate.get("ref") or "").strip()
                if not destination_ref:
                    continue
                route_payload = self.amap_service_client.directions(
                    origin=origin_ref,
                    destination=destination_ref,
                    city=location_status.city or DEFAULT_CITY,
                    mode=mode,
                )
                if not route_payload:
                    continue
                option = self._option_from_payload(
                    route_payload=route_payload,
                    origin=origin,
                    destination=destination,
                    destination_ref=destination_ref,
                    mode=mode,
                    city=location_status.city or DEFAULT_CITY,
                    origin_ref=origin_ref,
                    index=index,
                    display_label=str(strategy.get("mode_labels", {}).get(mode) or ""),
                )
                # ── 方案 A 回退：MCP 无 polyline 时调用 Direction API v2 ──
                if not option.get("polyline_points") and option.get("is_live"):
                    try:
                        polyline = self.place_client.directions_polyline(
                            origin=origin_ref,
                            destination=destination_ref,
                            mode=mode,
                            city=location_status.city or DEFAULT_CITY,
                        )
                        if polyline:
                            option["polyline_points"] = polyline
                    except Exception:
                        pass  # polyline 回退失败不影响路线结果
                live_option_count += 1 if option.get("is_live") else 0
                live_payloads.append(route_payload)
                break
            route_options.append(option)
        for fallback_spec in strategy.get("fallback_modes") or []:
            route_options.append(
                self._fallback_route_option(
                    origin=origin,
                    destination=destination,
                    destination_ref=primary_destination_ref,
                    mode=str(fallback_spec.get("mode") or "transit"),
                    city=location_status.city or DEFAULT_CITY,
                    origin_ref=origin_ref,
                    index=len(route_options),
                    display_label=str(fallback_spec.get("display_label") or ""),
                    summary=str(fallback_spec.get("summary") or ""),
                )
            )

        selected_option = next((item for item in route_options if item.get("is_live")), None)
        if selected_option is None:
            selected_option = route_options[0] if route_options else self._fallback_route_option(
                origin=origin,
                destination=destination,
                destination_ref=primary_destination_ref,
                mode="walking",
                city=location_status.city or DEFAULT_CITY,
                origin_ref=origin_ref,
                index=0,
            )
        route_data = {
            "planner": "高德地图",
            "tts_tips": str(selected_option.get("summary") or f"从 {origin} 前往 {destination}"),
            "distance_meters": selected_option.get("distance_meters"),
            "duration_seconds": selected_option.get("duration_seconds"),
            "steps": list(selected_option.get("steps") or []),
            "deeplink_app_url": str(selected_option.get("deeplink_app_url") or ""),
            "mode": str(selected_option.get("mode") or ""),
            "requested_mode": _route_mode_from_text(question),
            "route_options": route_options,
            "selected_option": selected_option,
            "selected_mode": str(selected_option.get("mode") or ""),
            "route_scope": route_scope,
            "route_strategy": str(strategy.get("name") or ""),
            "origin": origin,
            "destination": destination,
        }
        # 传递目的地坐标给 Android 端，用于地图 polyline 绘制
        if destination_candidates:
            first = destination_candidates[0]
            dest_lat = first.get("lat")
            dest_lng = first.get("lng")
            # candidate dict 可能没有 lat/lng 独立字段（坐标编码在 ref 中），解析 ref
            if dest_lat is None or dest_lng is None:
                coord_str = str(first.get("ref") or "").strip()
                if "," in coord_str:
                    parts = coord_str.split(",", 1)
                    try:
                        dest_lat = float(parts[0].strip())
                        dest_lng = float(parts[1].strip())
                    except (ValueError, TypeError):
                        pass
            route_data["destination_lat"] = dest_lat
            route_data["destination_lng"] = dest_lng
            route_data["destination_address"] = first.get("address")
        if selected_option.get("price") not in (None, ""):
            route_data["price"] = selected_option.get("price")
        if selected_option.get("toll") not in (None, ""):
            route_data["toll"] = selected_option.get("toll")

        summary = self._summary_for_route(
            origin=origin,
            destination=destination,
            selected_option=selected_option,
            route_options=route_options,
            live_option_count=live_option_count,
        )
        return ToolResult(
            self.name,
            True,
            summary,
            data={
                "request": question,
                "location": origin,
                "destination": destination,
                "provider": "高德地图",
                "summary": summary,
                "location_status": location_status.to_dict(),
                "route": route_data,
                "results": live_payloads[0].get("results") if live_payloads and isinstance(live_payloads[0].get("results"), list) else [],
                "live_route_options": live_option_count,
                "destination_candidates": destination_candidates,
                "route_scope": route_scope,
                "route_strategy": str(strategy.get("name") or ""),
            },
            sources=[{"source": "高德地图", "type": "route", "attraction_name": destination}],
        )

    def _build_route_options_with_budget(
        self,
        *,
        origin: str,
        destination: str,
        origin_ref: str,
        destination_candidates: list[dict[str, Any]],
        candidate_modes: list[str],
        city: str,
        strategy: dict[str, Any],
        primary_destination_ref: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError

        modes = [str(mode or "").strip() for mode in candidate_modes if str(mode or "").strip()]
        if not modes:
            modes = ["walking"]
        candidates = [item for item in destination_candidates[:3] if str(item.get("ref") or "").strip()]
        if not candidates:
            candidates = [{"ref": primary_destination_ref or destination, "source": "destination_text"}]

        mode_labels = strategy.get("mode_labels", {}) if isinstance(strategy.get("mode_labels"), dict) else {}
        fallback_by_mode: dict[str, dict[str, Any]] = {}
        route_options: list[dict[str, Any]] = []
        for index, mode in enumerate(modes):
            fallback = self._fallback_route_option(
                origin=origin,
                destination=destination,
                destination_ref=primary_destination_ref or destination,
                mode=mode,
                city=city,
                origin_ref=origin_ref,
                index=index,
                display_label=str(mode_labels.get(mode) or ""),
            )
            self._apply_estimated_metrics(fallback, origin_ref=origin_ref, destination_ref=primary_destination_ref)
            fallback_by_mode[mode] = fallback
            route_options.append(fallback)

        live_by_mode: dict[str, dict[str, Any]] = {}
        live_payloads: list[dict[str, Any]] = []
        return route_options, live_payloads
        jobs = [(mode, candidate) for mode in modes for candidate in candidates]
        max_workers = min(len(jobs), 4)
        if max_workers <= 0:
            return route_options, live_payloads

        deadline = time.perf_counter() + 5.5

        def fetch(mode: str, candidate: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
            destination_ref = str(candidate.get("ref") or "").strip()
            payload = self.amap_service_client.directions(
                origin=origin_ref,
                destination=destination_ref,
                city=city,
                mode=mode,
            )
            return mode, destination_ref, payload

        executor = ThreadPoolExecutor(max_workers=max_workers)
        try:
            future_map = {executor.submit(fetch, mode, candidate): (mode, candidate) for mode, candidate in jobs}
            iterator = as_completed(future_map, timeout=5.8)
            for future in iterator:
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    break
                mode, _candidate = future_map[future]
                if mode in live_by_mode:
                    continue
                try:
                    fetched_mode, destination_ref, route_payload = future.result(timeout=max(0.05, remaining))
                except Exception:
                    continue
                if not route_payload:
                    continue
                option = self._option_from_payload(
                    route_payload=route_payload,
                    origin=origin,
                    destination=destination,
                    destination_ref=destination_ref,
                    mode=fetched_mode,
                    city=city,
                    origin_ref=origin_ref,
                    index=modes.index(fetched_mode) if fetched_mode in modes else 0,
                    display_label=str(mode_labels.get(fetched_mode) or ""),
                )
                if not option.get("is_live"):
                    continue
                live_by_mode[fetched_mode] = option
                live_payloads.append(route_payload)
                if len(live_by_mode) >= len(modes):
                    break
        except TimeoutError:
            pass
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        merged: list[dict[str, Any]] = []
        for index, mode in enumerate(modes):
            option = dict(live_by_mode.get(mode) or fallback_by_mode[mode])
            option["index"] = index
            merged.append(option)
        return merged, live_payloads

    def _apply_estimated_metrics(self, option: dict[str, Any], *, origin_ref: str, destination_ref: str) -> None:
        origin_coord = self._coord_pair(origin_ref)
        destination_coord = self._coord_pair(destination_ref)
        if origin_coord is None or destination_coord is None:
            return
        straight = self._straight_line_distance_meters(
            origin_lat=origin_coord[0],
            origin_lng=origin_coord[1],
            destination_lat=destination_coord[0],
            destination_lng=destination_coord[1],
        )
        if not straight:
            return
        mode = str(option.get("mode") or "walking")
        factor = {"walking": 1.25, "riding": 1.2, "driving": 1.35, "transit": 1.55}.get(mode, 1.3)
        speed_mps = {"walking": 1.2, "riding": 4.2, "driving": 8.0, "transit": 5.5}.get(mode, 1.2)
        distance = int(straight * factor)
        duration = int(max(60, distance / speed_mps))
        if mode == "transit":
            duration += 420
        option["distance_meters"] = distance
        option["duration_seconds"] = duration
        option["estimated"] = True
        option["source"] = "local_distance_estimate"

    def _coord_pair(self, value: str) -> tuple[float, float] | None:
        clean = str(value or "").strip()
        if "," not in clean:
            return None
        left, right, *_ = [part.strip() for part in clean.split(",")]
        try:
            return float(left), float(right)
        except ValueError:
            return None

    def enrich_selected_real_routes(
        self,
        *,
        route_result: ToolResult,
        question: str,
        profile: dict[str, Any] | None = None,
    ) -> ToolResult | None:
        if not route_result.ok or not isinstance(route_result.data, dict):
            return None
        route = route_result.data.get("route")
        if not isinstance(route, dict):
            return None
        location_status = route_result.data.get("location_status")
        if not isinstance(location_status, dict):
            return None
        origin_lat = location_status.get("lat")
        origin_lng = location_status.get("lng")
        dest_lat = route.get("destination_lat")
        dest_lng = route.get("destination_lng")
        if None in (origin_lat, origin_lng, dest_lat, dest_lng):
            return None
        try:
            origin_ref = f"{float(origin_lat):.6f},{float(origin_lng):.6f}"
            destination_ref = f"{float(dest_lat):.6f},{float(dest_lng):.6f}"
        except (TypeError, ValueError):
            return None

        selected = route.get("selected_option") if isinstance(route.get("selected_option"), dict) else route
        city = str(location_status.get("city") or DEFAULT_CITY)
        mode_options = self._real_route_mode_options(route=route, selected=selected, question=question, profile=profile)
        if not mode_options:
            return None

        from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError

        real_by_mode: dict[str, list[dict[str, Any]]] = {}
        executor = ThreadPoolExecutor(max_workers=min(len(mode_options), 3))
        try:
            futures = {
                executor.submit(
                    self.place_client.directions_route_options,
                    origin=origin_ref,
                    destination=destination_ref,
                    mode=str(option.get("mode") or "walking"),
                    city=city,
                    limit=3,
                ): option
                for option in mode_options
            }
            try:
                for future in as_completed(futures, timeout=4.2):
                    base_option = futures[future]
                    mode = str(base_option.get("mode") or "walking")
                    try:
                        fetched = future.result(timeout=0.05)
                    except Exception:
                        continue
                    if fetched:
                        real_by_mode[mode] = fetched
            except TimeoutError:
                pass
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        if not real_by_mode:
            return None

        ranked: list[dict[str, Any]] = []
        for base_option in mode_options:
            mode = str(base_option.get("mode") or "walking")
            for item in real_by_mode.get(mode) or []:
                option = dict(base_option)
                option.update(item)
                option["index"] = len(ranked)
                option["mode"] = mode
                option["display_label"] = base_option.get("display_label") or _route_mode_label(mode)
                option["summary"] = self._real_route_summary(option)
                option["deeplink_app_url"] = self._deeplink(
                    origin=origin_ref,
                    destination=destination_ref,
                    mode=mode,
                    city=city,
                )
                score, reasons = self._score_real_route(option, question=question, profile=profile)
                option["real_route_score"] = round(score, 2)
                option["real_route_reasons"] = reasons
                ranked.append(option)
        if not ranked:
            return None
        filtered_ranked = [
            item for item in ranked
            if not (str(item.get("mode") or "") == "walking" and float(item.get("distance_meters") or 0) > 3000)
        ]
        if filtered_ranked:
            ranked = filtered_ranked

        requested_mode = _route_mode_from_text(question)
        if requested_mode:
            requested_ranked = [item for item in ranked if str(item.get("mode") or "") == requested_mode]
            if requested_ranked:
                ranked = requested_ranked
                for item in ranked:
                    item["display_label"] = _route_mode_label(requested_mode)
                    item["summary"] = self._real_route_summary(item)
        selected_mode = str(selected.get("mode") or route.get("mode") or "")
        for option in ranked:
            if requested_mode and option.get("mode") == requested_mode:
                option["real_route_score"] = round(float(option.get("real_route_score") or 0) + 18.0, 2)
                option["real_route_reasons"] = ["尊重你指定的出行方式"] + list(option.get("real_route_reasons") or [])
            elif selected_mode and option.get("mode") == selected_mode:
                option["real_route_score"] = round(float(option.get("real_route_score") or 0) + 4.0, 2)
        for option in ranked:
            cleaned_reasons: list[str] = []
            for reason in option.get("real_route_reasons") or []:
                text = str(reason or "").strip()
                if not text:
                    continue
                if requested_mode and ("灏" in text or "鍑" in text or "?" in text):
                    text = "\u5c0a\u91cd\u4f60\u6307\u5b9a\u7684\u51fa\u884c\u65b9\u5f0f"
                if text not in cleaned_reasons:
                    cleaned_reasons.append(text)
            option["real_route_reasons"] = cleaned_reasons
        ranked.sort(
            key=lambda item: (
                -float(item.get("real_route_score") or 0),
                float(item.get("duration_seconds") or 9999999),
                float(item.get("distance_meters") or 9999999),
            )
        )
        best = ranked[0]
        compared_modes = sorted({str(item.get("mode") or "") for item in ranked if str(item.get("mode") or "")})
        best["compared_modes"] = compared_modes
        best["compared_route_count"] = len(ranked)
        route["real_route_options"] = ranked
        route["selected_real_route"] = best
        route["selected_option"] = best
        route["route_options"] = ranked
        route["selected_option_index"] = best.get("index", 0)
        route["distance_meters"] = best.get("distance_meters")
        route["duration_seconds"] = best.get("duration_seconds")
        route["steps"] = list(best.get("steps") or route.get("steps") or [])
        route["polyline_points"] = list(best.get("polyline_points") or [])
        route["tts_tips"] = best.get("summary") or route.get("tts_tips")
        route["mode"] = str(best.get("mode") or route.get("mode") or "")
        route["selected_mode"] = str(best.get("mode") or route.get("selected_mode") or "")
        route["deeplink_app_url"] = str(best.get("deeplink_app_url") or route.get("deeplink_app_url") or "")
        route["real_route_source"] = "amap_direction"
        route["real_route_compared_modes"] = compared_modes
        route_result.message = self._real_route_message(best)
        route_result.data["summary"] = route_result.message
        return ToolResult(
            "route_real_ranker",
            True,
            route_result.message,
            data={
                "selected_real_route": best,
                "real_route_options": ranked,
                "mode": best.get("mode"),
                "compared_modes": compared_modes,
                "provider": "amap_direction",
            },
            sources=route_result.sources,
        )

    def _real_route_mode_options(
        self,
        *,
        route: dict[str, Any],
        selected: dict[str, Any],
        question: str,
        profile: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        requested_mode = _route_mode_from_text(question)
        profile_text = json.dumps(profile or {}, ensure_ascii=False)
        low_mobility = any(term in question + profile_text for term in (
            "\u5c11\u8d70\u8def", "\u8001\u4eba", "\u5988\u5988", "\u6211\u5988", "\u6bcd\u4eb2",
            "60", "\u516d\u5341", "\u5c0f\u5b69", "\u4eb2\u5b50", "\u8f6e\u6905", "\u8f7b\u677e"
        ))
        raw_options = route.get("route_options") if isinstance(route.get("route_options"), list) else []
        candidates: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add(option: dict[str, Any] | None, mode_override: str = "") -> None:
            if not isinstance(option, dict):
                option = {}
            mode = str(mode_override or option.get("mode") or "").strip()
            if not mode or mode in seen:
                return
            seen.add(mode)
            merged = dict(option)
            merged["mode"] = mode
            merged["display_label"] = merged.get("display_label") or _route_mode_label(mode)
            candidates.append(merged)

        if requested_mode:
            add(selected, requested_mode)
        add(selected)
        ranked_modes = route.get("ranked_options") if isinstance(route.get("ranked_options"), list) else []
        for item in ranked_modes:
            if isinstance(item, dict):
                mode = str(item.get("mode") or "").strip()
                base = next((opt for opt in raw_options if isinstance(opt, dict) and str(opt.get("mode") or "") == mode), item)
                add(base, mode)
        for item in raw_options:
            add(item)

        if requested_mode:
            return candidates[:2]
        preferred = ["driving", "transit"] if low_mobility else ["walking", "riding", "driving", "transit"]
        candidates.sort(
            key=lambda item: (
                0 if str(item.get("mode") or "") in preferred else 1,
                preferred.index(str(item.get("mode") or "")) if str(item.get("mode") or "") in preferred else 99,
            )
        )
        return candidates[:3]

    def _real_route_summary(self, option: dict[str, Any]) -> str:
        label = _route_option_label(option)
        distance_text = _format_distance_text(option.get("distance_meters"))
        duration_text = _format_duration_text(option.get("duration_seconds"))
        parts = "，".join(part for part in (distance_text, duration_text) if part)
        return f"{label}真实路线：{parts}" if parts else f"{label}真实路线"

    def _real_route_summary(self, option: dict[str, Any]) -> str:
        label = _route_option_label(option)
        distance_text = _format_distance_text(option.get("distance_meters"))
        duration_text = _format_duration_text(option.get("duration_seconds"))
        parts = "\uFF0C".join(part for part in (distance_text, duration_text) if part)
        return f"{label}\u771f\u5b9e\u8def\u7ebf\uFF1A{parts}" if parts else f"{label}\u771f\u5b9e\u8def\u7ebf"

    def _real_route_message(self, option: dict[str, Any]) -> str:
        summary = self._real_route_summary(option)
        reasons = "\uFF1B".join(str(item) for item in option.get("real_route_reasons") or [] if item)
        compared_modes = [
            _route_mode_label(str(mode))
            for mode in option.get("compared_modes") or []
            if str(mode or "").strip()
        ]
        compared_text = ""
        if compared_modes:
            separator = "\u3001"
            compared_text = f"\u6211\u5BF9\u6BD4\u4E86{len(compared_modes)}\u79CD\u51FA\u884C\u65B9\u5F0F\uFF08{separator.join(compared_modes)}\uFF09"
            count = option.get("compared_route_count")
            compared_text += f"\u4E0B\u7684{count}\u6761\u771F\u5B9E\u8DEF\u7EBF\uFF0C" if count else "\uFF0C"
        if reasons:
            return f"{compared_text}\u5DF2\u6309\u767E\u5EA6\u771F\u5B9E\u8DEF\u7EBF\u4E3A\u4F60\u9009\u51FA\u5F53\u524D\u66F4\u5408\u9002\u7684\u4E00\u6761\uFF1A{summary}\u3002\u4E3B\u8981\u539F\u56E0\uFF1A{reasons}\u3002"
        return f"{compared_text}\u5DF2\u6309\u767E\u5EA6\u771F\u5B9E\u8DEF\u7EBF\u4E3A\u4F60\u9009\u51FA\u5F53\u524D\u66F4\u5408\u9002\u7684\u4E00\u6761\uFF1A{summary}\u3002"

    def _score_real_route(
        self,
        option: dict[str, Any],
        *,
        question: str,
        profile: dict[str, Any] | None,
    ) -> tuple[float, list[str]]:
        profile = profile or {}
        profile_text = json.dumps(profile, ensure_ascii=False)
        q = str(question or "")
        low_mobility_terms = (
            "\u5C11\u8D70\u8DEF", "\u8001\u4EBA", "\u5988\u5988", "\u6211\u5988", "\u6BCD\u4EB2",
            "60", "\u516D\u5341", "\u5C0F\u5B69", "\u4EB2\u5B50", "\u8F6E\u6905", "\u8F7B\u677E"
        )
        low_mobility = any(term in q + profile_text for term in low_mobility_terms)
        mode = str(option.get("mode") or "").strip().lower()
        score = 100.0
        reasons: list[str] = []
        duration = float(option.get("duration_seconds") or 0)
        distance = float(option.get("distance_meters") or 0)
        walk_distance = float(option.get("walk_distance_meters") or 0)
        transfers = float(option.get("transfer_count") or 0)
        if duration > 0:
            score -= min(duration / 120.0, 35.0)
        if distance > 0:
            score -= min(distance / 1200.0, 16.0)
        if mode == "walking":
            if distance > 3000:
                score -= 60.0
                reasons.append("\u6b65\u884c\u8d85\u8fc73\u516c\u91cc\uff0c\u5df2\u964d\u4f4e\u4f18\u5148\u7ea7")
            elif distance > 1800:
                score -= 14.0
                reasons.append("\u6b65\u884c\u8ddd\u79bb\u504f\u957f")
            if low_mobility:
                score -= 24.0
                reasons.append("\u4f60\u63d0\u5230\u6709\u8001\u4eba\u540c\u884c\uff0c\u4f18\u5148\u5c11\u8d70\u8def")
        elif mode == "riding":
            if low_mobility:
                score -= 10.0
                reasons.append("\u8001\u4eba\u540c\u884c\u65f6\u9a91\u884c\u7a33\u5b9a\u6027\u4e00\u822c")
        elif mode == "driving":
            if low_mobility:
                score += 10.0
                reasons.append("\u4f60\u63d0\u5230\u6709\u8001\u4eba\u540c\u884c\uff0c\u9a7e\u8f66\u6b65\u884c\u8d1f\u62c5\u66f4\u5c0f")
        elif mode == "transit":
            if low_mobility:
                score -= min((walk_distance or distance) / 180.0, 18.0)
                reasons.append("\u8001\u4eba\u540c\u884c\u65f6\u516c\u4ea4\u6362\u4e58\u548c\u6b65\u884c\u8d1f\u62c5\u9700\u8981\u63a7\u5236")
        if walk_distance > 0:
            penalty = walk_distance / (80.0 if low_mobility else 180.0)
            score -= min(penalty, 22.0)
            if low_mobility and "\u4f18\u5148\u5c11\u8d70\u8def" not in "\uff1b".join(reasons):
                reasons.append("\u5c3d\u91cf\u51cf\u5c11\u6b65\u884c\u8d1f\u62c5")
        if transfers > 0:
            score -= min(transfers * 4.0, 16.0)
            reasons.append("\u6362\u4e58\u6b21\u6570\u66f4\u5c11\u4f18\u5148")
        if duration > 0:
            reasons.append("\u603b\u8017\u65f6\u66f4\u5408\u9002")
        if not reasons:
            reasons.append("\u8ddd\u79bb\u548c\u8017\u65f6\u7efc\u5408\u66f4\u4f18")
        deduped: list[str] = []
        for reason in reasons:
            if reason and reason not in deduped:
                deduped.append(reason)
        return score, deduped[:3]

    def _origin_text(self, location_status: LocationStatus, location: dict[str, Any] | str | None) -> str:
        if isinstance(location, dict):
            for key in ("poi", "name", "full_address", "address"):
                value = str(location.get(key) or "").strip()
                if value:
                    return value
        if isinstance(location, str) and location.strip() and "," not in location:
            return location.strip()
        return location_status.display_name or location_status.search_anchor or "你当前的位置"

    def _extract_destination(self, question: str) -> str:
        clean_question = re.sub(
            r"^(?:去|到|前往)?(?:怎么|如何)?(?:坐|乘|搭)?(?:公交|地铁|公车|巴士|打车|开车|骑行)?",
            "",
            str(question or "").strip(),
        )
        patterns = (
            r"(?:去|到|前往)(.+?)(?:怎么走|怎么去|路线|导航|吗|\?|$)",
            r"(.+?)(?:怎么走|怎么去|路线|导航)",
        )
        for pattern in patterns:
            match = re.search(pattern, clean_question)
            if match:
                value = self._clean_destination_text(match.group(1))
                if value:
                    return value
        return ""

    def _clean_destination_text(self, value: str) -> str:
        clean = str(value or "").strip(" ，。？?")
        clean = re.split(r"[，,；;。]", clean, maxsplit=1)[0]
        clean = re.sub(
            r"(适合.*|少走路.*|老人.*|长辈.*|亲子.*|带娃.*|交通方式.*|园内.*|路线推荐.*|路线规划.*|路线安排.*)$",
            "",
            clean,
        )
        return clean.strip(" ，。？?")

    def _lookup_local_place(
        self,
        destination: str,
        chunks: list[RetrievedChunk],
    ) -> dict[str, Any] | None:
        """从检索到的知识库 chunks 中查找目的地坐标和地址。

        若 destination 与某个 chunk 的 attraction_name 匹配且该 chunk 有经纬度，
        则返回合成 place dict（含 lat/lng/address/name），避免调 AmapPlaceClient API。

        匹配策略：
        1. 精确包含匹配（短名称与知识库名称互相包含）
        2. 核心名匹配（去掉"公园/景区/风景区"等后缀后比对）
        """
        if not destination or not chunks:
            return None
        dest_clean = destination.strip()

        # 收集 chunks 中的唯一景点名
        seen_names: set[str] = set()
        kb_entries: list[dict[str, Any]] = []
        for chunk in chunks[:6]:
            meta = chunk.metadata
            kb_name = str(meta.get("attraction_name") or "").strip()
            if not kb_name or kb_name in seen_names:
                continue
            seen_names.add(kb_name)
            lat = self._to_float(meta.get("latitude"))
            lng = self._to_float(meta.get("longitude"))
            if lat is not None and lng is not None:
                kb_entries.append({
                    "lat": lat, "lng": lng,
                    "name": kb_name,
                    "address": str(meta.get("address") or "").strip(),
                    "district": str(meta.get("district") or "").strip(),
                    "city": str(meta.get("city") or "").strip(),
                })

        # 策略1: 精确包含匹配
        for entry in kb_entries:
            kb_name = entry["name"]
            if dest_clean in kb_name or kb_name in dest_clean:
                return entry

        # 策略2: 核心名匹配（去掉通用后缀）
        dest_core = self._strip_place_suffix(dest_clean)
        if len(dest_core) >= 2:
            for entry in kb_entries:
                kb_core = self._strip_place_suffix(entry["name"])
                if len(kb_core) >= 2 and (dest_core in kb_core or kb_core in dest_core):
                    return entry

        return None

    def _strip_place_suffix(self, name: str) -> str:
        """去掉景点名称中的通用后缀/前缀，提取核心地名。

        例如 "某某景区" → "某某"，并尽量去掉前置行政区划。
        """
        s = str(name or "").strip()
        # 去掉行政区划前缀
        s = re.sub(r"^[\u4e00-\u9fa5]{2,12}(?:市|县|区|新区|自治县|自治州)", "", s, count=1) or s
        # 去掉通用后缀
        for suffix in (
            "国家级自然保护区", "风景名胜区", "风景区", "风景名胜",
            "景区-售票处", "景区", "公园", "主题乐园", "游乐园",
            "乐园", "博物馆", "展馆", "步行街", "商业街",
        ):
            if s.endswith(suffix) and len(s) > len(suffix) + 1:
                s = s[:-len(suffix)]
                break
        return s.strip()

    # ── 桂林区县坐标 ──
    _DISTRICTS_JSON_PATH: str = ""

    def _load_guilin_districts(self) -> dict[str, Any]:
        """加载桂林区县坐标 JSON 文件。"""
        if self._DISTRICTS_JSON_PATH:
            path = Path(self._DISTRICTS_JSON_PATH)
        else:
            path = Path(__file__).resolve().parents[3] / "data" / "agent" / "guilin_districts.json"
        try:
            with open(path, "r", encoding="utf-8") as f:
                data: dict[str, Any] = json.load(f)
            return data
        except Exception:
            return {}

    def _lookup_guilin_district(self, destination: str) -> dict[str, Any] | None:
        """在桂林区县数据中匹配目的地，返回含 lat/lng/name/address 的 dict。

        匹配策略：
        1. destination 完全匹配或包含于某个 alias
        2. 用户说"XX县"时也会匹配到对应的县城
        3. 支持简写：如"阳朔"匹配"阳朔县"，"龙胜"匹配"龙胜各族自治县"
        """
        if not destination:
            return None
        dest = destination.strip()
        if not dest:
            return None

        flat: list[dict[str, Any]] = []
        for entry in self._guilin_districts.get("districts", []):
            flat.append(entry)
        for entry in self._guilin_districts.get("counties", []):
            flat.append(entry)

        for entry in flat:
            aliases: list[str] = entry.get("aliases", [])
            # 精确匹配
            if dest in aliases:
                return {
                    "lat": entry.get("lat"),
                    "lng": entry.get("lng"),
                    "name": entry.get("name", ""),
                    "address": f"桂林市{entry.get('name', '')}",
                    "city": "桂林市",
                    "district": entry.get("name", ""),
                }
            # 包含匹配：用户说"龙胜县城" → 匹配"龙胜各族自治县"
            for alias in aliases:
                if dest in alias or alias in dest:
                    return {
                        "lat": entry.get("lat"),
                        "lng": entry.get("lng"),
                        "name": entry.get("name", ""),
                        "address": f"桂林市{entry.get('name', '')}",
                        "city": "桂林市",
                        "district": entry.get("name", ""),
                    }
        return None

    def _destination_candidates(
        self,
        *,
        destination: str,
        resolved_place: dict[str, Any] | None,
        chunks: list[RetrievedChunk],
        location_status: LocationStatus,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        candidates: list[dict[str, Any]] = []
        best_resolved_place: dict[str, Any] | None = None

        # —— 优先从本地知识库获取坐标（避免 AmapPlaceClient API 调用）——
        local_place = self._lookup_local_place(destination, chunks)
        if local_place:
            coord_ref = self._coord_ref(local_place)
            if coord_ref:
                # 把 lat/lng/address 直接放入 candidate，方便后续 consumption
                coord_candidate: dict[str, Any] = {
                    "ref": coord_ref,
                    "source": "local_kb_coord",
                    "lat": local_place.get("lat"),
                    "lng": local_place.get("lng"),
                    "address": str(local_place.get("address") or "").strip(),
                    "name": str(local_place.get("name") or "").strip(),
                }
                if not any(item.get("ref") == coord_ref for item in candidates):
                    candidates.append(coord_candidate)
            for key in ("address", "name", "district", "city"):
                value = str(local_place.get(key) or "").strip()
                if value:
                    self._append_destination_candidate(candidates, value, f"local_kb_{key}")
            best_resolved_place = local_place

        if isinstance(resolved_place, dict):
            coord_ref = self._coord_ref(resolved_place)
            if coord_ref:
                self._append_destination_candidate(candidates, coord_ref, "resolved_place_coord")
            for key in ("address", "display_name", "resolved_name", "parent_place", "search_anchor"):
                value = str(resolved_place.get(key) or "").strip()
                if value:
                    self._append_destination_candidate(candidates, value, f"resolved_place_{key}")
        region_hints = self._destination_region_hints(
            destination=destination,
            resolved_place=resolved_place,
            chunks=chunks,
            location_status=location_status,
        )
        region_hint = next((item for item in region_hints if item), "")
        city_hint = ""
        for item in region_hints:
            match = re.search(r"([\u4e00-\u9fff]{2,12}市)", str(item or ""))
            if match:
                city_hint = match.group(1)
                break
        # 本地知识库未命中 → 尝试桂林区县数据
        district_place = None
        if not local_place:
            district_place = self._lookup_guilin_district(destination)
            if district_place:
                coord_ref = self._coord_ref(district_place)
                if coord_ref:
                    district_candidate: dict[str, Any] = {
                        "ref": coord_ref,
                        "source": "guilin_district",
                        "lat": district_place.get("lat"),
                        "lng": district_place.get("lng"),
                        "address": str(district_place.get("address") or "").strip(),
                        "name": str(district_place.get("name") or "").strip(),
                    }
                    if not any(item.get("ref") == coord_ref for item in candidates):
                        candidates.append(district_candidate)
                for key in ("address", "name", "district", "city"):
                    value = str(district_place.get(key) or "").strip()
                    if value:
                        self._append_destination_candidate(candidates, value, f"guilin_district_{key}")
                best_resolved_place = district_place

        # 本地知识库和区县数据均未命中 → 调用 AmapPlaceClient API
        if not local_place and not district_place:
            resolved_candidates = self.place_client.resolve_place(
                query=destination,
                region=region_hint,
                city=city_hint,
                limit=6,
            )
            if resolved_candidates:
                best_resolved_place = resolved_candidates[0]
            for index, resolved in enumerate(resolved_candidates[:4]):
                coord_ref = self._coord_ref(resolved)
                if coord_ref:
                    # 直接构建含 lat/lng/address 的 candidate（不要用 _append_destination_candidate 丢失信息）
                    resolved_candidate: dict[str, Any] = {
                        "ref": coord_ref,
                        "source": f"{resolved.get('source', 'resolved_place')}_coord",
                        "lat": resolved.get("lat"),
                        "lng": resolved.get("lng"),
                        "address": str(resolved.get("address") or "").strip(),
                        "name": str(resolved.get("name") or "").strip(),
                    }
                    if not any(item.get("ref") == coord_ref for item in candidates):
                        candidates.append(resolved_candidate)
                if index == 0:
                    for key in ("address", "name"):
                        value = str(resolved.get(key) or "").strip()
                        if value:
                            self._append_destination_candidate(candidates, value, f"{resolved.get('source', 'resolved_place')}_{key}")
        self._append_destination_candidate(candidates, destination, "destination_text")
        for address in self._address_candidates_from_chunks(chunks, destination, location_status):
            self._append_destination_candidate(candidates, address, "chunk_address")
        candidates = candidates[:8]
        route_scope = self._build_route_scope(
            destination=destination,
            location_status=location_status,
            region_hints=region_hints,
            resolved_place=best_resolved_place or resolved_place,
        )
        return candidates or [{"ref": destination, "source": "destination_text"}], route_scope

    def _destination_region_hints(
        self,
        *,
        destination: str,
        resolved_place: dict[str, Any] | None,
        chunks: list[RetrievedChunk],
        location_status: LocationStatus,
    ) -> list[str]:
        hints: list[str] = []
        seen: set[str] = set()

        def add(value: str) -> None:
            clean = str(value or "").strip()
            if not clean or clean in seen:
                return
            seen.add(clean)
            hints.append(clean)

        if isinstance(resolved_place, dict):
            for key in ("city", "province", "district", "address", "display_name", "resolved_name"):
                add(str(resolved_place.get(key) or "").strip())
        municipality_match = re.match(r"^(北京|上海|天津|重庆)", destination.strip())
        if municipality_match:
            add(f"{municipality_match.group(1)}市")
        for match in re.findall(r"([\u4e00-\u9fff]{2,12}(?:省|市|自治区|特别行政区|区|县))", destination):
            add(match)
            city_match = re.search(r"([\u4e00-\u9fff]{2,12}市)", match)
            if city_match:
                add(city_match.group(1))
        for address in self._address_candidates_from_chunks(chunks, destination, location_status):
            add(address)
            city_match = re.search(r"([\u4e00-\u9fff]{2,12}市)", address)
            if city_match:
                add(city_match.group(1))
        add(location_status.city or "")
        add("")
        return hints

    def _append_destination_candidate(
        self,
        candidates: list[dict[str, Any]],
        value: str,
        source: str,
    ) -> None:
        clean = str(value or "").strip()
        if not clean:
            return
        if any(str(item.get("ref") or "").strip() == clean for item in candidates):
            return
        candidates.append({"ref": clean, "source": source})

    def _coord_ref(self, place: dict[str, Any]) -> str:
        lat = self._to_float(place.get("lat"))
        lng = self._to_float(place.get("lng"))
        if lat is None or lng is None:
            return ""
        return f"{lat:.6f},{lng:.6f}"

    def _address_candidates_from_chunks(
        self,
        chunks: list[RetrievedChunk],
        destination: str,
        location_status: LocationStatus,
    ) -> list[str]:
        candidates: list[str] = []
        for chunk in chunks[:4]:
            attraction_name = str(chunk.metadata.get("attraction_name") or "").strip()
            text = str(chunk.text or "")
            if destination and attraction_name and attraction_name != destination and destination not in text:
                continue
            for pattern in (
                r"地址[:：]\s*([^\n。；]{6,80})",
                r"(?:位于|坐落于)([^\n，。；]{6,80})",
            ):
                for match in re.findall(pattern, text):
                    address = str(match or "").strip()
                    address = re.split(r"[（(]", address, maxsplit=1)[0].strip(" ，。；")
                    if not address:
                        continue
                    if not any(token in address for token in ("路", "街", "大道", "号", "弄", "镇", "区", "县", "市", "村")):
                        continue
                    if not address.startswith(("上海", "北京", "天津", "重庆")) and location_status.city:
                        address = f"{location_status.city}{address}"
                    if address not in candidates:
                        candidates.append(address)
        return candidates

    def _normalize_place_name(self, value: str) -> str:
        clean = str(value or "").strip()
        clean = re.sub(r"\s+", "", clean)
        clean = re.sub(r"(省|市|区|县|镇|乡)$", "", clean)
        return clean

    def _matches_current_location(self, destination: str, location_status: LocationStatus) -> bool:
        normalized_destination = self._normalize_place_name(destination)
        if not normalized_destination:
            return False
        for value in (
            location_status.poi,
            location_status.display_name,
            location_status.search_anchor,
            location_status.full_address,
        ):
            normalized_value = self._normalize_place_name(value)
            if not normalized_value:
                continue
            if normalized_destination == normalized_value:
                return True
            if len(normalized_destination) >= 4 and normalized_destination in normalized_value:
                return True
        return False

    def _already_arrived_result(
        self,
        *,
        question: str,
        destination: str,
        origin: str,
        location_status: LocationStatus,
    ) -> ToolResult:
        selected_mode = _route_mode_from_text(question) or "walking"
        summary = f"你当前已经在 {destination} 附近，基本不需要再导航。"
        selected_option = {
            "index": 0,
            "mode": selected_mode,
            "summary": "你已经在目的地附近",
            "distance_meters": 0,
            "duration_seconds": 0,
            "steps": [{"road_name": f"你当前已经在 {destination} 附近", "distance": 0}],
            "deeplink_app_url": "",
            "price": None,
            "toll": None,
            "source": "already_arrived",
            "is_live": True,
        }
        route_data = {
            "planner": "高德地图",
            "tts_tips": selected_option["summary"],
            "distance_meters": 0,
            "duration_seconds": 0,
            "steps": list(selected_option["steps"]),
            "deeplink_app_url": "",
            "mode": selected_mode,
            "requested_mode": _route_mode_from_text(question),
            "route_options": [selected_option],
            "selected_option": selected_option,
            "selected_mode": selected_mode,
            "already_arrived": True,
        }
        status = self.amap_service_client.status_payload()
        return ToolResult(
            self.name,
            True,
            summary,
            data={
                "request": question,
                "location": origin,
                "destination": destination,
                "provider": "高德地图",
                "summary": summary,
                "location_status": location_status.to_dict(),
                "route": route_data,
                "results": [],
                "live_route_options": 1,
                "already_arrived": True,
            },
            sources=[{"source": "高德地图", "type": "route", "attraction_name": destination}],
        )

    def _to_float(self, value: Any) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _candidate_modes(self, question: str, *, route_scope: dict[str, Any] | None = None) -> list[str]:
        requested_mode = _route_mode_from_text(question)
        if requested_mode:
            return [requested_mode]
        distance_hint = route_scope.get("distance_hint_meters") if isinstance(route_scope, dict) else None
        if (
            isinstance(route_scope, dict)
            and route_scope.get("compact_modes")
            and (not distance_hint or float(distance_hint) >= 20_000)
        ):
            return ["driving"]
        return ["walking", "riding", "driving", "transit"]

    def _route_strategy(self, question: str, *, route_scope: dict[str, Any]) -> dict[str, Any]:
        live_modes = self._candidate_modes(question, route_scope=route_scope)
        requested_mode = _route_mode_from_text(question)
        compact_modes = bool(route_scope.get("compact_modes"))
        strategy_name = "default"
        mode_labels: dict[str, str] = {}
        fallback_modes: list[dict[str, str]] = []
        if compact_modes and not requested_mode:
            strategy_name = "cross_city_compact"
            mode_labels["transit"] = "高铁/公共交通"
            fallback_modes.append(
                {
                    "mode": "transit",
                    "display_label": "高铁/公共交通",
                    "summary": "已为你保留高铁/公共交通的地图入口，可以直接打开继续查看路线。",
                }
            )
        return {
            "name": strategy_name,
            "live_modes": live_modes,
            "fallback_modes": fallback_modes,
            "mode_labels": mode_labels,
        }

    def _prune_destination_candidates(
        self,
        candidates: list[dict[str, Any]],
        *,
        route_scope: dict[str, Any],
    ) -> list[dict[str, Any]]:
        if not candidates or not route_scope.get("compact_modes"):
            return candidates
        pruned: list[dict[str, Any]] = []
        coord_added = False
        for candidate in candidates:
            ref = str(candidate.get("ref") or "").strip()
            if not ref:
                continue
            is_coord = bool(re.match(r"^-?\d+(?:\.\d+)?,-?\d+(?:\.\d+)?$", ref))
            if is_coord:
                if coord_added:
                    continue
                coord_added = True
                pruned.append(candidate)
            else:
                pruned.append(candidate)
            if len(pruned) >= 3:
                break
        return pruned or candidates[:2]

    def _build_route_scope(
        self,
        *,
        destination: str,
        location_status: LocationStatus,
        region_hints: list[str],
        resolved_place: dict[str, Any] | None,
    ) -> dict[str, Any]:
        origin_city = self._normalized_region_name(location_status.city)
        origin_province = self._normalized_region_name(location_status.province)
        destination_city = ""
        destination_province = ""
        dest_lat = None
        dest_lng = None
        if isinstance(resolved_place, dict):
            destination_city = self._normalized_region_name(
                str(resolved_place.get("city") or resolved_place.get("city_hint") or "")
            )
            destination_province = self._normalized_region_name(str(resolved_place.get("province") or ""))
            dest_lat = self._to_float(resolved_place.get("lat"))
            dest_lng = self._to_float(resolved_place.get("lng"))
        if not destination_city:
            destination_city = self._infer_city_name(destination, region_hints)
        if not destination_province:
            destination_province = self._infer_province_name(destination, region_hints)
        distance_hint_meters = self._straight_line_distance_meters(
            origin_lat=location_status.lat,
            origin_lng=location_status.lng,
            destination_lat=dest_lat,
            destination_lng=dest_lng,
        )
        is_cross_city = bool(origin_city and destination_city and origin_city != destination_city)
        is_cross_province = bool(origin_province and destination_province and origin_province != destination_province)
        is_long_distance = bool(distance_hint_meters and distance_hint_meters >= 80_000)
        compact_modes = bool(is_long_distance or (distance_hint_meters and (is_cross_city or is_cross_province)))
        return {
            "origin_city": origin_city,
            "origin_province": origin_province,
            "destination_city": destination_city,
            "destination_province": destination_province,
            "distance_hint_meters": int(distance_hint_meters) if distance_hint_meters else None,
            "is_cross_city": is_cross_city,
            "is_cross_province": is_cross_province,
            "is_long_distance": is_long_distance,
            "compact_modes": compact_modes,
        }

    def _normalized_region_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            return ""
        clean = re.sub(r"(特别行政区|自治区|自治州|省|市|区|县)$", "", clean)
        return clean

    def _infer_city_name(self, destination: str, region_hints: list[str]) -> str:
        municipality_match = re.match(r"^(北京|上海|天津|重庆)", str(destination or "").strip())
        if municipality_match:
            return municipality_match.group(1)
        for value in [destination, *region_hints]:
            match = re.search(r"([\u4e00-\u9fff]{2,12})市", str(value or ""))
            if match:
                return self._normalized_region_name(match.group(1))
        return ""

    def _infer_province_name(self, destination: str, region_hints: list[str]) -> str:
        for value in [destination, *region_hints]:
            match = re.search(r"([\u4e00-\u9fff]{2,12})(?:省|自治区|特别行政区)", str(value or ""))
            if match:
                return self._normalized_region_name(match.group(1))
        return self._infer_city_name(destination, region_hints)

    def _straight_line_distance_meters(
        self,
        *,
        origin_lat: float | None,
        origin_lng: float | None,
        destination_lat: float | None,
        destination_lng: float | None,
    ) -> float | None:
        if None in (origin_lat, origin_lng, destination_lat, destination_lng):
            return None
        origin_lat_rad = math.radians(float(origin_lat))
        destination_lat_rad = math.radians(float(destination_lat))
        lat_gap = destination_lat_rad - origin_lat_rad
        lng_gap = math.radians(float(destination_lng) - float(origin_lng))
        haversine = (
            math.sin(lat_gap / 2) ** 2
            + math.cos(origin_lat_rad) * math.cos(destination_lat_rad) * math.sin(lng_gap / 2) ** 2
        )
        return 6_371_000.0 * 2 * math.asin(min(1.0, math.sqrt(haversine)))

    def _summary_for_route(
        self,
        *,
        origin: str,
        destination: str,
        selected_option: dict[str, Any],
        route_options: list[dict[str, Any]],
        live_option_count: int,
    ) -> str:
        label = _route_option_label(selected_option)
        distance_text = _format_distance_text(selected_option.get("distance_meters"))
        duration_text = _format_duration_text(selected_option.get("duration_seconds"))
        details = "，".join(part for part in (distance_text, duration_text) if part)
        if live_option_count > 0:
            base = f"已为你整理从 {origin} 前往 {destination} 的{label}路线。"
            if details:
                return f"{base}{details}。"
            return base
        mode_labels = "、".join(_route_option_label(item) for item in route_options[:3])
        return (
            f"你当前在 {origin}，目的地识别为 {destination}。"
            f"实时路线暂时没有稳定返回，我先为你保留了{mode_labels}的地图入口。"
            "你可以先直接打开导航，我也会继续按你的出行偏好帮你挑更合适的方式。"
        )

    def _option_from_payload(
        self,
        *,
        route_payload: dict[str, Any],
        origin: str,
        destination: str,
        destination_ref: str,
        mode: str,
        city: str,
        origin_ref: str,
        index: int,
        display_label: str = "",
    ) -> dict[str, Any]:
        option = self._fallback_route_option(
            origin=origin,
            destination=destination,
            destination_ref=destination_ref,
            mode=mode,
            city=city,
            origin_ref=origin_ref,
            index=index,
            display_label=display_label,
        )
        route_data = route_payload.get("route") if isinstance(route_payload.get("route"), dict) else {}
        option.update(
            {
                "summary": str(route_payload.get("summary") or route_data.get("tts_tips") or option["summary"]).strip(),
                "distance_meters": route_data.get("distance_meters"),
                "duration_seconds": route_data.get("duration_seconds"),
                "steps": list(route_data.get("steps") or option["steps"]),
                "deeplink_app_url": str(route_data.get("deeplink_app_url") or option["deeplink_app_url"]),
                "price": route_data.get("price"),
                "toll": route_data.get("toll"),
                "polyline_points": route_data.get("polyline_points") or [],
"source": "高德地图",
                "display_label": display_label or str(route_data.get("display_label") or option.get("display_label") or ""),
                "is_live": any(
                    value not in (None, "", 0, "0")
                    for value in (
                        route_data.get("distance_meters"),
                        route_data.get("duration_seconds"),
                    )
                ),
            }
        )
        return option

    def _fallback_route_option(
        self,
        *,
        origin: str,
        destination: str,
        destination_ref: str,
        mode: str,
        city: str,
        origin_ref: str,
        index: int,
        display_label: str = "",
        summary: str = "",
    ) -> dict[str, Any]:
        label = str(display_label or "").strip() or _route_mode_label(mode)
        return {
            "index": index,
            "mode": mode,
            "display_label": label,
            "summary": summary or f"{label}路线入口已准备好",
            "distance_meters": None,
            "duration_seconds": None,
            "steps": [
                {"road_name": f"从 {origin} 出发", "distance": 0},
                {"road_name": f"切换到{label}方案前往 {destination}", "distance": 0},
                {"road_name": "打开地图后按导航指引继续前往", "distance": 0},
            ],
            "deeplink_app_url": self._deeplink(
                origin=origin_ref,
                destination=destination_ref or destination,
                destination_name=destination,
                mode=mode,
                city=city,
            ),
            "price": None,
            "toll": None,
            "source": "高德地图（离线估算）",
            "is_live": False,
        }

    def _deeplink(self, *, origin: str, destination: str, destination_name: str = "", mode: str, city: str) -> str:
        def parse_coord(value: str) -> tuple[float, float] | None:
            try:
                left, right = str(value or "").split(",", 1)
                lat, lng = float(left.strip()), float(right.strip())
                if -90 <= lat <= 90 and -180 <= lng <= 180:
                    return lat, lng
            except (TypeError, ValueError):
                return None
            return None

        origin_coord = parse_coord(origin)
        dest_coord = parse_coord(destination)
        if origin_coord is not None and dest_coord is not None:
            mode_map = {
                "walking": "walk",
                "driving": "car",
                "riding": "ride",
                "transit": "bus",
            }
            params = {
                "from": f"{origin_coord[1]:.6f},{origin_coord[0]:.6f},起点",
                "to": f"{dest_coord[1]:.6f},{dest_coord[0]:.6f},{destination_name or '终点'}",
                "mode": mode_map.get(mode, "walk"),
                "policy": "1",
                "src": "SightSage",
                "coordinate": "gaode",
                "callnative": "1",
            }
            return "https://uri.amap.com/navigation?" + urllib.parse.urlencode(params)

        params: dict[str, str] = {"keyword": destination_name or destination or origin, "src": "SightSage"}
        if city and city != DEFAULT_CITY:
            params["city"] = city
        return "https://uri.amap.com/search?" + urllib.parse.urlencode(params)


    def _resolved_destination(self, resolved_place: dict[str, Any] | None) -> str:
        if not isinstance(resolved_place, dict):
            return ""
        for key in ("resolved_name", "parent_place", "search_anchor"):
            value = str(resolved_place.get(key) or "").strip()
            if value:
                return value
        return ""


class RoutePersonalizeTool:
    name = "route_personalize_tool"

    def run(
        self,
        *,
        route_result: ToolResult,
        question: str,
        profile: dict[str, Any] | None = None,
    ) -> ToolResult:
        if not route_result.ok:
            return ToolResult(self.name, False, "路线个性化推荐需要先拿到可用路线。")
        route = route_result.data.get("route", {}) if isinstance(route_result.data, dict) else {}
        options_raw = route.get("route_options") or [route]
        options = [dict(item) for item in options_raw if isinstance(item, dict)]
        if not options:
            return ToolResult(self.name, False, "当前路线结果里没有可用于推荐的候选方案。")

        requested_mode = _route_mode_from_text(question)
        profile_factors = self._profile_factors(question, profile)
        ranked: list[dict[str, Any]] = []
        for option in options:
            score, reasons = self._score_option(option, profile_factors, requested_mode=requested_mode)
            ranked.append(
                {
                    "option": option,
                    "score": round(score, 2),
                    "reasons": reasons[:4],
                }
            )
        ranked.sort(
            key=lambda item: (
                -float(item.get("score") or 0.0),
                float(item["option"].get("duration_seconds") or 9999999.0),
                float(item["option"].get("distance_meters") or 9999999.0),
            )
        )
        selected = ranked[0]
        selected_option = dict(selected["option"])
        selected_option["personalization_score"] = selected["score"]
        selected_option["personalization_reasons"] = list(selected["reasons"])
        message = self._message(
            selected_option=selected_option,
            reasons=selected["reasons"],
            requested_mode=requested_mode,
        )
        return ToolResult(
            self.name,
            True,
            message,
            data={
                "selected_option_index": selected_option.get("index", 0),
                "selected_option": selected_option,
                "selected_score": selected["score"],
                "ranked_options": [
                    {
                        "index": item["option"].get("index", 0),
                        "mode": item["option"].get("mode", ""),
                        "summary": item["option"].get("summary", ""),
                        "score": item["score"],
                        "reasons": item["reasons"],
                    }
                    for item in ranked
                ],
                "profile_factors": profile_factors,
                "requested_mode": requested_mode,
            },
            sources=route_result.sources,
        )

    def _profile_factors(self, question: str, profile: dict[str, Any] | None = None) -> dict[str, Any]:
        """从用户问题文本和登录画像中提取个性化因子。"""
        profile = profile or {}
        demographics = profile.get("demographics") or {}
        age_range = str(demographics.get("age_range") or profile.get("age_range") or "")
        travel_style = list(profile.get("travel_style") or [])
        group_type = str(profile.get("group_type") or "")
        consumption_level = str(profile.get("consumption_level") or "")
        low_mobility = any(term in question for term in ("老人", "长辈", "孩子", "小孩", "婴儿", "轮椅", "少走路", "走不动"))
        low_mobility = low_mobility or age_range in {"老年", "老人"} or any(
            term in "".join(travel_style) for term in ("轻松", "休闲")
        )

        return {
            "age_range": age_range,
            "group_type": group_type,
            "travel_style": travel_style,
            "consumption_level": consumption_level,
            "low_mobility": low_mobility,
            "family_or_group": any(term in question for term in ("一起", "我们", "带娃", "亲子"))
            or any(term in group_type for term in ("家庭", "亲子", "团体", "小团体")),
        }

    def _score_option(
        self,
        option: dict[str, Any],
        profile_factors: dict[str, Any],
        *,
        requested_mode: str,
    ) -> tuple[float, list[str]]:
        mode = str(option.get("mode") or "").strip().lower() or "walking"
        display_label = str(option.get("display_label") or "").strip()
        distance = float(option.get("distance_meters") or 0.0)
        duration = float(option.get("duration_seconds") or 0.0)
        toll = float(option.get("toll") or 0.0)
        price = float(option.get("price") or 0.0)
        score = 60.0
        reasons: list[str] = []

        if requested_mode and mode == requested_mode:
            score += 24.0
            reasons.append(f"优先尊重你明确提到的{_route_mode_label(mode)}方式")

        if duration > 0:
            score += max(0.0, 14.0 - min(duration / 900.0, 14.0))
        if mode == "walking":
            score += 6.0
            if distance > 1800:
                score -= 20.0
                reasons.append("步行距离偏长")
            if profile_factors.get("low_mobility"):
                score -= 22.0
                reasons.append("你当前更适合少走路的方案")
        elif mode == "transit":
            score += 8.0
            if "高铁" in display_label:
                score += 4.0
                reasons.append("可作为跨城高铁/公共交通的候选方案")
            if profile_factors.get("consumption_level") == "低":
                score += 10.0
                reasons.append("更照顾预算")
            if duration > 5400:
                score -= 8.0
        elif mode == "driving":
            score += 7.0
            if profile_factors.get("family_or_group"):
                score += 10.0
                reasons.append("更适合多人或亲子同行")
            if profile_factors.get("low_mobility"):
                score += 8.0
                reasons.append("能减少步行负担")
            if profile_factors.get("consumption_level") == "低":
                score -= 10.0
            if toll > 0 and profile_factors.get("consumption_level") == "低":
                score -= min(toll / 8.0, 8.0)
        elif mode == "riding":
            score += 4.0
            if profile_factors.get("low_mobility"):
                score -= 18.0
                reasons.append("骑行对当前体力和同行条件不够友好")

        if price > 0 and profile_factors.get("consumption_level") == "低":
            score -= min(price / 2.0, 8.0)

        if not option.get("is_live"):
            score -= 10.0
            if mode == "transit" and "高铁" in display_label:
                reasons.append("当前先保留为跨城公共交通入口，方便你继续跳转规划")
        else:
            score += 8.0
            reasons.append("拿到了可直接用的地图路线结果")

        if not reasons:
            reasons.append("这条方案和你当前的出行条件更贴合")
        return score, reasons

    def _message(
        self,
        *,
        selected_option: dict[str, Any],
        reasons: list[str],
        requested_mode: str,
    ) -> str:
        mode = str(selected_option.get("mode") or "")
        label = _route_option_label(selected_option)
        distance_text = _format_distance_text(selected_option.get("distance_meters"))
        duration_text = _format_duration_text(selected_option.get("duration_seconds"))
        details = "，".join(part for part in (distance_text, duration_text) if part)
        if requested_mode and requested_mode == mode:
            prefix = f"个性化路线建议：继续走{label}方案更合适。"
        else:
            prefix = f"个性化路线建议：我更建议你先选{label}方案。"
        if details:
            prefix = f"{prefix}{details}。"
        elif not selected_option.get("is_live"):
            prefix = f"{prefix}当前实时距离和时长暂未稳定返回，我先按你的出行条件推荐模式。"
        reason_text = "；".join(reason for reason in reasons[:3] if reason)
        if reason_text:
            return f"{prefix}主要原因：{reason_text}。"
        return prefix


class TrafficTool:
    name = "traffic_tool"

    def __init__(self) -> None:
        self.amap_service_client = AmapServiceClient()

    def run(self, question: str, location_status: LocationStatus, location: dict[str, Any] | str | None) -> ToolResult:
        anchor = (
            location_status.poi
            or location_status.display_name
            or location_status.search_anchor
            or location_status.city
            or DEFAULT_CITY
        )
        location_text = ""
        if isinstance(location, dict):
            location_text = str(location.get("name") or location.get("poi") or location.get("full_address") or "").strip()
        elif isinstance(location, str):
            location_text = location.strip()

        # 尝试从 question 中提取更具体的路段信息
        route_hint = location_text or anchor
        if question and question.strip():
            for seg in ("去", "到", "从", "往"):
                if seg in question:
                    # 尝试提取路途描述
                    route_hint = question.strip()
                    break

        traffic = self.amap_service_client.road_traffic(anchor=anchor, location_text=location_text)
        if not traffic:
            # 提供有帮助的兜底建议，而非简单报错
            now = ""
            try:
                import datetime
                now = datetime.datetime.now().strftime("%H:%M")
            except Exception:
                pass
            fallback_parts = [
                f"当前未能获取到{route_hint}的实时路况数据。",
                "景区周边和城市主干道通常在早晚高峰（7:30-9:00、17:30-19:00）车流量较大。",
                "节假日前后热门景区方向可能缓行，建议错峰出行并提前查看高德地图实时路况。",
            ]
            if now:
                h = int(now.split(":")[0]) if ":" in now else 12
                if 7 <= h <= 9:
                    fallback_parts.append("现在正值早高峰，市区主干道可能拥堵，建议预留更多出行时间。")
                elif 17 <= h <= 19:
                    fallback_parts.append("现在正值晚高峰，返程路段可能拥堵，建议预留更多出行时间。")
            return ToolResult(
                self.name,
                True,  # 标记为 ok=True 以免上层认为工具失败
                "".join(fallback_parts),
                data={
                    "summary": "".join(fallback_parts),
                    "mode": "fallback",
                    "location": route_hint,
                },
                sources=[{"source": "local_knowledge", "type": "traffic_fallback", "attraction_name": anchor}],
            )
        summary = str(traffic.get("summary") or "已获取到路况信息。").strip()
        return ToolResult(
            self.name,
            True,
            summary,
            data=traffic,
            sources=[{"source": "高德地图", "type": "traffic", "attraction_name": anchor}],
        )



