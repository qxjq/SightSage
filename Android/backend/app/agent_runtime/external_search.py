from __future__ import annotations

import html
import json
import re
import urllib.parse
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class SearchHit:
    title: str
    snippet: str
    source: str
    url: str = ""


class GenericWebSearchClient:
    # ── 搜索配置（优化后） ──────────────────────────────────────
    SEARCH_TIMEOUT = 2.0       # 每个搜索引擎超时（秒）—— 4.0 → 2.0
    OVERALL_TIMEOUT = 5.0      # 整体超时（秒）—— 新增，避免慢引擎拖累
    CACHE_TTL = 600            # 搜索结果缓存 TTL（秒）—— 10 分钟
    _result_cache: dict[str, tuple[float, list[SearchHit]]] = {}  # query_md5 → (expiry_ts, hits)

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        """并行搜索多个引擎，2s 单引擎超时 + 5s 整体超时 + 10min 缓存。"""
        import hashlib
        import time
        from concurrent.futures import ThreadPoolExecutor, as_completed

        # ── 缓存检查 ──
        cache_key = hashlib.md5(query.encode("utf-8")).hexdigest()
        now = time.time()
        cached = self._result_cache.get(cache_key)
        if cached is not None:
            expiry, cached_hits = cached
            if now < expiry:
                return cached_hits[:limit]
            # 过期清理
            del self._result_cache[cache_key]

        # ── 精简引擎：5 → 3（去掉了 sogou_html 和 duckduckgo_html） ──
        engines = [
            self._duckduckgo_instant,
            self._bing_html,
            self._wikipedia,
        ]

        deadline = now + self.OVERALL_TIMEOUT
        hits: list[SearchHit] = []
        with ThreadPoolExecutor(max_workers=len(engines)) as executor:
            futures = {
                executor.submit(self._safe_search, engine, query, limit): engine.__name__
                for engine in engines
            }
            for future in as_completed(futures):
                remaining = max(0.1, deadline - time.time())
                engine_name = futures[future]
                try:
                    result = future.result(timeout=min(self.SEARCH_TIMEOUT, remaining))
                    if result:
                        hits.extend(result)
                except Exception:
                    pass  # 超时或失败的引擎静默跳过

                # 提前退出：已有足够结果 或 整体超时已到
                if len(hits) >= limit * 2 or time.time() >= deadline:
                    for f in futures:
                        f.cancel()
                    break

        hits = self._rank_hits(query, hits)

        deduped: list[SearchHit] = []
        seen: set[tuple[str, str]] = set()
        for hit in hits:
            key = (hit.title.strip(), hit.url.strip() or hit.source.strip())
            if key in seen:
                continue
            seen.add(key)
            deduped.append(hit)
            if len(deduped) >= limit:
                break

        # ── 写入缓存 ──
        self._result_cache[cache_key] = (now + self.CACHE_TTL, deduped)
        # 缓存上限 200 条
        if len(self._result_cache) > 200:
            oldest = min(self._result_cache, key=lambda k: self._result_cache[k][0])
            del self._result_cache[oldest]

        return deduped

    def _rank_hits(self, query: str, hits: list[SearchHit]) -> list[SearchHit]:
        scored = [(self._relevance_score(query, hit), index, hit) for index, hit in enumerate(hits)]
        if any(score > 0 for score, _, _ in scored):
            scored = [item for item in scored if item[0] > 0]
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [hit for _, _, hit in scored]

    def _relevance_score(self, query: str, hit: SearchHit) -> int:
        haystack = f"{hit.title} {hit.snippet}".lower()
        score = 0
        for keyword in self._query_keywords(query):
            if keyword in haystack:
                score += len(keyword)
        return score

    def _query_keywords(self, query: str) -> list[str]:
        normalized = re.sub(r"\s+", "", query.lower())
        for token in ("附近", "周边", "周围", "哪里", "哪儿", "什么", "怎么", "一下", "一下子", "请问", "帮我", "有啥"):
            normalized = normalized.replace(token, "")
        keywords: list[str] = []
        seen: set[str] = set()
        for size in range(4, 1, -1):
            for index in range(0, max(0, len(normalized) - size + 1)):
                piece = normalized[index : index + size]
                if len(piece.strip()) < size or piece in seen:
                    continue
                seen.add(piece)
                keywords.append(piece)
        return keywords[:24]

    def _safe_search(self, fn: Any, query: str, limit: int) -> list[SearchHit]:
        try:
            return fn(query, limit)
        except Exception:
            return []

    def _duckduckgo_instant(self, query: str, limit: int) -> list[SearchHit]:
        url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode(
            {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1}
        )
        data = self._get_json(url)
        hits: list[SearchHit] = []
        abstract = str(data.get("AbstractText") or "").strip()
        heading = str(data.get("Heading") or "").strip()
        if abstract:
            hits.append(
                SearchHit(
                    title=heading or query,
                    snippet=abstract,
                    source="duckduckgo_instant",
                    url=str(data.get("AbstractURL") or ""),
                )
            )
        for item in data.get("RelatedTopics") or []:
            if len(hits) >= limit:
                break
            if isinstance(item, dict) and item.get("Text"):
                hits.append(
                    SearchHit(
                        title=str(item.get("FirstURL") or query).rsplit("/", 1)[-1],
                        snippet=str(item.get("Text") or ""),
                        source="duckduckgo_instant",
                        url=str(item.get("FirstURL") or ""),
                    )
                )
        return hits[:limit]

    def _duckduckgo_html(self, query: str, limit: int) -> list[SearchHit]:
        url = "https://duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query, "kl": "cn-zh"})
        response = self._get_text(url)
        matches = re.findall(
            r'<a[^>]*class="result__a"[^>]*href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>.*?<a[^>]*class="result__snippet"[^>]*>(?P<snippet>.*?)</a>',
            response,
            flags=re.S,
        )
        hits: list[SearchHit] = []
        for url_value, title, snippet in matches:
            clean_title = html.unescape(re.sub(r"<.*?>", "", title)).strip()
            clean_snippet = html.unescape(re.sub(r"<.*?>", "", snippet)).strip()
            real_url = urllib.parse.unquote(url_value)
            if "uddg=" in real_url:
                parsed = urllib.parse.parse_qs(urllib.parse.urlparse(real_url).query)
                real_url = parsed.get("uddg", [real_url])[0]
            if clean_title:
                hits.append(
                    SearchHit(
                        title=clean_title,
                        snippet=clean_snippet,
                        source="duckduckgo_html",
                        url=real_url,
                    )
                )
            if len(hits) >= limit:
                break
        return hits

    def _sogou_html(self, query: str, limit: int) -> list[SearchHit]:
        url = "https://www.sogou.com/web?" + urllib.parse.urlencode({"query": query})
        response = self._get_text(url)
        hits: list[SearchHit] = []
        for match in re.finditer(r'<h3 class="vr-title[^"]*"[^>]*>(?P<title>.*?)</h3>', response, flags=re.S):
            title_html = match.group("title")
            title = html.unescape(re.sub(r"<.*?>", "", title_html)).strip()
            title = re.sub(r"\s+", " ", title)
            if not title:
                continue

            prefix = response[max(0, match.start() - 1200) : match.start()]
            suffix = response[match.end() : match.end() + 1800]
            url_candidates = re.findall(r'<a[^>]+href="(?P<url>[^"]+)"[^>]*>', prefix, flags=re.S)
            hit_url = url_candidates[-1] if url_candidates else ""
            if hit_url.startswith("/"):
                hit_url = "https://www.sogou.com" + hit_url
            elif hit_url.startswith("?"):
                hit_url = "https://www.sogou.com/web" + hit_url

            snippet = ""
            for snippet_pattern in (
                r'<p class="star-wiki[^"]*"[^>]*>(?P<snippet>.*?)</p>',
                r'<p class="str-info[^"]*"[^>]*>(?P<snippet>.*?)</p>',
                r'<p[^>]*>(?P<snippet>.*?)</p>',
            ):
                snippet_match = re.search(snippet_pattern, suffix, flags=re.S)
                if not snippet_match:
                    continue
                snippet = html.unescape(re.sub(r"<.*?>", "", snippet_match.group("snippet"))).strip()
                snippet = re.sub(r"\s+", " ", snippet)
                if snippet:
                    break

            hits.append(
                SearchHit(
                    title=title,
                    snippet=snippet or title,
                    source="sogou_html",
                    url=hit_url,
                )
            )
            if len(hits) >= limit:
                break
        return hits

    def _bing_html(self, query: str, limit: int) -> list[SearchHit]:
        url = "https://cn.bing.com/search?" + urllib.parse.urlencode({"q": query, "setlang": "zh-Hans"})
        response = self._get_text(url)
        matches = re.findall(
            r'<h2[^>]*>\s*<a[^>]*href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>\s*</h2>.*?<div class="b_caption"><p[^>]*>(?P<snippet>.*?)</p>',
            response,
            flags=re.S,
        )
        hits: list[SearchHit] = []
        for url_value, title, snippet in matches:
            clean_title = html.unescape(re.sub(r"<.*?>", "", title)).strip()
            clean_snippet = html.unescape(re.sub(r"<.*?>", "", snippet)).strip()
            if not clean_title:
                continue
            hits.append(
                SearchHit(
                    title=clean_title,
                    snippet=clean_snippet,
                    source="bing_html",
                    url=url_value,
                )
            )
            if len(hits) >= limit:
                break
        return hits

    def _wikipedia(self, query: str, limit: int) -> list[SearchHit]:
        url = "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "opensearch", "search": query, "limit": limit, "namespace": 0, "format": "json"}
        )
        data = self._get_json(url)
        titles = data[1] if isinstance(data, list) and len(data) > 1 else []
        snippets = data[2] if isinstance(data, list) and len(data) > 2 else []
        urls = data[3] if isinstance(data, list) and len(data) > 3 else []
        return [
            SearchHit(
                title=str(title),
                snippet=str(snippet),
                source="wikipedia",
                url=str(item_url),
            )
            for title, snippet, item_url in zip(titles, snippets, urls)
        ][:limit]

    def _get_text(self, url: str) -> str:
        with httpx.Client(timeout=5, headers={"User-Agent": "SightSage/1.0"}, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.text

    def _get_json(self, url: str) -> Any:
        return json.loads(self._get_text(url))


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
