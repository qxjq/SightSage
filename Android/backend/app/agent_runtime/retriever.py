from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import (
    BGE_BATCH_SIZE,
    BGE_CANDIDATE_MULTIPLIER,
    BGE_INDEX_CACHE_PATH,
    BGE_MODEL_PATH,
    DEFAULT_TOP_K,
    EMBEDDING_PROVIDER,
    SCENIC_INDEX_PATH,
)

try:
    from .embeddings import BgeSemanticRetriever, TfidfRetriever
except Exception:  # pragma: no cover - optional acceleration
    BgeSemanticRetriever = None  # type: ignore[assignment]
    TfidfRetriever = None  # type: ignore[assignment]


THEME_KEYWORDS: dict[str, tuple[str, ...]] = {
    "拍照打卡": ("拍照", "打卡", "出片", "夜景", "观景", "地标", "古风", "汉服"),
    "亲子游": ("亲子", "带娃", "儿童", "家庭", "小孩", "孩子"),
    "历史文化": ("历史", "文化", "博物馆", "古镇", "古街", "遗址", "文物", "书院"),
    "自然风光": ("自然", "风景", "湿地", "森林", "公园", "湖", "山", "花海"),
    "刺激游乐": ("过山车", "刺激", "项目", "乐园", "游乐", "蹦极", "漂流"),
    "科技科普": ("科技", "科普", "展馆", "航海", "天文", "实验", "馆藏"),
    "夜游": ("夜景", "夜游", "灯光", "灯会", "夜场"),
    "轻松休闲": ("休闲", "轻松", "慢逛", "散步", "漫步", "街区"),
}

TYPE_THEME_HINTS: dict[str, tuple[str, ...]] = {
    "主题乐园": ("亲子游", "刺激游乐", "拍照打卡"),
    "游乐园": ("亲子游", "刺激游乐"),
    "博物馆与展馆": ("历史文化", "科技科普"),
    "历史人文": ("历史文化",),
    "古镇古街": ("历史文化", "拍照打卡", "轻松休闲"),
    "自然景观": ("自然风光", "拍照打卡"),
    "城市地标": ("拍照打卡",),
}

REGION_SUFFIX_PATTERN = re.compile(r"(省|市|区|县|镇|乡|旗|新区|自治县|特别行政区)$")
PROVINCE_PATTERN = re.compile(r"([\u4e00-\u9fa5]{2,12}(?:省|自治区|特别行政区))")
MUNICIPALITY_PATTERN = re.compile(r"(北京市|上海市|天津市|重庆市)")
CITY_PATTERN = re.compile(r"([\u4e00-\u9fa5]{2,12}市)")
DISTRICT_PATTERN = re.compile(r"([\u4e00-\u9fa5]{2,16}(?:区|县|旗|新区|自治县))")


STOP_WORDS = {
    "什么",
    "哪个",
    "哪些",
    "一下",
    "可以",
    "推荐",
    "适合",
    "地方",
    "景点",
    "怎么",
    "哪里",
}


@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    metadata: dict[str, Any]
    score: float


@dataclass
class AttractionRecord:
    name: str
    attraction_type: str
    province: str = ""
    city: str = ""
    district: str = ""
    address: str = ""
    summary: str = ""
    themes: list[str] | None = None
    source: str = ""
    search_text: str = ""


def tokenize(text: str) -> list[str]:
    raw = re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]{1,12}", (text or "").lower())
    tokens: list[str] = []
    for item in raw:
        if item in STOP_WORDS:
            continue
        tokens.append(item)
        if re.fullmatch(r"[\u4e00-\u9fff]{2,12}", item):
            tokens.extend(item[i : i + 2] for i in range(len(item) - 1) if item[i : i + 2] not in STOP_WORDS)
    return tokens


class ScenicRetriever:
    def __init__(self, index_path: str | Path = SCENIC_INDEX_PATH):
        self.index_path = Path(index_path)
        self.payload = json.loads(self.index_path.read_text(encoding="utf-8")) if self.index_path.exists() else {"chunks": []}
        self.docs = self.payload.get("chunks", [])
        self.attraction_names = sorted(
            {
                str(doc.get("metadata", {}).get("attraction_name") or "").strip()
                for doc in self.docs
                if str(doc.get("metadata", {}).get("attraction_name") or "").strip()
            },
            key=len,
            reverse=True,
        )
        self._token_counters = [Counter(tokenize(str(doc.get("text") or ""))) for doc in self.docs]
        self.attraction_records = self._build_attraction_records()
        self.region_catalog = self._build_region_catalog()
        self._semantic = None
        if EMBEDDING_PROVIDER == "bge" and BgeSemanticRetriever is not None and self.docs:
            try:
                semantic = BgeSemanticRetriever(
                    self.docs,
                    BGE_MODEL_PATH,
                    batch_size=BGE_BATCH_SIZE,
                    cache_path=BGE_INDEX_CACHE_PATH,
                )
                if semantic.enabled:
                    self._semantic = semantic
                else:
                    self._semantic = semantic
            except Exception:
                self._semantic = None
        self._tfidf = None
        if TfidfRetriever is not None and self.docs:
            try:
                self._tfidf = TfidfRetriever(self.docs)
            except Exception:
                self._tfidf = None

    def retrieve(self, query: str, context: dict[str, Any] | None = None, top_k: int = DEFAULT_TOP_K) -> list[RetrievedChunk]:
        explicit_name = self.find_explicit_attraction(query) or self.referenced_focus_name(query, context)
        query_counter = Counter(tokenize(query))
        if explicit_name:
            related = []
            for doc, counter in zip(self.docs, self._token_counters):
                metadata = doc.get("metadata", {})
                if metadata.get("attraction_name") != explicit_name:
                    continue
                score = self._score(query_counter, counter, metadata, context, explicit_name)
                related.append(
                    RetrievedChunk(
                        chunk_id=str(doc.get("id") or metadata.get("chunk_id") or ""),
                        text=str(doc.get("text") or ""),
                        metadata=self._metadata_with_record(metadata),
                        score=score + 2.5,
                    )
                )
            related.sort(key=lambda item: item.score, reverse=True)
            return related[: max(top_k, 4)]

        candidate_top_k = max(top_k * BGE_CANDIDATE_MULTIPLIER, 30)
        semantic_scores: dict[int, float] = {}
        if self._semantic is not None and self._semantic.enabled:
            semantic_candidates = self._semantic.coarse_retrieve_with_scores(query, top_k=candidate_top_k)
            candidate_indices = [index for index, _score in semantic_candidates]
            semantic_scores = {index: score for index, score in semantic_candidates}
        elif self._tfidf is not None:
            candidate_indices = self._tfidf.coarse_retrieve(query, top_k=candidate_top_k)
        else:
            candidate_indices = range(len(self.docs))
        results: list[RetrievedChunk] = []
        for index in candidate_indices:
            doc = self.docs[index]
            counter = self._token_counters[index]
            metadata = doc.get("metadata", {})
            score = self._score(query_counter, counter, metadata, context, explicit_name)
            semantic_score = semantic_scores.get(index, 0.0)
            if score <= 0 and semantic_score <= 0:
                continue
            score += semantic_score * 3.0
            results.append(
                RetrievedChunk(
                    chunk_id=str(doc.get("id") or metadata.get("chunk_id") or ""),
                    text=str(doc.get("text") or ""),
                    metadata=self._metadata_with_record(metadata),
                    score=score,
                )
            )
        results.sort(key=lambda item: item.score, reverse=True)
        return results[:top_k]

    def retrieval_status(self) -> dict[str, Any]:
        if self._semantic is not None and self._semantic.enabled:
            active_coarse = "bge"
        elif self._tfidf is not None:
            active_coarse = "tfidf"
        else:
            active_coarse = "none"
        return {
            "two_stage": (self._semantic is not None and self._semantic.enabled) or self._tfidf is not None,
            "active_coarse_retriever": active_coarse,
            "semantic": self._semantic.status() if self._semantic is not None else {"enabled": False, "provider": EMBEDDING_PROVIDER},
            "tfidf": self._tfidf.status() if self._tfidf is not None else {"enabled": False},
            "chunks": len(self.docs),
            "attractions": len(self.attraction_names),
        }

    def fallback_candidates(self, context: dict[str, Any] | None = None, top_k: int = DEFAULT_TOP_K) -> list[RetrievedChunk]:
        scored: list[RetrievedChunk] = []
        for doc in self.docs:
            metadata = doc.get("metadata", {})
            attraction_name = str(metadata.get("attraction_name") or "")
            attraction_type = str(metadata.get("attraction_type") or "")
            score = 0.1
            if context:
                interests = context.get("preferences", {}).get("interests", [])
                if "亲子游" in interests and any(term in attraction_type for term in ["乐园", "动物", "水族", "展馆"]):
                    score += 1.0
                if "历史文化" in interests and any(term in attraction_type for term in ["历史", "古镇", "博物馆"]):
                    score += 1.0
                if "拍照打卡" in interests and any(term in attraction_type for term in ["地标", "风景", "古镇"]):
                    score += 1.0
                if "自然风光" in interests and any(term in attraction_type for term in ["公园", "风景", "湿地"]):
                    score += 1.0

                behavior = context.get("behavior_profile", {})
                if attraction_type and attraction_type in behavior.get("preferred_types", []):
                    score += 0.8
                top_names = {item.get("name", "") for item in behavior.get("top_attractions", [])}
                if attraction_name and attraction_name in top_names:
                    score += 0.5
            scored.append(
                RetrievedChunk(
                    chunk_id=str(doc.get("id") or metadata.get("chunk_id") or ""),
                    text=str(doc.get("text") or ""),
                    metadata=self._metadata_with_record(metadata),
                    score=score,
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        deduped: list[RetrievedChunk] = []
        seen_names: set[str] = set()
        for item in scored:
            name = str(item.metadata.get("attraction_name") or "")
            if not name or name in seen_names:
                continue
            seen_names.add(name)
            deduped.append(item)
            if len(deduped) >= top_k:
                break
        return deduped

    def find_explicit_attraction(self, query: str) -> str:
        for name in self.attraction_names:
            if name and name in query:
                return name
        return ""

    def has_region_anchor(self, anchor: str) -> bool:
        return bool(self.match_region_anchor(anchor))

    def match_region_anchor(self, anchor: str) -> str:
        normalized = self._normalize_region_value(anchor)
        if not normalized:
            return ""
        direct = self.region_catalog.get(normalized)
        if direct:
            return direct
        for token, canonical in self.region_catalog.items():
            if len(token) < 2:
                continue
            if normalized in token or token in normalized:
                return canonical
        return ""

    def discover_attractions(
        self,
        region_anchor: str,
        question: str,
        *,
        context: dict[str, Any] | None = None,
        top_k: int = DEFAULT_TOP_K,
    ) -> list[AttractionRecord]:
        canonical_region = self.match_region_anchor(region_anchor) or str(region_anchor or "").strip()
        normalized_region = self._normalize_region_value(canonical_region)
        if not normalized_region:
            return []

        desired_themes = self._desired_themes(question, context)
        question_tokens = set(tokenize(question))
        scored: list[tuple[float, AttractionRecord]] = []
        for record in self.attraction_records.values():
            region_score = self._region_match_score(record, normalized_region)
            if region_score <= 0:
                continue
            score = region_score
            if question_tokens:
                search_tokens = set(tokenize(record.search_text or record.summary or record.name))
                score += sum(0.18 for token in question_tokens if token in search_tokens)
            if desired_themes:
                score += sum(1.2 for theme in desired_themes if theme in (record.themes or []))
            if context:
                behavior = context.get("behavior_profile", {})
                if record.attraction_type and record.attraction_type in behavior.get("preferred_types", []):
                    score += 0.6
                top_names = {item.get("name", "") for item in behavior.get("top_attractions", [])}
                if record.name and record.name in top_names:
                    score += 0.4
            score += math.log(len(record.name) + 2, 2) * 0.08
            scored.append((score, record))

        scored.sort(key=lambda item: (-item[0], len(item[1].name)))
        return [record for _, record in scored[:top_k]]

    def retrieve_by_region(
        self,
        region_anchor: str,
        question: str,
        *,
        context: dict[str, Any] | None = None,
        top_k: int = DEFAULT_TOP_K,
    ) -> list[RetrievedChunk]:
        records = self.discover_attractions(region_anchor, question, context=context, top_k=max(top_k, 6))
        results: list[RetrievedChunk] = []
        seen_ids: set[str] = set()
        for rank, record in enumerate(records):
            for chunk in self.retrieve(record.name, context=context, top_k=2):
                if chunk.chunk_id in seen_ids:
                    continue
                seen_ids.add(chunk.chunk_id)
                boosted_metadata = dict(chunk.metadata or {})
                boosted_metadata.setdefault("province", record.province)
                boosted_metadata.setdefault("city", record.city)
                boosted_metadata.setdefault("district", record.district)
                boosted_metadata.setdefault("address", record.address)
                boosted_metadata.setdefault("themes", list(record.themes or []))
                results.append(
                    RetrievedChunk(
                        chunk_id=chunk.chunk_id,
                        text=chunk.text,
                        metadata=boosted_metadata,
                        score=float(chunk.score or 0.0) + max(0.0, 2.4 - rank * 0.2),
                    )
                )
        results.sort(key=lambda item: item.score, reverse=True)
        return results[: max(top_k, 6)]

    def referenced_focus_name(self, query: str, context: dict[str, Any] | None) -> str:
        if not context:
            return ""
        focus_name = str(context.get("current_focus", {}).get("attraction_name") or "")
        if focus_name and any(term in query for term in ["它", "那里", "这个景点", "那个景点", "这个地方"]):
            return focus_name
        return ""

    def _score(
        self,
        query_counter: Counter[str],
        doc_counter: Counter[str],
        metadata: dict[str, Any],
        context: dict[str, Any] | None,
        explicit_name: str,
    ) -> float:
        overlap = sum(min(query_counter[token], doc_counter[token]) for token in query_counter)
        if overlap <= 0:
            return 0.0
        score = float(overlap)
        attraction_name = str(metadata.get("attraction_name") or "")
        attraction_type = str(metadata.get("attraction_type") or "")

        if explicit_name and attraction_name == explicit_name:
            score += 1.2

        if context:
            preferences = context.get("preferences", {})
            interests = preferences.get("interests", [])
            if "亲子游" in interests and any(term in attraction_type for term in ["乐园", "动物", "水族", "展馆"]):
                score += 0.6
            if "历史文化" in interests and any(term in attraction_type for term in ["历史", "古镇", "博物馆"]):
                score += 0.6
            if "拍照打卡" in interests and any(term in attraction_type for term in ["地标", "风景", "古镇"]):
                score += 0.6

            mobility = context.get("user_profile", {}).get("mobility", "")
            if mobility == "低步行强度" and any(term in attraction_type for term in ["博物馆", "展馆", "历史文化"]):
                score += 0.3

            behavior = context.get("behavior_profile", {})
            if attraction_type and attraction_type in behavior.get("preferred_types", []):
                score += 0.5
            top_names = {item.get("name", "") for item in behavior.get("top_attractions", [])}
            if attraction_name and attraction_name in top_names:
                score += 0.3

        score += math.log(len(attraction_name) + 2, 2) * 0.08
        return score

    def _metadata_with_record(self, metadata: dict[str, Any]) -> dict[str, Any]:
        record = self.attraction_records.get(str(metadata.get("attraction_name") or "").strip())
        if not record:
            return metadata
        enriched = dict(metadata)
        enriched.setdefault("province", record.province)
        enriched.setdefault("city", record.city)
        enriched.setdefault("district", record.district)
        enriched.setdefault("address", record.address)
        enriched.setdefault("themes", list(record.themes or []))
        enriched.setdefault("summary", record.summary)
        return enriched

    def _build_attraction_records(self) -> dict[str, AttractionRecord]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for doc in self.docs:
            metadata = doc.get("metadata", {})
            name = str(metadata.get("attraction_name") or "").strip()
            if not name:
                continue
            grouped.setdefault(name, []).append(doc)

        records: dict[str, AttractionRecord] = {}
        for name, docs in grouped.items():
            attraction_type = str(docs[0].get("metadata", {}).get("attraction_type") or "").strip()
            source = str(docs[0].get("metadata", {}).get("source") or "").strip()
            provinces: list[str] = []
            cities: list[str] = []
            districts: list[str] = []
            addresses: list[str] = []
            themes: list[str] = []
            summary = ""
            search_texts: list[str] = []
            for doc in docs:
                text = str(doc.get("text") or "")
                if text:
                    search_texts.append(text[:600])
                address = self._extract_address(text)
                if address:
                    addresses.append(address)
                province, city, district = self._extract_region_parts(f"{address} {text}".strip())
                if province:
                    provinces.append(province)
                if city:
                    cities.append(city)
                if district:
                    districts.append(district)
                for theme in self._infer_themes(text, attraction_type):
                    if theme not in themes:
                        themes.append(theme)
                if not summary:
                    summary = self._extract_summary(text, name)

            records[name] = AttractionRecord(
                name=name,
                attraction_type=attraction_type,
                province=self._most_common(provinces),
                city=self._most_common(cities),
                district=self._most_common(districts),
                address=max(addresses, key=len) if addresses else "",
                summary=summary,
                themes=themes,
                source=source,
                search_text=" ".join(search_texts[:3]),
            )
        return records

    def _build_region_catalog(self) -> dict[str, str]:
        catalog: dict[str, str] = {}
        for record in self.attraction_records.values():
            for value in (record.province, record.city, record.district):
                clean = str(value or "").strip()
                normalized = self._normalize_region_value(clean)
                if not clean or not normalized:
                    continue
                catalog.setdefault(normalized, clean)
        return catalog

    def _extract_address(self, text: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return ""
        patterns = (
            r"(?:位于|坐落于|地处)([^。；\n]{4,90})",
            r"(?:地址[:：])([^。；\n]{4,90})",
        )
        for pattern in patterns:
            match = re.search(pattern, clean)
            if not match:
                continue
            address = match.group(1).strip(" ，。；;：:")
            address = re.split(r"(?:，是|，由|，于|，紧邻|，毗邻|，为)", address, maxsplit=1)[0]
            if len(address) >= 4:
                return address
        return ""

    def _extract_region_parts(self, text: str) -> tuple[str, str, str]:
        clean = str(text or "")
        province = self._pick_region_candidate(MUNICIPALITY_PATTERN.findall(clean), field="province")
        if not province:
            province = self._pick_region_candidate(PROVINCE_PATTERN.findall(clean), field="province")
        city = self._pick_region_candidate(CITY_PATTERN.findall(clean), field="city")
        if not city and province.endswith("市"):
            city = province
        district = self._pick_region_candidate(DISTRICT_PATTERN.findall(clean), field="district")
        return province, city, district

    def _pick_region_candidate(self, candidates: list[str], *, field: str) -> str:
        for raw in candidates:
            clean = self._clean_region_candidate(raw, field=field)
            if clean:
                return clean
        return ""

    def _clean_region_candidate(self, value: str, *, field: str) -> str:
        clean = str(value or "").strip(" ，。；：:、")
        if not clean:
            return ""
        clean = re.sub(r"^(?:与|和|在|于|为|是|被|将|把|从|到|由|属|位于|坐落于|地处|作为|紧邻|毗邻)+", "", clean)
        clean = clean.strip(" ，。；：:、")
        invalid_fragments = (
            "旅游景区",
            "景区",
            "景点",
            "集团",
            "公司",
            "项目",
            "核心区",
            "功能区",
            "文化",
            "上市",
            "入选",
            "配合",
            "之一",
            "标杆",
            "基地",
            "公园东南侧",
        )
        if any(fragment in clean for fragment in invalid_fragments):
            return ""
        if field == "province":
            if not clean.endswith(("省", "市", "自治区", "特别行政区")):
                return ""
        elif field == "city":
            if not clean.endswith("市"):
                return ""
        elif field == "district":
            if not clean.endswith(("区", "县", "市", "新区", "自治县")):
                return ""
        if len(clean) < 2 or len(clean) > 20:
            return ""
        return clean

    def _infer_themes(self, text: str, attraction_type: str) -> list[str]:
        haystack = f"{attraction_type} {text}"
        themes: list[str] = []
        for theme, keywords in THEME_KEYWORDS.items():
            if any(keyword in haystack for keyword in keywords):
                themes.append(theme)
        for type_hint, mapped_themes in TYPE_THEME_HINTS.items():
            if type_hint in attraction_type:
                for theme in mapped_themes:
                    if theme not in themes:
                        themes.append(theme)
        return themes

    def _extract_summary(self, text: str, attraction_name: str) -> str:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return attraction_name
        for segment in re.split(r"[。；;\n]", clean):
            piece = segment.strip(" 1234567890.-|")
            if len(piece) < 12:
                continue
            if piece.startswith(("景点名称", "景点类型", "景点资料")):
                piece = re.sub(r"^景点资料[:：]?", "", piece).strip()
            if len(piece) >= 12:
                return piece[:90]
        return attraction_name

    def _desired_themes(self, question: str, context: dict[str, Any] | None) -> list[str]:
        themes: list[str] = []
        for theme, keywords in THEME_KEYWORDS.items():
            if any(keyword in question for keyword in keywords):
                themes.append(theme)
        if context:
            for theme in context.get("preferences", {}).get("interests", []):
                if theme in THEME_KEYWORDS and theme not in themes:
                    themes.append(theme)
        return themes

    def _region_match_score(self, record: AttractionRecord, normalized_region: str) -> float:
        values = [
            record.province,
            record.city,
            record.district,
            record.address,
            record.summary,
        ]
        score = 0.0
        for value in values:
            normalized_value = self._normalize_region_value(value)
            if not normalized_value:
                continue
            if normalized_value == normalized_region:
                score = max(score, 5.0)
            elif normalized_region and normalized_region in normalized_value:
                score = max(score, 4.0)
            elif normalized_value and normalized_value in normalized_region:
                score = max(score, 3.0)
        if score < 3.0:
            search_space = self._normalize_region_value(record.search_text)
            if search_space and normalized_region in search_space:
                score = max(score, 2.6)
        return score

    def _normalize_region_value(self, value: str) -> str:
        clean = re.sub(r"\s+", "", str(value or "").strip())
        if not clean:
            return ""
        clean = REGION_SUFFIX_PATTERN.sub("", clean)
        return clean

    def _most_common(self, values: list[str]) -> str:
        filtered = [str(value or "").strip() for value in values if str(value or "").strip()]
        if not filtered:
            return ""
        return Counter(filtered).most_common(1)[0][0]


def dedupe_sources(chunks: list[RetrievedChunk], limit: int = 5) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    results: list[dict[str, Any]] = []
    for chunk in chunks:
        key = (
            str(chunk.metadata.get("attraction_name") or ""),
            str(chunk.metadata.get("chunk_id") or chunk.chunk_id),
        )
        if key in seen:
            continue
        seen.add(key)
        results.append(
            {
                "source": chunk.metadata.get("source"),
                "attraction_name": chunk.metadata.get("attraction_name"),
                "attraction_type": chunk.metadata.get("attraction_type"),
                "chunk_id": chunk.metadata.get("chunk_id") or chunk.chunk_id,
                "score": round(chunk.score, 4),
                "type": "scenic_index",
            }
        )
        if len(results) >= limit:
            break
    return results
