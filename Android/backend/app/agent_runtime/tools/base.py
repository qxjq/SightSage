"""tools.base — ToolResult, ToolSpec, ToolRegistry."""
from __future__ import annotations

from ._common import *


@dataclass
class ToolResult:
    tool: str
    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    sources: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    category: str
    fallback_only: bool = False




class ToolRegistry:
    def __init__(self, *entries: tuple[ToolSpec, Any]) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._tools: dict[str, Any] = {}
        for spec, tool in entries:
            self._specs[spec.name] = spec
            self._tools[spec.name] = tool

    def get(self, name: str) -> Any:
        return self._tools[name]

    def specs(self) -> list[ToolSpec]:
        return [self._specs[name] for name in self._tools]

    def available_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "category": spec.category,
                "fallback_only": spec.fallback_only,
            }
            for spec in self.specs()
        ]


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(term in text or term in lowered for term in terms)


def _summarize_hits(
    hits: list[SearchHit],
    *,
    title: str,
    source_type: str,
    limit: int = 3,
) -> tuple[str, list[dict[str, Any]]]:
    lines = [title]
    for index, hit in enumerate(hits[:limit], start=1):
        lines.append(f"{index}. {hit.title}")
        if hit.snippet.strip():
            lines.append(f"说明：{hit.snippet.strip()[:120]}")
    return "\n".join(lines), _sources_from_hits(hits, source_type=source_type, limit=limit)


def _sources_from_hits(hits: list[SearchHit], *, source_type: str, limit: int = 3) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for hit in hits[:limit]:
        sources.append(
            {
                "source": hit.source,
                "attraction_name": hit.title,
                "type": source_type,
                "url": hit.url,
            }
        )
    return sources


def _dedupe_hits(hits: list[SearchHit], limit: int = 5) -> list[SearchHit]:
    deduped: list[SearchHit] = []
    seen: set[tuple[str, str]] = set()
    for hit in hits:
        key = (hit.title.strip(), hit.url.strip() or hit.snippet.strip())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(hit)
        if len(deduped) >= limit:
            break
    return deduped


def _dedupe_texts(items: list[str], limit: int = 5) -> list[str]:
    results: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = str(item or "").strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        results.append(clean)
        if len(results) >= limit:
            break
    return results


def _has_rich_hits(hits: list[SearchHit]) -> bool:
    for hit in hits:
        snippet = str(hit.snippet or "").strip()
        if len(snippet) >= 24 and any(token in snippet for token in ("、", "，", ",", "之一", "推荐", "园林", "古镇", "博物馆")):
            return True
    return False




