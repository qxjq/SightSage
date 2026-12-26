from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from .config import LLM_MAX_RETRIES, LLM_RETRY_BASE_DELAY_SECONDS, LLM_TIMEOUT_SECONDS, read_local_property
from .external_search import SearchHit
from .logging_config import get_agent_logger
from .retriever import RetrievedChunk


logger = get_agent_logger("llm")

QUESTION_CORRECTIONS = {
    "附进": "附近",
    "附劲": "附近",
    "好次": "好吃",
    "停车厂": "停车场",
    "洗手问": "洗手间",
    "北精": "北京",
    "啥好玩的": "有什么好玩的",
    "有啥": "有什么",
    "咋走": "怎么走",
    "咋去": "怎么去",
    "厕锁": "厕所",
}

FILLER_TERMS = (
    "帮我看下",
    "帮我看看",
    "请问一下",
    "麻烦问下",
    "我想问一下",
    "我想咨询一下",
    "想请问一下",
)

INTENT_HINT_TERMS: dict[str, tuple[str, ...]] = {
    "greeting": ("你好", "您好", "hello", "hi", "在吗", "你是谁", "你会什么", "能做什么", "谢谢", "拜拜"),
    "emergency": ("走失", "受伤", "急救", "迷路", "失联", "失物", "丢了"),
    "profile": ("我的偏好", "我的画像", "我喜欢什么", "我适合什么"),
    "weather": ("天气", "下雨", "温度", "气温", "风大", "穿什么"),
    "route": ("路线", "怎么去", "导航", "前往", "怎么走", "多远", "到哪里", "路况", "堵车", "交通"),
    "nearby": ("附近", "周边", "旁边", "周围", "离这里", "最近的", "卫生间", "厕所", "洗手间", "停车场"),
    "region_discovery": (
        "有什么玩的",
        "有哪些景点",
        "哪里好玩",
        "值得去的地方",
        "适合拍照的地方",
        "市区",
        "城区",
    ),
    "attraction_recommend": (
        "推荐",
        "适合",
        "安排",
        "行程",
        "攻略",
        "值得去",
        "值得游玩",
        "游玩",
        "一日游",
        "顺路",
        "亲子",
        "情侣",
        "带娃",
        "必去",
    ),
    "attraction_facts": ("门票", "票价", "多少钱", "收费", "开放时间", "营业时间", "预约", "地址", "电话"),
}

PLACE_NAME_PATTERN = re.compile(
    r"([\u4e00-\u9fa5]{2,12}(?:博物馆|美术馆|湿地公园|动物园|植物园|游乐园|乐园|古镇|古街|古城|园林|公园|书院|老街|水乡|度假区|景区|景点|名胜区|风景区|寺|塔|亭|桥|园|林|湖|山|河|街|巷|岛|圃|宫|府|馆|村))"
)

CHINESE_NUMBER_MAP = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


@dataclass
class LlmAnswer:
    text: str
    model: str


@dataclass
class QuestionAnalysis:
    original_question: str
    normalized_question: str
    search_queries: list[str]
    intent_hint: str = ""
    model: str = ""
    strategy: str = "rule_based"

    @property
    def effective_question(self) -> str:
        return self.normalized_question.strip() or self.original_question.strip()


def _first_nonempty(*values: str) -> str:
    for value in values:
        clean = str(value or "").strip()
        if clean:
            return clean
    return ""


def _first_config(*items: tuple[str, str]) -> tuple[str, str]:
    for source, value in items:
        clean = str(value or "").strip()
        if clean:
            return clean, source
    return "", ""


def _first_named_config(names: list[str]) -> tuple[str, str]:
    # 按 names 顺序依次检查：先环境变量，再 local.properties
    # 确保排在前面的 key 名（如 AGENT_LLM_API_KEY）优先于后面的（如 OPENAI_API_KEY）
    for name in names:
        val = os.getenv(name)
        if val:
            return str(val).strip(), name
        val = read_local_property(name)
        if val:
            return str(val).strip(), f"local.properties:{name}"
    return "", ""


def _first_named_nonempty(names: list[str]) -> str:
    values: list[str] = []
    for name in names:
        values.append(os.getenv(name) or "")
    for name in names:
        values.append(read_local_property(name) or "")
    return _first_nonempty(*values)


def _looks_like_placeholder(value: str) -> bool:
    normalized = str(value or "").strip()
    if not normalized:
        return True
    upper = normalized.upper()
    placeholders = {
        "OPENAI_API_KEY",
        "SUBROUTER_API_KEY",
        "AGENT_LLM_API_KEY",
        "AGENT_BRAIN_API_KEY",
        "YOUR_API_KEY",
        "YOUR_KEY",
        "REPLACE_ME",
        "CHANGE_ME",
    }
    return upper in placeholders


def _unique_texts(items: list[str], *, limit: int = 6) -> list[str]:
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


def _normalize_question_text(question: str) -> str:
    normalized = str(question or "").strip()
    normalized = normalized.replace("？", "?").replace("！", "!").replace("，", ",").replace("。", ".")
    normalized = re.sub(r"\s+", " ", normalized)
    for source, target in QUESTION_CORRECTIONS.items():
        normalized = normalized.replace(source, target)
    for filler in FILLER_TERMS:
        normalized = normalized.replace(filler, "")
    normalized = re.sub(r"^[,.\s]+|[,.\s]+$", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized or str(question or "").strip()


def _clean_answer_text(text: str) -> str:
    clean = str(text or "")
    clean = re.sub(r"\*\*(.*?)\*\*", r"\1", clean, flags=re.S)
    clean = clean.replace("**", "")
    clean = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", clean)
    return clean.strip()


def _rule_intent_hint(question: str) -> str:
    if any(term in question for term in INTENT_HINT_TERMS["attraction_facts"]):
        return "attraction_facts"
    region_patterns = (
        r"[\u4e00-\u9fa5]{2,16}(?:有什么玩的|有什么玩|有哪些景点|哪里好玩|值得去的地方|适合拍照的地方)",
        r"[\u4e00-\u9fa5]{2,16}(?:市区|城区).*(?:景点|好玩|玩的地方|推荐)",
    )
    if any(re.search(pattern, question) for pattern in region_patterns):
        return "region_discovery"
    lowered = question.lower()
    for intent, terms in INTENT_HINT_TERMS.items():
        if any(term in question or term in lowered for term in terms):
            return intent
    return "qa"


def _build_rule_based_queries(question: str, location_hint: str = "") -> list[str]:
    normalized = _normalize_question_text(question)
    queries = [normalized]

    compact = normalized
    for phrase in ("请问", "一下", "帮我", "麻烦", "想知道", "想问"):
        compact = compact.replace(phrase, "")
    compact = re.sub(r"\s+", " ", compact).strip(" ,.?")
    if compact and compact != normalized:
        queries.append(compact)

    location_clean = str(location_hint or "").strip()
    if location_clean and location_clean not in normalized:
        queries.append(f"{location_clean} {normalized}")

    if "附近" in normalized and location_clean:
        queries.append(f"{location_clean} {compact or normalized}")

    return _unique_texts(queries, limit=4)


def build_rule_based_analysis(question: str, location_hint: str = "") -> QuestionAnalysis | None:
    clean_question = str(question or "").strip()
    if not clean_question:
        return None
    normalized_question = _normalize_question_text(clean_question)
    return QuestionAnalysis(
        original_question=clean_question,
        normalized_question=normalized_question,
        search_queries=_build_rule_based_queries(normalized_question, location_hint=location_hint),
        intent_hint=_rule_intent_hint(normalized_question),
        model="rule_based",
        strategy="rule_based",
    )


class OpenAICompatibleAnswerClient:
    def __init__(self, *, config_names: dict[str, list[str]] | None = None) -> None:
        names = config_names or self._default_config_names()
        raw_api_key, self.api_key_source = _first_named_config(names["api_key"])
        self.raw_api_key = raw_api_key
        self.api_key = "" if _looks_like_placeholder(raw_api_key) else raw_api_key

        self.base_url, self.base_url_source = _first_named_config(names["base_url"])
        self.model, self.model_source = _first_named_config(names["model"])
        configured_wire_api, self.wire_api_source = _first_named_config(names["wire_api"])
        self.wire_api = self._resolve_wire_api(configured_wire_api, self.base_url)
        if not self.wire_api_source:
            self.wire_api_source = "auto_detected"

        configured_reasoning_effort = _first_named_nonempty(names["reasoning_effort"])
        self.reasoning_effort = configured_reasoning_effort or self._default_reasoning_effort()
        self.referer = _first_named_nonempty(names["referer"])
        self.app_name = _first_named_nonempty(names["app_name"])

    def _default_config_names(self) -> dict[str, list[str]]:
        return {
            "api_key": ["AGENT_LLM_API_KEY", "SUBROUTER_API_KEY", "OPENAI_API_KEY"],
            "base_url": ["AGENT_LLM_BASE_URL", "SUBROUTER_BASE_URL", "OPENAI_BASE_URL"],
            "model": ["AGENT_LLM_MODEL", "SUBROUTER_MODEL", "OPENAI_MODEL"],
            "wire_api": ["AGENT_LLM_WIRE_API", "SUBROUTER_WIRE_API", "OPENAI_WIRE_API"],
            "reasoning_effort": [
                "AGENT_LLM_REASONING_EFFORT",
                "SUBROUTER_REASONING_EFFORT",
                "SUBROUTER_MODEL_REASONING_EFFORT",
                "OPENAI_REASONING_EFFORT",
            ],
            "referer": ["AGENT_LLM_REFERER", "SUBROUTER_REFERER"],
            "app_name": ["AGENT_LLM_APP_NAME", "SUBROUTER_APP_NAME"],
        }

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    @property
    def config_status(self) -> str:
        if self.enabled:
            return "active"
        if self.raw_api_key or self.base_url or self.model:
            return "partial"
        return "disabled"

    def status_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "status": self.config_status,
            "model": self.model,
            "model_source": self.model_source,
            "base_url": self.base_url,
            "base_url_source": self.base_url_source,
            "wire_api": self.wire_api,
            "wire_api_source": self.wire_api_source,
            "reasoning_effort": self._api_reasoning_effort(),
            "api_key_source": self.api_key_source,
            "placeholder_key": _looks_like_placeholder(self.raw_api_key),
        }

    def answer_from_search(
        self,
        question: str,
        hits: list[SearchHit],
        *,
        local_chunks: list[RetrievedChunk] | None = None,
        is_food_query: bool = False,
    ) -> LlmAnswer | None:
        if not self.enabled or not hits:
            return None

        base_prompt = (
            "你是旅游问答助手。"
            "你只能基于给定的本地资料和联网检索结果回答，不要编造。"
            "如果用户问的是具体景点的门票、开放时间、预约、地址等精确信息，只回答这个景点本身，不要扩展到其他城市或其他景区。"
            "如果用户问的是某地有什么值得游玩的地方、推荐几个景点、有哪些好玩的地方，要优先给出具体景区名称，不要只给园林、古镇、美食这类泛化分类。"
            "推荐类回答尽量补充类型、门票和亮点；查不到门票时可以明确说当前检索未明确。"
            "回答不要使用 Markdown 标题、不要输出星号加粗符号。"
        )
        food_extra = (
            "如果用户问的是美食/餐厅/小吃推荐，请务必从检索结果中提取出具体的店名、地址和招牌菜。"
            "即使检索结果没有完整的店铺信息，也要列出结果中提到的任何店名。"
            "如果实在没有具体店名，要明确告诉用户当前搜索未找到具体店铺，并建议更具体的搜索方式。"
        )
        system_prompt = base_prompt + (" " + food_extra if is_food_query else "")
        user_prompt = self._build_prompt(question, hits, local_chunks or [])
        text = self._request_text(system_prompt=system_prompt, user_prompt=user_prompt, temperature=0.2)
        if not text:
            return None
        return LlmAnswer(text=_clean_answer_text(text), model=self.model)

    def analyze_user_query(self, question: str, location_hint: str = "") -> QuestionAnalysis | None:
        clean_question = str(question or "").strip()
        if not clean_question:
            return None
        fallback = build_rule_based_analysis(clean_question, location_hint=location_hint)
        if not self.enabled:
            return fallback

        prompt = (
            "请把用户原始提问整理成更适合旅游问答检索的中文查询。\n"
            "要求：\n"
            "1. 修正常见错别字、漏字、口语表达和明显语序问题。\n"
            "2. 不要改变用户原意，不要凭空补出不存在的景点名。\n"
            "3. 请尽量判断意图，只能从 greeting、qa、nearby、route、weather、region_discovery、attraction_recommend、attraction_facts、emergency、profile 中选一个。\n"
            "4. search_queries 给出 1 到 4 条适合搜索的短句。\n"
            "5. 如果用户在问某个明确地点的景点推荐或具体景点信息，normalized_question 里要保留这个地点名。\n"
            "6. 只输出 JSON，不要输出解释。\n\n"
            f"用户原始问题：{clean_question}\n"
            f"位置提示：{location_hint or '未知'}\n\n"
            '输出格式：{"normalized_question":"","search_queries":[""],"intent_hint":""}'
        )
        text = self._request_text(
            system_prompt="你是旅游问答查询改写助手，只输出 JSON。",
            user_prompt=prompt,
            temperature=0.1,
        )
        if not text:
            return fallback

        parsed = self._extract_json_object(text)
        if not isinstance(parsed, dict):
            return fallback

        normalized_question = str(parsed.get("normalized_question") or "").strip() or clean_question
        search_queries = parsed.get("search_queries")
        if not isinstance(search_queries, list):
            search_queries = []
        normalized_queries = _unique_texts(
            [normalized_question] + [str(item or "").strip() for item in search_queries],
            limit=4,
        )
        return QuestionAnalysis(
            original_question=clean_question,
            normalized_question=_normalize_question_text(normalized_question),
            search_queries=normalized_queries or _build_rule_based_queries(clean_question, location_hint=location_hint),
            intent_hint=str(parsed.get("intent_hint") or "").strip().lower() or _rule_intent_hint(normalized_question),
            model=self.model,
            strategy="llm",
        )

    def request_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str = "",
        user_content: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any] | None:
        text = self._request_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            user_content=user_content,
            temperature=temperature,
        )
        if not text:
            return None
        return self._extract_json_object(text)

    def _request_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        user_content: list[dict[str, Any]] | None = None,
        temperature: float | None,
    ) -> str:
        payload = self._build_payload(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            user_content=user_content,
            temperature=temperature,
        )
        data = self._post_request(payload)
        if not data:
            return ""
        return self._extract_text(data)

    def _build_payload(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        user_content: list[dict[str, Any]] | None = None,
        temperature: float | None,
    ) -> dict[str, Any]:
        normalized_content = self._normalize_user_content(user_prompt=user_prompt, user_content=user_content)
        if self.wire_api == "responses":
            payload: dict[str, Any] = {
                "model": self.model,
                "input": [
                    {
                        "role": "system",
                        "content": [{"type": "input_text", "text": system_prompt}],
                    },
                    {
                        "role": "user",
                        "content": self._responses_content(normalized_content),
                    },
                ],
            }
            effort = self._api_reasoning_effort()
            if effort:
                payload["reasoning"] = {"effort": effort}
            return payload

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": self._chat_message_content(normalized_content)},
            ],
        }
        if temperature is not None:
            payload["temperature"] = temperature
        return payload

    def _post_request(
        self,
        payload: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
    ) -> dict[str, Any] | None:
        if not self.enabled:
            return None

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "SightSage/1.0",
        }
        if self.referer:
            headers["HTTP-Referer"] = self.referer
        if self.app_name:
            headers["X-Title"] = self.app_name

        retry_statuses = {429, 500, 502, 503, 504}
        last_error = ""
        effective_timeout = max(0.5, float(timeout_seconds or LLM_TIMEOUT_SECONDS))
        effective_retries = LLM_MAX_RETRIES if max_retries is None else max(0, int(max_retries))
        attempts = max(1, effective_retries + 1)
        with httpx.Client(timeout=effective_timeout, trust_env=False) as client:
            for attempt in range(attempts):
                try:
                    response = client.post(self._request_url(), content=body, headers=headers)
                    if response.status_code not in retry_statuses:
                        response.raise_for_status()
                        return response.json()

                    last_error = f"HTTP {response.status_code}"
                    if attempt >= attempts - 1:
                        response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code if exc.response is not None else 0
                    last_error = f"HTTP {status_code}"
                    if status_code not in retry_statuses or attempt >= attempts - 1:
                        logger.warning("LLM request failed: model=%s error=%s", self.model, last_error)
                        return None
                except (httpx.TimeoutException, httpx.NetworkError, httpx.TransportError) as exc:
                    last_error = exc.__class__.__name__
                    if attempt >= attempts - 1:
                        logger.warning("LLM request failed: model=%s error=%s", self.model, last_error)
                        return None
                except Exception as exc:
                    logger.warning("LLM request failed: model=%s error=%s", self.model, exc.__class__.__name__)
                    return None

                delay = LLM_RETRY_BASE_DELAY_SECONDS * (2 ** attempt)
                logger.debug(
                    "LLM request retrying: model=%s attempt=%s/%s reason=%s delay=%.1fs",
                    self.model,
                    attempt + 1,
                    attempts - 1,
                    last_error,
                    delay,
                )
                time.sleep(delay)

        if last_error:
            logger.warning("LLM request failed: model=%s error=%s", self.model, last_error)
        return None

    def _request_stream_legacy_unused(self, payload: dict[str, Any]):
        """娴佸紡 LLM 璇锋眰锛岄€?token yield content 鏂囨湰銆?
        鐢ㄤ簬 SSE 娴佸紡杈撳嚭鍦烘櫙銆俻ayload 鑷姩璁剧疆 stream=True銆?        Yields 绾枃鏈?token 鐗囨锛堝凡瑙ｇ爜锛夈€?        """
        if not self.enabled:
            return

        payload = {**payload, "stream": True}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "SightSage/1.0",
            "Accept": "text/event-stream",
        }
        if self.referer:
            headers["HTTP-Referer"] = self.referer
        if self.app_name:
            headers["X-Title"] = self.app_name

        try:
            with httpx.stream(
                "POST",
                self._request_url(),
                content=body,
                headers=headers,
                timeout=LLM_TIMEOUT_SECONDS,
            ) as response:
                response.raise_for_status()
                return
        except Exception as exc:
            logger.warning("Legacy stream request failed: model=%s error=%s", self.model, exc.__class__.__name__)
            return None

    def _request_stream(self, payload: dict[str, Any], *, timeout_seconds: float | None = None):
        """流式 LLM 请求，逐 token yield content 文本。

        用于 SSE 流式输出场景。payload 自动设置 stream=True。
        Yields 纯文本 token 片段（已解码）。
        """
        if not self.enabled:
            return

        payload = {**payload, "stream": True}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "SightSage/1.0",
            "Accept": "text/event-stream",
        }
        if self.referer:
            headers["HTTP-Referer"] = self.referer
        if self.app_name:
            headers["X-Title"] = self.app_name

        try:
            with httpx.stream(
                "POST",
                self._request_url(),
                content=body,
                headers=headers,
                timeout=max(0.5, float(timeout_seconds or LLM_TIMEOUT_SECONDS)),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    line = line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        choices = chunk.get("choices") or []
                        if choices:
                            delta = (choices[0].get("delta") or {}) if isinstance(choices[0], dict) else {}
                            content = delta.get("content")
                            if isinstance(content, str) and content:
                                yield content
                    except json.JSONDecodeError:
                        continue
        except Exception as exc:
            logger.warning("LLM stream request failed: model=%s error=%s", self.model, exc.__class__.__name__)
            return

    def _request_url(self) -> str:
        normalized = self.base_url.rstrip("/")
        if self.wire_api == "responses":
            if normalized.endswith("/responses"):
                return normalized
            if normalized.endswith("/v1") or normalized.endswith("/api/v1"):
                return f"{normalized}/responses"
            return f"{normalized}/v1/responses"

        if normalized.endswith("/chat/completions"):
            return normalized
        if normalized.endswith("/v1") or normalized.endswith("/api/v1"):
            return f"{normalized}/chat/completions"
        return f"{normalized}/v1/chat/completions"

    def _resolve_wire_api(self, configured: str, base_url: str) -> str:
        clean = str(configured or "").strip().lower().replace("-", "_")
        if clean in {"responses", "chat_completions"}:
            return clean
        normalized_base = str(base_url or "").lower()
        if "subrouter.ai" in normalized_base:
            return "responses"
        return "chat_completions"

    def _api_reasoning_effort(self) -> str:
        clean = str(self.reasoning_effort or "").strip().lower()
        if not clean:
            return ""
        if clean == "xhigh":
            return "high"
        if clean in {"minimal", "low", "medium", "high"}:
            return clean
        return ""

    def _default_reasoning_effort(self) -> str:
        normalized_base = str(self.base_url or "").lower()
        normalized_model = str(self.model or "").lower()
        if "subrouter.ai" in normalized_base and normalized_model.startswith("gpt-5"):
            return "high"
        return ""

    def _normalize_user_content(
        self,
        *,
        user_prompt: str,
        user_content: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = []
        for item in user_content or []:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("type") or "").strip().lower()
            if item_type == "text":
                text = str(item.get("text") or "").strip()
                if text:
                    content.append({"type": "text", "text": text})
                continue
            if item_type == "image_url":
                url = str(item.get("image_url") or item.get("url") or "").strip()
                if url:
                    content.append({"type": "image_url", "image_url": url})
        if content:
            return content
        return [{"type": "text", "text": user_prompt}]

    def _responses_content(self, normalized_content: list[dict[str, Any]]) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = []
        for item in normalized_content:
            if item.get("type") == "text":
                text = str(item.get("text") or "").strip()
                if text:
                    content.append({"type": "input_text", "text": text})
                continue
            if item.get("type") == "image_url":
                url = str(item.get("image_url") or "").strip()
                if url:
                    content.append({"type": "input_image", "image_url": url})
        return content or [{"type": "input_text", "text": ""}]

    def _chat_message_content(self, normalized_content: list[dict[str, Any]]) -> str | list[dict[str, Any]]:
        if len(normalized_content) == 1 and normalized_content[0].get("type") == "text":
            return str(normalized_content[0].get("text") or "")
        content: list[dict[str, Any]] = []
        for item in normalized_content:
            if item.get("type") == "text":
                text = str(item.get("text") or "").strip()
                if text:
                    content.append({"type": "text", "text": text})
                continue
            if item.get("type") == "image_url":
                url = str(item.get("image_url") or "").strip()
                if url:
                    content.append({"type": "image_url", "image_url": {"url": url}})
        return content or ""

    def _build_prompt(self, question: str, hits: list[SearchHit], local_chunks: list[RetrievedChunk]) -> str:
        local_sections: list[str] = []
        for index, chunk in enumerate(local_chunks[:3], start=1):
            attraction_name = str(chunk.metadata.get("attraction_name") or "未知景点").strip()
            attraction_type = str(chunk.metadata.get("attraction_type") or "景点").strip()
            text = re.sub(r"\s+", " ", chunk.text).strip()
            local_sections.append(
                f"[本地资料 {index}] 名称：{attraction_name}，类型：{attraction_type}\n"
                f"内容：{text[:260]}"
            )

        web_sections: list[str] = []
        for index, hit in enumerate(hits[:5], start=1):
            snippet = re.sub(r"\s+", " ", hit.snippet).strip()
            url = hit.url.strip() or "无链接"
            web_sections.append(
                f"[联网结果 {index}] 标题：{hit.title.strip() or '未命名结果'}\n"
                f"摘要：{snippet[:220] or '无摘要'}\n"
                f"来源：{hit.source}\n"
                f"链接：{url}"
            )

        local_block = "\n\n".join(local_sections) if local_sections else "当前没有可用的本地资料。"
        web_block = "\n\n".join(web_sections) if web_sections else "当前没有可用的联网结果。"
        place_candidates = self._extract_place_candidates(question, hits)
        candidate_block = ""
        if place_candidates:
            candidate_block = "检索里出现的候选景点：" + "、".join(place_candidates[:8]) + "\n\n"

        requested_count = self._extract_requested_count(question)
        precise_fact_question = self._looks_like_precise_fact_question(question)
        recommend_question = any(
            term in question
            for term in ("推荐", "景点", "好玩", "游玩", "玩的地方", "值得去", "值得游玩", "攻略", "一日游", "两日游")
        )

        rules: list[str] = [
            "1. 只根据给定资料回答，不要编造。",
            "2. 回答尽量简洁，控制在 2 到 6 段内。",
        ]
        if precise_fact_question:
            rules.append("3. 如果问题是在问具体景点的门票、开放时间、预约、电话或地址，只回答该景点，不要扩展到别的景区。")
        elif recommend_question and requested_count:
            rules.append(f"3. 这是景点推荐问题，请优先列出 {requested_count} 个具体景区。")
            rules.append("4. 每个景区尽量写出名称、类型、门票、亮点；如果门票不明确，就写当前检索未明确。")
        elif recommend_question:
            rules.append("3. 这是景点推荐问题，请优先列出 3 到 6 个具体景区，不要只说景点类型。")
            rules.append("4. 每个景区尽量写出名称、类型、门票、亮点；如果门票不明确，就写当前检索未明确。")
        else:
            rules.append("3. 如果信息不足，要明确说明当前检索未确认，而不是强行下结论。")
        rules.extend(
            [
                "5. 如果资料里存在多个地点，优先围绕用户问题里明确提到的地点或景点作答。",
                "6. 不要输出 Markdown 标题，不要输出星号加粗符号。",
            ]
        )

        return (
            f"用户问题：{question.strip()}\n\n"
            "请根据下面资料回答。\n"
            f"回答规则：\n{chr(10).join(rules)}\n\n"
            f"{candidate_block}"
            f"本地资料：\n{local_block}\n\n"
            f"联网资料：\n{web_block}"
        )

    def _extract_place_candidates(self, question: str, hits: list[SearchHit]) -> list[str]:
        del question
        results: list[str] = []
        seen: set[str] = set()
        rejected_terms = {"旅游景点", "景点推荐", "热门景点", "景区门票", "旅游攻略", "景点大全", "好玩的地方"}
        for text in [hit.title for hit in hits[:5]] + [hit.snippet for hit in hits[:5]]:
            clean_text = re.sub(r"\s+", " ", str(text or "").strip())
            if not clean_text:
                continue
            for match in PLACE_NAME_PATTERN.findall(clean_text):
                clean_match = str(match or "").strip(" ，。；：:()（）[]【】")
                if (
                    not clean_match
                    or clean_match in seen
                    or clean_match in rejected_terms
                    or clean_match.endswith(("景点", "地方"))
                    or len(clean_match) < 2
                    or len(clean_match) > 12
                ):
                    continue
                seen.add(clean_match)
                results.append(clean_match)
                if len(results) >= 12:
                    return results
        return results

    def _looks_like_precise_fact_question(self, question: str) -> bool:
        fact_terms = ("门票", "票价", "多少钱", "收费", "开放时间", "营业时间", "预约", "电话", "地址")
        return any(term in question for term in fact_terms)

    def _extract_requested_count(self, question: str) -> int | None:
        digit_match = re.search(r"(\d+)\s*(?:个|处|家)?(?:景点|地方|景区)?", question)
        if digit_match:
            value = int(digit_match.group(1))
            return max(1, min(value, 10))

        chinese_match = re.search(r"([一二两三四五六七八九十])\s*(?:个|处|家)?(?:景点|地方|景区)?", question)
        if not chinese_match:
            return None
        value = CHINESE_NUMBER_MAP.get(chinese_match.group(1))
        if value:
            return max(1, min(value, 10))
        return None

    def _extract_text(self, data: dict[str, Any]) -> str:
        direct_text = data.get("output_text")
        if isinstance(direct_text, str) and direct_text.strip():
            return direct_text.strip()
        if isinstance(direct_text, list):
            parts = [str(item).strip() for item in direct_text if str(item).strip()]
            if parts:
                return "\n".join(parts)

        output = data.get("output")
        if isinstance(output, list):
            parts: list[str] = []
            for item in output:
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("text"), str) and item["text"].strip():
                    parts.append(item["text"].strip())
                for content in item.get("content") or []:
                    if not isinstance(content, dict):
                        continue
                    text = content.get("text") or content.get("content") or content.get("value") or ""
                    if isinstance(text, str) and text.strip():
                        parts.append(text.strip())
            if parts:
                return "\n".join(parts).strip()

        choices = data.get("choices") or []
        if choices:
            choice = choices[0] if isinstance(choices[0], dict) else {}
            message = choice.get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                parts: list[str] = []
                for item in content:
                    if not isinstance(item, dict):
                        continue
                    text = item.get("text") or item.get("content") or ""
                    if isinstance(text, str) and text.strip():
                        parts.append(text.strip())
                if parts:
                    return "\n".join(parts).strip()
            fallback_text = choice.get("text") or ""
            if isinstance(fallback_text, str) and fallback_text.strip():
                return fallback_text.strip()

        if isinstance(data.get("text"), str):
            return str(data.get("text") or "").strip()
        return ""

    def _extract_json_object(self, text: str) -> dict[str, Any] | None:
        stripped = text.strip()
        candidates = [stripped]
        fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.S)
        candidates.extend(fenced)
        inline = re.findall(r"(\{.*\})", stripped, flags=re.S)
        candidates.extend(inline)
        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except Exception:
                continue
            if isinstance(parsed, dict):
                return parsed
        return None
