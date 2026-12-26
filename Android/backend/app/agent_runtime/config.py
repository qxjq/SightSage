from __future__ import annotations

import os
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = APP_ROOT.parent
DATA_ROOT = APP_ROOT / "data"
AGENT_DATA_DIR = DATA_ROOT / "agent"
SESSION_CONTEXT_DIR = AGENT_DATA_DIR / "sessions"

SCENIC_INDEX_PATH = AGENT_DATA_DIR / "scenic_index.json"
TOURIST_PROFILE_PATH = AGENT_DATA_DIR / "tourist_behavior_profiles.json"

DEFAULT_CITY = "中国"
DEFAULT_TOP_K = 6
MAX_RECENT_TURNS = 6
MAX_SUMMARY_CHARS = 1200
MAX_TURN_TEXT_CHARS = 500
WEATHER_TIMEOUT_SECONDS = 8
LLM_TIMEOUT_SECONDS = 8
LLM_MAX_RETRIES = 0
LLM_RETRY_BASE_DELAY_SECONDS = 0.6


def read_local_property(key: str) -> str:
    local_properties = PROJECT_ROOT / "local.properties"
    if not local_properties.exists():
        return ""
    for line in local_properties.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        left, right = stripped.split("=", 1)
        if left.strip() == key:
            return right.strip().replace("\\:", ":").replace("\\=", "=")
    return ""


def read_config_value(key: str, default: str = "") -> str:
    return (os.getenv(key) or read_local_property(key) or default).strip()


def read_int_config(key: str, default: int) -> int:
    raw = read_config_value(key)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def read_float_config(key: str, default: float) -> float:
    raw = read_config_value(key)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


SESSION_CONTEXT_DIR.mkdir(parents=True, exist_ok=True)

LLM_TIMEOUT_SECONDS = read_float_config("LLM_TIMEOUT_SECONDS", LLM_TIMEOUT_SECONDS)
LLM_MAX_RETRIES = read_int_config("LLM_MAX_RETRIES", LLM_MAX_RETRIES)
LLM_RETRY_BASE_DELAY_SECONDS = read_float_config("LLM_RETRY_BASE_DELAY_SECONDS", LLM_RETRY_BASE_DELAY_SECONDS)

AGENT_MAX_TOOL_ROUNDS = read_int_config("AGENT_MAX_TOOL_ROUNDS", 2)
AGENT_RESPONSE_BUDGET_SECONDS = read_float_config("AGENT_RESPONSE_BUDGET_SECONDS", 14.0)
AGENT_TOOL_BUDGET_SECONDS = read_float_config("AGENT_TOOL_BUDGET_SECONDS", 5.0)
AGENT_RETRIEVE_TOP_K = read_int_config("AGENT_RETRIEVE_TOP_K", 8)
AGENT_RECOMMEND_TOP_K = read_int_config("AGENT_RECOMMEND_TOP_K", 15)
AGENT_ROUTE_RETRIEVE_TOP_K = read_int_config("AGENT_ROUTE_RETRIEVE_TOP_K", 3)
AGENT_TOOL_LLM_MAX_TOKENS = read_int_config("AGENT_TOOL_LLM_MAX_TOKENS", 512)
AGENT_ANSWER_MAX_TOKENS = read_int_config("AGENT_ANSWER_MAX_TOKENS", 4096)
AGENT_ANSWER_LLM_MODEL = read_config_value("AGENT_ANSWER_LLM_MODEL", "deepseek-v4-flash")
AGENT_MAX_PARALLEL_TOOLS = read_int_config("AGENT_MAX_PARALLEL_TOOLS", 4)
AGENT_MAX_FACILITY_ROUTE_WORKERS = read_int_config("AGENT_MAX_FACILITY_ROUTE_WORKERS", 6)

EMBEDDING_PROVIDER = read_config_value("EMBEDDING_PROVIDER", "bge").lower()
BGE_MODEL_PATH = read_config_value(
    "BGE_MODEL_PATH",
    str(PROJECT_ROOT / "models" / "bge-small-zh-v1.5"),
)
BGE_INDEX_CACHE_PATH = read_config_value(
    "BGE_INDEX_CACHE_PATH",
    str(AGENT_DATA_DIR / "bge-small-zh-v1.5.embeddings.npz"),
)
BGE_MODEL_NAME = read_config_value("BGE_MODEL_NAME", "BAAI/bge-small-zh-v1.5")
BGE_BATCH_SIZE = read_int_config("BGE_BATCH_SIZE", 32)
BGE_CANDIDATE_MULTIPLIER = read_int_config("BGE_CANDIDATE_MULTIPLIER", 6)
