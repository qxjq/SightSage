"""tools.scenic"""
from __future__ import annotations

# ── Shared imports, constants, and base types ──
from ._common import *
from ._common import _contains_any
from ..amap_client import AmapPlaceClient, AmapServiceClient


class ScenicQaTool:
    name = "scenic_qa_tool"

    _FACT_TERMS = ("门票", "票价", "多少钱", "收费", "开放时间", "营业时间", "几点开门", "几点关门", "预约", "地址", "电话")

    def __init__(self, place_client: Any | None = None) -> None:
        self.composer = ScenicRecommendationComposer()
        self._place_client = place_client

    def run(self, question: str, chunks: list[RetrievedChunk], *, answer_mode: str = "qa") -> ToolResult:
        if not chunks:
            return ToolResult(self.name, False, "我暂时没有在本地知识库里找到和这个问题直接对应的景点资料。")

        primary = next(
            (chunk for chunk in chunks if str(chunk.metadata.get("source") or "") == "curated_intro"),
            chunks[0],
        )
        attraction_name = str(primary.metadata.get("attraction_name") or "该景点")
        if len(str(primary.text or "")) < 300:
            return ToolResult(self.name, True, str(primary.text or "").strip(), sources=dedupe_sources(chunks))
        if answer_mode == "attraction_facts" or any(term in question for term in self._FACT_TERMS):
            return self._build_fact_result(question, chunks, attraction_name=attraction_name)

        attraction_type = str(primary.metadata.get("attraction_type") or "景点")
        highlights = self._extract_highlights(chunks)
        if not highlights:
            return ToolResult(self.name, False, f"我识别到了 {attraction_name}，但当前知识片段不足以稳定回答。")

        lines = [f"{attraction_name} 属于 {attraction_type}。结合本地知识库，我先给你抓重点："]
        for index, item in enumerate(highlights[:3], start=1):
            lines.append(f"{index}. {item}")
        return ToolResult(self.name, True, "\n".join(lines), sources=dedupe_sources(chunks))

    def _extract_highlights(self, chunks: list[RetrievedChunk]) -> list[str]:
        seen: set[str] = set()
        highlights: list[str] = []
        for chunk in chunks[:4]:
            text = re.sub(r"\s+", " ", chunk.text).strip()
            for segment in re.split(r"[。；;\n]", text):
                clean = segment.strip(" 1234567890.-|")
                if len(clean) < 10 or clean in seen:
                    continue
                if clean.startswith(("景点名称", "景点类型", "景点资料")):
                    continue
                seen.add(clean)
                highlights.append(clean[:88])
                if len(highlights) >= 5:
                    return highlights
        return highlights

    def _build_fact_result(self, question: str, chunks: list[RetrievedChunk], *, attraction_name: str) -> ToolResult:
        combined_text = " ".join(str(getattr(chunk, "text", "") or "") for chunk in chunks[:4])
        primary = chunks[0]
        address = self._extract_address(combined_text, primary.metadata)
        opening = self._extract_opening_info(combined_text)
        ticket = self.composer.extract_ticket_info(combined_text)
        phone = self._extract_phone_info(combined_text)
        reservation = self._extract_reservation_info(combined_text)

        # Try real-time data from Amap for ticket/opening/phone
        live_ticket = ""
        live_opening = ""
        live_phone = ""
        data_source = "本地知识库"
        if self._place_client:
            try:
                live_details = self._place_client.place_details(
                    attraction_name, anchor=attraction_name
                )
                if isinstance(live_details, dict):
                    live_ticket = str(live_details.get("ticket") or live_details.get("price") or "").strip()
                    live_opening = str(live_details.get("opening_hours") or live_details.get("business_hours") or "").strip()
                    live_phone = str(live_details.get("phone") or live_details.get("telephone") or "").strip()
                    if live_ticket or live_opening or live_phone:
                        data_source = "实时查询"
            except Exception:
                pass  # Silently fall back to local KB

        requested = self._requested_fact_labels(question)
        facts: list[tuple[str, str, str]] = [
            ("门票", ticket, live_ticket),
            ("开放时间", opening, live_opening),
            ("地址", address, ""),
            ("电话", phone, live_phone),
            ("预约", reservation, ""),
        ]
        if requested:
            facts = [item for item in facts if item[0] in requested]

        lines = [f"围绕 {attraction_name}，我先整理到这些信息（数据来源：{data_source}）："]
        added = 0
        missing_requested: list[str] = []
        for label, local_val, live_val in facts:
            # Prefer live data for ticket/opening/phone; local for address/reservation
            final = live_val if live_val else str(local_val or "").strip()
            if not final or final == "当前检索未明确":
                # Try local if live is unavailable
                final = str(local_val or "").strip()
                if not final or final == "当前检索未明确":
                    if requested and label in requested:
                        missing_requested.append(label)
                    continue
            source_tag = " [实时]" if (live_val and label in ("门票", "开放时间", "电话")) else ""
            lines.append(f"{label}：{final}{source_tag}")
            added += 1
        if not added:
            highlights = self._extract_highlights(chunks)
            if not highlights:
                return ToolResult(self.name, False, f"我识别到了 {attraction_name}，但当前知识片段里还没有稳定的事实信息。")
            lines.append("当前知识片段里没有稳定抽到门票、时间或地址，我先补充一个景点亮点：")
            lines.append(f"亮点：{highlights[0]}")
        # 用户特意问了但本地和实时都没查到 → 返回失败让上层触发 web_search
        if missing_requested:
            missing_labels = "、".join(missing_requested)
            lines.append(f"⚠️ {missing_labels}在本地知识库和高德地图中均未找到，需要联网搜索补充。")
            return ToolResult(self.name, False, "\n".join(lines), sources=dedupe_sources(chunks))
        return ToolResult(self.name, True, "\n".join(lines), sources=dedupe_sources(chunks))

    def _requested_fact_labels(self, question: str) -> list[str]:
        requested: list[str] = []
        mapping = {
            "门票": ("门票", "票价", "多少钱", "收费"),
            "开放时间": ("开放时间", "营业时间", "几点开门", "几点关门"),
            "地址": ("地址",),
            "电话": ("电话", "联系方式", "咨询电话"),
            "预约": ("预约",),
        }
        for label, terms in mapping.items():
            if any(term in question for term in terms):
                requested.append(label)
        return requested

    def _extract_opening_info(self, text: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return "当前检索未明确"
        patterns = (
            r"(?:开放时间|营业时间|开园时间|开放时段)[^。；\n]{0,40}",
            r"\d{1,2}[:：]?\d{0,2}\s*(?:-|至|到|~|—)\s*\d{1,2}[:：]?\d{0,2}",
        )
        for pattern in patterns:
            match = re.search(pattern, clean, flags=re.IGNORECASE)
            if match:
                return match.group(0).strip(" ，；。")
        return "当前检索未明确"

    def _extract_address(self, text: str, metadata: dict[str, Any]) -> str:
        for key in ("address", "district", "city", "province"):
            value = str(metadata.get(key) or "").strip()
            if key == "address" and len(value) >= 4:
                return value
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        patterns = (
            r"(?:位于|坐落于|地处)([^。；\n]{4,80})",
            r"(?:地址[:：])([^。；\n]{4,80})",
        )
        for pattern in patterns:
            match = re.search(pattern, clean)
            if not match:
                continue
            address = match.group(1).strip(" ，；。：:")
            address = re.split(r"(?:，是|，由|，于|，紧邻|，毗邻|，为)", address, maxsplit=1)[0]
            if len(address) >= 4:
                return address
        pieces = [str(metadata.get("city") or "").strip(), str(metadata.get("district") or "").strip()]
        return "".join(piece for piece in pieces if piece) or "当前检索未明确"

    def _extract_phone_info(self, text: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return "当前检索未明确"
        patterns = (
            r"(?:电话|咨询电话|服务热线|联系电话)[:：]?\s*([0-9\-]{7,20})",
            r"([0-9]{3,4}-[0-9]{7,8})",
        )
        for pattern in patterns:
            match = re.search(pattern, clean)
            if match:
                return match.group(1).strip()
        return "当前检索未明确"

    def _extract_reservation_info(self, text: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return "当前检索未明确"
        for segment in re.split(r"[。；\n]", clean):
            piece = segment.strip(" ，；。")
            if piece and "预约" in piece:
                return piece[:60]
        return "当前检索未明确"


class ScenicRecommendationComposer:
    STRONG_SCENIC_NAME_PATTERN = re.compile(
        r"([A-Za-z0-9\u4e00-\u9fa5]{2,16}(?:湿地公园|博物馆|美术馆|纪念馆|动物园|植物园|游乐园|乐园|古镇|古街|古城|公园|园林|景区|故居|书院|水乡|名胜区|风景区))"
    )
    WEAK_SCENIC_NAME_PATTERN = re.compile(
        r"([A-Za-z0-9\u4e00-\u9fa5]{2,8}(?:山|湖|寺|塔|桥|街|巷|府|宫|庙|谷|江|河|岛|洞|馆|城|村))"
    )
    SCENIC_SUFFIXES = (
        "湿地公园",
        "博物馆",
        "美术馆",
        "纪念馆",
        "动物园",
        "植物园",
        "游乐园",
        "乐园",
        "古镇",
        "古街",
        "古城",
        "公园",
        "园林",
        "景区",
        "故居",
        "书院",
        "水乡",
        "名胜区",
        "风景区",
        "山",
        "湖",
        "寺",
        "塔",
        "桥",
        "街",
        "巷",
        "府",
        "宫",
        "庙",
        "谷",
        "江",
        "河",
        "岛",
        "洞",
        "馆",
        "城",
        "村",
    )
    GENERIC_NAMES = {
        "旅游景点",
        "景点推荐",
        "景点大全",
        "旅游攻略",
        "好玩的地方",
        "值得去的地方",
        "周边景点",
        "热门景点",
        "旅游景区",
    }
    WEAK_SCENIC_SUFFIXES = (
        "山",
        "湖",
        "寺",
        "塔",
        "桥",
        "街",
        "巷",
        "府",
        "宫",
        "庙",
        "谷",
        "江",
        "河",
        "岛",
        "洞",
        "馆",
        "城",
        "村",
    )
    INVALID_NAME_FRAGMENTS = (
        "有什么好玩的地方",
        "有哪些旅游景点",
        "旅游景点",
        "景点推荐",
        "出来还早",
        "早的话就",
        "早的话",
        "然后就去",
        "然后去",
        "可以去",
        "就去",
        "就在",
        "逛逛",
        "好玩的地方",
        "值得去的地方",
    )
    LEADING_NAME_NOISE = re.compile(
        r"^(?:如果|要是|出来还早的话就|出来还早的话|出来还早|还早的话就|还早的话|早的话就|早的话|先去|先到|可以先去|可以去|不妨去|随后去|然后就去|然后去|再去|就去|就在|逛逛|和|与|及|去|到)+"
    )

    def build_from_hits(
        self,
        question: str,
        hits: list[SearchHit],
        *,
        anchor: str = "",
        current_location_search: bool = False,
        requested_count: int | None = None,
    ) -> str | None:
        if not hits or not self._looks_like_recommend_question(question):
            return None

        target_count = max(3, min(requested_count or 5, 6))
        if current_location_search:
            candidates = self._candidate_names_from_hit_titles(hits, limit=target_count + 3)
        else:
            candidates = self._extract_candidate_names(question, hits, anchor=anchor, limit=target_count + 3)
        if not candidates:
            return None

        picked_names = candidates[:target_count]
        if requested_count and len(picked_names) < requested_count:
            intro = f"目前先基于已检索到的结果，给你整理出 {len(picked_names)} 个更值得去的具体景区："
        elif current_location_search:
            intro = "我按你当前定位 20km 内，先整理出这些更值得去的具体景区："
        elif anchor:
            intro = f"围绕「{anchor}」附近，我先整理出这些更值得去的具体景区："
        else:
            intro = "根据当前检索结果，我先整理出这些更值得去的具体景区："

        lines = [intro]
        for index, name in enumerate(picked_names, start=1):
            combined_text = " ".join(self._related_texts(name, hits))
            lines.append(f"{index}. {name}")
            lines.append(f"类型：{self._infer_type(name, combined_text)}")
            lines.append(f"门票：{self.extract_ticket_info(combined_text)}")
            lines.append(f"亮点：{self.extract_highlight(combined_text, fallback=name)}")
        return "\n".join(lines)

    def _candidate_names_from_hit_titles(self, hits: list[SearchHit], *, limit: int) -> list[str]:
        candidates: list[str] = []
        for hit in hits:
            title = self._clean_candidate_name(self._normalize_title(hit.title))
            if not title or title in candidates or title in self.GENERIC_NAMES:
                continue
            if len(title) < 2 or len(title) > 20:
                continue
            candidates.append(title)
            if len(candidates) >= limit:
                break
        return candidates

    def _looks_like_recommend_question(self, question: str) -> bool:
        recommend_terms = ("推荐", "景点", "好玩", "游玩", "玩的地方", "值得去", "值得游玩", "攻略", "一日游", "两日游")
        return any(term in question for term in recommend_terms)

    def _extract_candidate_names(
        self,
        question: str,
        hits: list[SearchHit],
        *,
        anchor: str,
        limit: int,
    ) -> list[str]:
        scored: dict[str, int] = {}
        for hit in hits[:8]:
            title = self._normalize_title(hit.title)
            clean_title = self._clean_candidate_name(title)
            snippet = re.sub(r"\s+", " ", str(hit.snippet or "")).strip()
            per_hit: list[str] = []
            if clean_title and self._is_reasonable_name(clean_title, question, anchor):
                per_hit.append(clean_title)
            per_hit.extend(self._extract_names_from_text(title))
            per_hit.extend(self._extract_names_from_text(snippet))

            seen_in_hit: set[str] = set()
            for rank, candidate in enumerate(per_hit):
                clean = self._clean_candidate_name(candidate)
                if clean in seen_in_hit or not self._is_reasonable_name(clean, question, anchor):
                    continue
                seen_in_hit.add(clean)
                score = 0
                if clean == clean_title:
                    score += 8
                if clean in title:
                    score += 6
                if clean in snippet:
                    score += 3
                score += max(0, 3 - rank)
                scored[clean] = scored.get(clean, 0) + score

        ordered = sorted(scored.items(), key=lambda item: (-item[1], len(item[0])))
        return [name for name, _ in ordered[:limit]]

    def _normalize_title(self, title: str) -> str:
        clean = re.sub(r"\s+", " ", str(title or "")).strip()
        if not clean:
            return ""
        parts = [part.strip() for part in re.split(r"[|｜\-—_·•/（(【\[]", clean) if part.strip()]
        for part in parts:
            if any(part.endswith(suffix) for suffix in self.SCENIC_SUFFIXES):
                return part
        return parts[0] if parts else clean

    def _extract_names_from_text(self, text: str) -> list[str]:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return []
        candidates: list[str] = []
        for pattern in (self.STRONG_SCENIC_NAME_PATTERN, self.WEAK_SCENIC_NAME_PATTERN):
            for match in pattern.findall(clean):
                candidate = self._clean_candidate_name(match)
                for expanded in self._expand_compound_candidate(candidate):
                    if expanded and expanded not in candidates:
                        candidates.append(expanded)
        return candidates

    def _is_reasonable_name(self, name: str, question: str, anchor: str) -> bool:
        clean = self._clean_candidate_name(name)
        if not clean or clean in self.GENERIC_NAMES:
            return False
        if len(clean) < 2 or len(clean) > 16:
            return False
        if clean.endswith(("景点", "地方", "路线", "攻略", "门票")):
            return False
        if any(fragment in clean for fragment in self.INVALID_NAME_FRAGMENTS):
            return False
        if anchor:
            anchor_clean = anchor.strip()
            if clean == anchor_clean or clean == anchor_clean.rstrip("市区县"):
                return False
        if clean == question.strip():
            return False
        if self._has_weak_suffix(clean):
            if len(clean) < 3 or len(clean) > 8:
                return False
            if any(marker in clean for marker in ("如果", "的话", "然后", "出来", "可以", "这个", "那个", "这里", "那里")):
                return False
        return any(clean.endswith(suffix) for suffix in self.SCENIC_SUFFIXES)

    def _clean_candidate_name(self, name: str) -> str:
        clean = str(name or "").strip(" ，。；：:()（）[]【】")
        clean = self.LEADING_NAME_NOISE.sub("", clean).strip(" ，。；：:()（）[]【】")
        return clean

    def _expand_compound_candidate(self, candidate: str) -> list[str]:
        clean = self._clean_candidate_name(candidate)
        if not clean:
            return []
        pieces = [
            self._clean_candidate_name(part)
            for part in re.split(r"[和与及、，,]", clean)
        ]
        scenic_pieces = [
            part for part in pieces if part and any(part.endswith(suffix) for suffix in self.SCENIC_SUFFIXES)
        ]
        if len(scenic_pieces) >= 2:
            return scenic_pieces
        return [clean]

    def _has_weak_suffix(self, name: str) -> bool:
        return any(name.endswith(suffix) for suffix in self.WEAK_SCENIC_SUFFIXES)

    def _related_texts(self, name: str, hits: list[SearchHit]) -> list[str]:
        related: list[str] = []
        for hit in hits:
            text = f"{hit.title} {hit.snippet}".strip()
            if name in text:
                related.append(re.sub(r"\s+", " ", text))
        return related or [f"{hits[0].title} {hits[0].snippet}".strip()]

    def _infer_type(self, name: str, text: str) -> str:
        combined = f"{name} {text}"
        if any(token in combined for token in ("古镇", "古街", "古城", "水乡")):
            return "古镇/历史街区"
        if any(token in combined for token in ("博物馆", "美术馆", "纪念馆", "展馆")):
            return "博物馆/展馆"
        if any(token in combined for token in ("寺", "庙", "塔", "府", "宫", "故居", "书院")):
            return "人文古迹"
        if any(token in combined for token in ("乐园", "动物园", "植物园")):
            return "休闲乐园"
        if any(token in combined for token in ("湖", "江", "河", "岛", "湿地", "公园")):
            return "自然风光"
        if any(token in combined for token in ("山", "谷", "洞")):
            return "山水景观"
        if any(token in combined for token in ("园林", "拙政园", "留园", "园")) and "公园" not in combined:
            return "园林"
        return "景区"

    def extract_ticket_info(self, text: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return "当前检索未明确"
        for pattern in (
            r"(?:门票|票价|成人票|全票)[^。；\n]{0,32}?(?:免费|免票|\d+(?:\.\d+)?\s*元)",
            r"(?:免费|免票)[^。；\n]{0,18}",
            r"\d+(?:\.\d+)?\s*元[^。；\n]{0,20}",
        ):
            match = re.search(pattern, clean, flags=re.IGNORECASE)
            if match:
                return match.group(0).strip(" ，；。")
        if "门票" in clean or "票价" in clean:
            for segment in re.split(r"[。；\n]", clean):
                candidate = segment.strip(" ，；。")
                if candidate and ("门票" in candidate or "票价" in candidate):
                    return candidate[:40]
        return "当前检索未明确"

    def extract_highlight(self, text: str, *, fallback: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return f"{fallback}值得顺路关注。"

        segments = [segment.strip(" 1234567890.-|，；。") for segment in re.split(r"[。；\n]", clean)]
        preferred_keywords = ("适合", "可以", "拥有", "闻名", "特色", "体验", "风光", "夜景", "拍照", "打卡")
        for segment in segments:
            if len(segment) < 10:
                continue
            if any(token in segment for token in ("门票", "票价", "营业", "开放", "地址", "电话", "交通")):
                continue
            if any(keyword in segment for keyword in preferred_keywords):
                return segment[:48]
        for segment in segments:
            if len(segment) >= 10 and not any(token in segment for token in ("门票", "票价", "营业", "开放")):
                return segment[:48]
        return f"{fallback}是当前检索到的高相关景区。"


class RecommendTool:
    name = "recommend_tool"

    def __init__(self) -> None:
        self.composer = ScenicRecommendationComposer()

    def run(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        profile: dict[str, Any] | None,
        requested_count: int | None = None,
        *,
        intent_mode: str = "attraction_recommend",
        region_anchor: str = "",
    ) -> ToolResult:
        del question
        if not chunks:
            return ToolResult(self.name, False, "当前没有足够的本地景点资料可用于推荐。")

        target_count = max(1, min(requested_count or 3, 8))
        grouped: dict[str, dict[str, Any]] = {}
        ordered_names: list[str] = []
        for chunk in chunks:
            name = str(chunk.metadata.get("attraction_name") or "").strip()
            if not name:
                continue
            if name not in grouped:
                grouped[name] = {
                    "type": str(chunk.metadata.get("attraction_type") or "景区").strip() or "景区",
                    "texts": [],
                    "score": float(getattr(chunk, "score", 0.0) or 0.0),
                    "city": str(chunk.metadata.get("city") or "").strip(),
                    "district": str(chunk.metadata.get("district") or "").strip(),
                    "themes": list(chunk.metadata.get("themes") or []),
                    "summary": str(chunk.metadata.get("summary") or "").strip(),
                }
                ordered_names.append(name)
            grouped[name]["texts"].append(str(getattr(chunk, "text", "") or ""))
            grouped[name]["score"] = max(grouped[name]["score"], float(getattr(chunk, "score", 0.0) or 0.0))
            if not grouped[name]["city"]:
                grouped[name]["city"] = str(chunk.metadata.get("city") or "").strip()
            if not grouped[name]["district"]:
                grouped[name]["district"] = str(chunk.metadata.get("district") or "").strip()
            if not grouped[name]["summary"]:
                grouped[name]["summary"] = str(chunk.metadata.get("summary") or "").strip()
            for theme in list(chunk.metadata.get("themes") or []):
                if theme not in grouped[name]["themes"]:
                    grouped[name]["themes"].append(theme)

        ordered_names.sort(key=lambda item: grouped[item]["score"], reverse=True)
        picked_names = ordered_names[:target_count]
        if not picked_names:
            return ToolResult(self.name, False, "当前没有足够的本地景点资料可用于推荐。")

        if intent_mode == "region_discovery":
            anchor_text = region_anchor or "这个区域"
            intro = f"围绕「{anchor_text}」，我先基于本地知识库给你整理出 {len(picked_names)} 个更值得去的具体景点："
        elif requested_count and len(picked_names) < requested_count:
            intro = f"目前先基于已检索到的结果，给你整理出 {len(picked_names)} 个更值得去的具体景点："
        elif profile and profile.get("preferred_types"):
            intro = f"根据你的历史偏好和本地资料，我优先给你推荐 {len(picked_names)} 个具体景点："
        else:
            intro = f"我先基于本地景点资料，给你推荐 {len(picked_names)} 个具体景区："

        lines = [intro]
        for index, name in enumerate(picked_names, start=1):
            item = grouped[name]
            combined_text = " ".join(item["texts"]) or item["summary"]
            lines.append(f"{index}. {name}")
            location_parts = [part for part in [item["city"], item["district"]] if part]
            if location_parts:
                lines.append(f"所在：{' / '.join(location_parts[:2])}")
            lines.append(f"类型：{item['type']}")
            if item["themes"]:
                lines.append(f"适合：{'、'.join(item['themes'][:3])}")
            lines.append(f"门票：{self.composer.extract_ticket_info(combined_text)}")
            lines.append(f"亮点：{self.composer.extract_highlight(combined_text, fallback=name)}")

        return ToolResult(self.name, True, "\n".join(lines), sources=dedupe_sources(chunks))



class ScenicPlaceResolverTool:
    name = "scenic_place_resolver_tool"

    _CURRENT_LOCATION_TERMS = ("这里", "这边", "我这里", "当前位置", "当前定位", "附近")
    _CONTEXT_REFERENCE_TERMS = ("那里", "那边", "刚才那个地方", "刚才那个景点", "这个地方")
    _GENERIC_ATTRACTION_TOKENS = {
        "景点",
        "景区",
        "园区",
        "公园",
        "古镇",
        "古街",
        "古城",
        "乐园",
        "游乐园",
        "动物园",
        "植物园",
        "博物馆",
        "美术馆",
        "图书馆",
        "水乐园",
        "湿地公园",
        "名胜区",
        "风景区",
        "度假区",
        "旅游度假区",
        "车站",
        "机场",
        "校区",
        "大学",
    }
    _INTERNAL_POI_TERMS = (
        "东门",
        "西门",
        "南门",
        "北门",
        "大门",
        "入口",
        "出口",
        "游客中心",
        "服务台",
        "停车场",
        "卫生间",
        "厕所",
        "洗手间",
        "餐厅",
        "休息区",
        "医务室",
        "充电点",
        "母婴室",
    )

    def __init__(
        self,
        *,
        attraction_names: list[str],
        context_store: Any,
        amap_service_client: AmapServiceClient | None = None,
        place_client: AmapPlaceClient | None = None,
    ) -> None:
        self.attraction_names = [str(name or "").strip() for name in attraction_names if str(name or "").strip()]
        self.context_store = context_store
        self.amap_service_client = amap_service_client or AmapServiceClient()
        self.place_client = place_client or AmapPlaceClient()

    def run(
        self,
        *,
        text: str,
        session_id: str,
        location_status: LocationStatus,
        place_hint: str | None = None,
        allow_map_lookup: bool = False,
    ) -> ToolResult:
        raw_text = str(place_hint or self._extract_place_text(text) or text or "").strip()
        context = self.context_store.load(session_id) if self.context_store else {}

        if self._is_current_location_reference(raw_text):
            place = self._place_from_current_location(raw_text, location_status, allow_map_lookup=allow_map_lookup)
            if place:
                return self._build_result(place, ok=True)

        if self._should_bias_to_current_location(text, raw_text, location_status):
            place = self._place_from_current_location(raw_text, location_status, allow_map_lookup=allow_map_lookup)
            if place:
                return self._build_result(place, ok=True)

        if self._is_context_reference(raw_text):
            place = self._place_from_context(raw_text, context)
            if place:
                return self._build_result(place, ok=True)

        place = self._resolve_internal_poi(raw_text, context, location_status)
        if place:
            return self._build_result(place, ok=True)

        place = self._resolve_local_attraction(raw_text)
        if place:
            return self._build_result(place, ok=True)

        if allow_map_lookup:
            place = self._resolve_with_map(raw_text, location_status)
            if place:
                return self._build_result(place, ok=True)

        candidates = self._candidate_attractions(raw_text)
        return self._build_result(
            {
                "raw_text": raw_text,
                "resolved_name": raw_text,
                "place_type": "unknown_place",
                "source": "resolver_unresolved",
                "confidence": 0.2,
                "needs_disambiguation": bool(candidates),
                "candidates": candidates[:5],
            },
            ok=False,
        )

    def _build_result(self, place: dict[str, Any], *, ok: bool) -> ToolResult:
        data = {
            "raw_text": str(place.get("raw_text") or "").strip(),
            "place": place,
            "candidates": list(place.get("candidates") or []),
            "needs_disambiguation": bool(place.get("needs_disambiguation")),
        }
        sources = []
        source_name = str(place.get("source") or "").strip()
        if source_name:
            sources.append({"source": source_name, "type": "place_resolution"})
        return ToolResult(self.name, ok, "", data=data, sources=sources)

    def _extract_place_text(self, text: str) -> str:
        question = str(text or "").strip()
        patterns = (
            r"(?:从|去|到|在)([^，。！？?]{2,24})(?:怎么走|在哪|附近|周边)",
            r"([^，。！？?]{2,24})(?:附近|周边)(?:的)?(?:厕所|洗手间|卫生间|游客中心|停车场|出口|入口)",
        )
        for pattern in patterns:
            match = re.search(pattern, question)
            if match:
                return self._clean_place_text(match.group(1))
        for name in self.attraction_names:
            if name and name in question:
                return name
        return self._clean_place_text(question)

    def _clean_place_text(self, value: str) -> str:
        clean = str(value or "").strip()
        clean = re.sub(r"^(?:帮我|请问|我想|我需要|麻烦|请帮我|给我)(?:看下|看看|找找|查下|查一下)?", "", clean)
        clean = re.sub(r"^(?:找找|找一下|找一找|找|查查|查一下|查|看下|看一下|看一眼)", "", clean)
        clean = re.sub(r"(?:最近的|附近的|周边的|哪里有|在哪|在哪儿|在哪里|位置|怎么走|帮我找找|帮我找一下)$", "", clean)
        return clean.strip(" ，。！？?()（）[]")

    def _normalize_place_name(self, value: str) -> str:
        clean = str(value or "").strip()
        clean = re.sub(r"\s+", "", clean)
        clean = re.sub(r"(省|市|区|县|镇|乡)$", "", clean)
        return clean

    def _matches_current_location(self, candidate: str, location_status: LocationStatus) -> bool:
        normalized_candidate = self._normalize_place_name(candidate)
        if not normalized_candidate:
            return False

        administrative_values = {
            self._normalize_place_name(location_status.province),
            self._normalize_place_name(location_status.city),
            self._normalize_place_name(location_status.district),
        }
        administrative_values.discard("")
        if normalized_candidate in administrative_values:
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
            if normalized_candidate == normalized_value:
                return True
            if len(normalized_candidate) >= 4 and (
                normalized_candidate in normalized_value or normalized_value in normalized_candidate
            ):
                return True
        return False

    def _looks_like_nearby_service_request(self, text: str) -> bool:
        question = str(text or "")
        return _contains_any(question, SERVICE_TERMS) and (
            _contains_any(question, NEARBY_TERMS)
            or any(term in question for term in self._INTERNAL_POI_TERMS)
        )

    def _should_bias_to_current_location(
        self,
        text: str,
        raw_text: str,
        location_status: LocationStatus,
    ) -> bool:
        if location_status.lat is None or location_status.lng is None:
            return False
        if not self._looks_like_nearby_service_request(text):
            return False
        clean_raw_text = self._clean_place_text(raw_text)
        if self._looks_like_generic_place_reference(clean_raw_text):
            return True
        return self._matches_current_location(clean_raw_text, location_status)

    def _looks_like_generic_place_reference(self, text: str) -> bool:
        clean = self._normalize_place_name(self._clean_place_text(text))
        if not clean:
            return True
        if _contains_any(clean, NEARBY_TERMS) or _contains_any(clean, SERVICE_TERMS):
            return True
        normalized_refs = {self._normalize_place_name(item) for item in GENERIC_LOCATION_REFERENCES}
        normalized_refs.discard("")
        if clean in normalized_refs:
            return True
        return any(clean.startswith(prefix) for prefix in normalized_refs if len(prefix) >= 2)

    def _is_current_location_reference(self, text: str) -> bool:
        question = str(text or "")
        return any(term in question for term in self._CURRENT_LOCATION_TERMS)

    def _is_context_reference(self, text: str) -> bool:
        question = str(text or "")
        return any(term in question for term in self._CONTEXT_REFERENCE_TERMS)

    def _place_from_current_location(
        self,
        raw_text: str,
        location_status: LocationStatus,
        *,
        allow_map_lookup: bool,
    ) -> dict[str, Any] | None:
        resolved_name = location_status.display_name or location_status.poi or location_status.search_anchor
        place = {
            "raw_text": raw_text or "当前位置",
            "resolved_name": resolved_name or "当前位置",
            "place_type": "current_location",
            "lat": location_status.lat,
            "lng": location_status.lng,
            "coord_text": location_status.coord_text(),
            "search_anchor": location_status.search_anchor or resolved_name,
            "display_name": location_status.display_name or resolved_name,
            "source": "app_location",
            "confidence": 0.92 if location_status.lat is not None and location_status.lng is not None else 0.76,
            "needs_disambiguation": False,
        }
        if place["search_anchor"] or place["coord_text"]:
            return place
        if allow_map_lookup and location_status.lat is not None and location_status.lng is not None:
            geo = self.amap_service_client.reverse_geocode(lat=location_status.lat, lng=location_status.lng)
            address = str(geo.get("address") or geo.get("poi") or "").strip()
            if address:
                place.update(
                    {
                        "resolved_name": address,
                        "search_anchor": address,
                        "display_name": address,
                        "source": "amap_reverse_geocode",
                        "confidence": 0.84,
                    }
                )
                return place
        return None

    def _place_from_context(self, raw_text: str, context: dict[str, Any]) -> dict[str, Any] | None:
        current_focus = context.get("current_focus") or {}
        focus_name = str(current_focus.get("attraction_name") or "").strip()
        if focus_name:
            return {
                "raw_text": raw_text,
                "resolved_name": focus_name,
                "place_type": "context_focus",
                "search_anchor": focus_name,
                "parent_place": focus_name,
                "source": "session_current_focus",
                "confidence": 0.8,
                "needs_disambiguation": False,
            }
        recent_turns = list(context.get("recent_turns") or [])
        for turn in reversed(recent_turns[-3:]):
            user_text = str((turn or {}).get("user") or "")
            for name in self.attraction_names:
                if name and name in user_text:
                    return {
                        "raw_text": raw_text,
                        "resolved_name": name,
                        "place_type": "recent_turn_reference",
                        "search_anchor": name,
                        "parent_place": name,
                        "source": "session_recent_turn",
                        "confidence": 0.68,
                        "needs_disambiguation": False,
                    }
        return None

    def _resolve_local_attraction(self, raw_text: str) -> dict[str, Any] | None:
        clean = self._clean_place_text(raw_text)
        if not clean:
            return None
        for name in self.attraction_names:
            if name == clean or (name and name in clean):
                return {
                    "raw_text": raw_text,
                    "resolved_name": name,
                    "place_type": "scenic_area",
                    "search_anchor": name,
                    "source": "local_attraction_exact",
                    "confidence": 0.95,
                    "needs_disambiguation": False,
                }

        best_name = ""
        best_length = 0
        for name in self.attraction_names:
            for length in range(min(len(name), len(clean), 8), 1, -1):
                for start in range(0, len(name) - length + 1):
                    token = name[start : start + length]
                    if (
                        token
                        and token not in self._GENERIC_ATTRACTION_TOKENS
                        and token in clean
                        and length > best_length
                    ):
                        best_name = name
                        best_length = length
        if best_name and best_length >= 3:
            return {
                "raw_text": raw_text,
                "resolved_name": best_name,
                "place_type": "scenic_area",
                "search_anchor": best_name,
                "source": "local_attraction_fuzzy",
                "confidence": min(0.88, 0.55 + best_length * 0.07),
                "needs_disambiguation": False,
            }
        return None

    def _resolve_internal_poi(
        self,
        raw_text: str,
        context: dict[str, Any],
        location_status: LocationStatus,
    ) -> dict[str, Any] | None:
        matched_term = next((term for term in self._INTERNAL_POI_TERMS if term in raw_text), "")
        if not matched_term:
            return None
        scenic_match = self._resolve_local_attraction(raw_text)
        parent = str((scenic_match or {}).get("resolved_name") or "").strip()
        current_focus = context.get("current_focus") or {}
        if not parent:
            parent = str(current_focus.get("attraction_name") or "").strip()
        if not parent:
            parent = location_status.poi or location_status.display_name or location_status.search_anchor
        resolved_name = f"{parent}{matched_term}" if parent and matched_term not in parent else (parent or matched_term)
        return {
            "raw_text": raw_text,
            "resolved_name": resolved_name or matched_term,
            "place_type": "internal_poi",
            "poi_category": matched_term,
            "parent_place": parent,
            "search_anchor": parent or matched_term,
            "lat": location_status.lat,
            "lng": location_status.lng,
            "coord_text": location_status.coord_text(),
            "source": "internal_poi_rule",
            "confidence": 0.7 if parent else 0.52,
            "needs_disambiguation": not bool(parent),
        }

    def _resolve_with_map(self, raw_text: str, location_status: LocationStatus) -> dict[str, Any] | None:
        clean = self._clean_place_text(raw_text)
        if location_status.lat is not None and location_status.lng is not None and self._is_current_location_reference(raw_text):
            geo = self.amap_service_client.reverse_geocode(lat=location_status.lat, lng=location_status.lng)
            address = str(geo.get("address") or geo.get("poi") or "").strip()
            if address:
                return {
                    "raw_text": raw_text,
                    "resolved_name": address,
                    "place_type": "current_location",
                    "lat": location_status.lat,
                    "lng": location_status.lng,
                    "coord_text": location_status.coord_text(),
                    "search_anchor": address,
                    "display_name": address,
                    "source": "amap_reverse_geocode",
                    "confidence": 0.83,
                    "needs_disambiguation": False,
                }
        if not clean:
            return None
        anchor = location_status.city or location_status.district or location_status.search_anchor or DEFAULT_CITY
        hits = self.place_client.search(anchor=anchor, question=clean, limit=3)
        if not hits:
            hits = self.amap_service_client.search_places(query=clean, anchor=anchor, limit=3)
        if not hits:
            return {
                "raw_text": raw_text,
                "resolved_name": clean,
                "place_type": "explicit_place_literal",
                "search_anchor": clean,
                "display_name": clean,
                "source": "literal_place_fallback",
                "confidence": 0.45,
                "needs_disambiguation": False,
            }
        top = hits[0]
        return {
            "raw_text": raw_text,
            "resolved_name": top.title,
            "place_type": "map_place",
            "search_anchor": top.title,
            "display_name": top.title,
            "address": top.snippet,
            "candidates": [{"name": hit.title, "snippet": hit.snippet} for hit in hits[:3]],
            "source": top.source or "amap_place_search",
            "confidence": 0.72,
            "needs_disambiguation": False,
        }

    def _candidate_attractions(self, raw_text: str) -> list[dict[str, Any]]:
        clean = self._clean_place_text(raw_text)
        tokens = [token for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", clean) if len(token) >= 2]
        candidates: list[dict[str, Any]] = []
        for name in self.attraction_names:
            score = 0
            for token in tokens:
                if token in name:
                    score += len(token)
            if score:
                candidates.append({"name": name, "score": score, "source": "local_attraction_candidate"})
        candidates.sort(key=lambda item: int(item.get("score") or 0), reverse=True)
        return candidates[:5]



