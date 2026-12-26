
from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import os
import re
import sqlite3
import socket
import time
import uuid
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from .schemas import (
    AdminDataResponse,
    AdminSettings,
    AvatarParameter,
    AvatarProfile,
    AvatarProfilePayload,
    ChartPoint,
    ChartSeries,
    CrawlerAuthSettings,
    CrawlerComment,
    CrawlerImportPayload,
    CrawlerJob,
    CrawlerJobPayload,
    CrawlerPreviewPayload,
    CrawlerPreviewResponse,
    DashboardSummary,
    DigitalHumanAsset,
    DigitalHumanModel,
    AttractionOption,
    HotQuestion,
    KnowledgeDocument,
    KnowledgeDocumentPayload,
    KnowledgeSummary,
    MetricCard,
    OverviewAccountItem,
    OverviewStats,
    PasswordPolicySettings,
    RuntimeConfigSettings,
    SentimentPoint,
    ServiceSuggestion,
    VisitorReport,
)

WEB_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = WEB_ROOT.parent
ANDROID_ROOT = WORKSPACE_ROOT / 'Android'
LEGACY_DATABASE_PATH = WEB_ROOT / 'backend' / 'sightsage.db'
SIGHTSAGE_DATA_ROOT = ANDROID_ROOT / 'backend' / 'data'
AGENT_DATA_ROOT = SIGHTSAGE_DATA_ROOT / 'agent'
DATABASE_PATH = SIGHTSAGE_DATA_ROOT / 'app.db'
APP_DATABASE_PATH = DATABASE_PATH
SCENIC_INDEX_PATH = AGENT_DATA_ROOT / 'scenic_index.json'
FEEDBACK_PATH = AGENT_DATA_ROOT / 'feedback.json'
SESSIONS_DIR = AGENT_DATA_ROOT / 'sessions'
DUIX_MODELS_ROOT = ANDROID_ROOT / 'app' / 'src' / 'main' / 'assets' / 'duix_models'
DUIX_RESOURCE_DIR = DUIX_MODELS_ROOT / 'gj_dh_res'

ADMIN_TABLES = (
    'knowledge_documents',
    'avatar_profile',
    'admin_settings',
    'knowledge_sync_state',
    'crawler_jobs',
    'crawler_comments',
)

PLATFORM_LABELS = {
    'all': '全部公开来源',
    'douyin': '抖音',
    'rednote': '小红书',
    'xiaohongshu': '小红书',
    'ctrip': '携程',
    'dianping': '大众点评',
    'mafengwo': '马蜂窝',
    'map': '地图评论',
    'kuaishou': '快手',
    'local': '本地记录',
    'web': '公开来源',
}

PUBLIC_REVIEW_PLATFORMS: dict[str, tuple[str, ...]] = {
    'all': ('抖音', '小红书', '携程', '大众点评', '马蜂窝', '百度地图', '高德地图', '快手'),
    'douyin': ('抖音',),
    'rednote': ('小红书',),
    'xiaohongshu': ('小红书',),
    'ctrip': ('携程',),
    'dianping': ('大众点评',),
    'mafengwo': ('马蜂窝',),
    'map': ('百度地图', '高德地图', '腾讯地图'),
    'kuaishou': ('快手',),
}

POSITIVE_WORDS = (
    '好评', '推荐', '值得', '震撼', '漂亮', '舒服', '方便', '干净', '热情', '丰富', '惊喜', '喜欢',
    '满意', '很棒', '不错', '美', '赞', '有趣', '好玩', '适合', '清晰', '顺畅', '贴心',
)
NEGATIVE_WORDS = (
    '差评', '失望', '拥挤', '排队', '贵', '脏', '乱', '坑', '不值', '不方便', '体验差', '态度差',
    '混乱', '一般', '太累', '踩雷', '不推荐', '等待', '堵', '难找',
)

ATTRACTION_ALIAS_GROUPS: dict[str, tuple[str, ...]] = {
    '桂林市两江景区': ('桂林象鼻山', '象鼻山', '象山景区', '象鼻山景区', '桂林象山景区', '两江象鼻山'),
}

ATTRACTION_ALIAS_LOOKUP = {
    alias: canonical
    for canonical, aliases in ATTRACTION_ALIAS_GROUPS.items()
    for alias in (canonical, *aliases)
}

ATTRACTION_SUFFIXES = ('风景名胜区', '风景区', '景区', '旅游区', '公园', '景点')


def _normalize_attraction_token(value: str) -> str:
    text = re.sub(r'[\s·•,，。:：;；（）()《》“”"\'、-]+', '', value.strip())
    for suffix in ATTRACTION_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix) + 1:
            text = text[:-len(suffix)]
    return text


def canonical_attraction_name(name: str) -> str:
    raw = str(name or '').strip()
    if not raw:
        return ''
    if raw in ATTRACTION_ALIAS_LOOKUP:
        return ATTRACTION_ALIAS_LOOKUP[raw]
    normalized = _normalize_attraction_token(raw)
    for alias, canonical in ATTRACTION_ALIAS_LOOKUP.items():
        alias_normalized = _normalize_attraction_token(alias)
        if normalized == alias_normalized or normalized.endswith(alias_normalized) or alias_normalized.endswith(normalized):
            return canonical
    return raw


def utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _connect() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_database() -> None:
    with _connect() as connection:
        connection.executescript(
            '''
            CREATE TABLE IF NOT EXISTS knowledge_documents (
              id TEXT PRIMARY KEY,
              title TEXT NOT NULL,
              category TEXT NOT NULL,
              version TEXT NOT NULL,
              status TEXT NOT NULL,
              source TEXT NOT NULL,
              attraction_name TEXT NOT NULL DEFAULT '',
              attraction_type TEXT NOT NULL DEFAULT '',
              city TEXT NOT NULL DEFAULT '',
              district TEXT NOT NULL DEFAULT '',
              summary TEXT NOT NULL,
              content TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS avatar_profile (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              model_name TEXT NOT NULL DEFAULT '',
              appearance TEXT NOT NULL,
              costume TEXT NOT NULL,
              voice TEXT NOT NULL,
              speaking_speed TEXT NOT NULL,
              culture_tags TEXT NOT NULL,
              tts_api_url TEXT NOT NULL DEFAULT '',
              tts_api_key TEXT NOT NULL DEFAULT '',
              status TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS admin_settings (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS knowledge_sync_state (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS crawler_jobs (
              id TEXT PRIMARY KEY,
              platform TEXT NOT NULL,
              keyword TEXT NOT NULL,
              status TEXT NOT NULL,
              comment_count INTEGER NOT NULL DEFAULT 0,
              source_url TEXT NOT NULL DEFAULT '',
              note TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS crawler_comments (
              id TEXT PRIMARY KEY,
              job_id TEXT NOT NULL DEFAULT '',
              platform TEXT NOT NULL,
              attraction_name TEXT NOT NULL DEFAULT '',
              canonical_attraction_name TEXT NOT NULL DEFAULT '',
              author TEXT NOT NULL DEFAULT '',
              content TEXT NOT NULL,
              sentiment TEXT NOT NULL,
              score REAL NOT NULL,
              published_at TEXT NOT NULL,
              source_url TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL
            );
            '''
        )
        _ensure_column(connection, 'knowledge_documents', 'attraction_name', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'knowledge_documents', 'attraction_type', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'knowledge_documents', 'city', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'knowledge_documents', 'district', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'crawler_jobs', 'source_url', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'crawler_jobs', 'note', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'crawler_comments', 'job_id', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'crawler_comments', 'source_url', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'crawler_comments', 'canonical_attraction_name', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'avatar_profile', 'tts_api_url', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'avatar_profile', 'tts_api_key', "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, 'avatar_profile', 'model_name', "TEXT NOT NULL DEFAULT ''")
        _backfill_canonical_attractions(connection)
        _migrate_legacy_admin_database(connection)
        _seed_database(connection)
        connection.commit()
    ensure_local_knowledge_seeded()


def _ensure_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row['name'] for row in connection.execute(f'PRAGMA table_info({table})')}
    if column not in columns:
        connection.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')


def _backfill_canonical_attractions(connection: sqlite3.Connection) -> None:
    rows = connection.execute(
        "SELECT id, attraction_name FROM crawler_comments WHERE canonical_attraction_name = '' OR canonical_attraction_name IS NULL"
    ).fetchall()
    for row in rows:
        connection.execute(
            'UPDATE crawler_comments SET canonical_attraction_name = ? WHERE id = ?',
            (canonical_attraction_name(row['attraction_name']), row['id']),
        )


def _migrate_legacy_admin_database(connection: sqlite3.Connection) -> None:
    if not LEGACY_DATABASE_PATH.exists() or LEGACY_DATABASE_PATH.resolve() == DATABASE_PATH.resolve():
        return
    legacy_connection: sqlite3.Connection | None = None
    try:
        legacy_connection = sqlite3.connect(f'{LEGACY_DATABASE_PATH.resolve().as_uri()}?mode=ro', uri=True)
        legacy_connection.row_factory = sqlite3.Row
        for table in ADMIN_TABLES:
            count = connection.execute(f'SELECT COUNT(*) AS count FROM {table}').fetchone()['count']
            if count:
                continue
            rows = legacy_connection.execute(f'SELECT * FROM {table}').fetchall()
            if not rows:
                continue
            columns = [description[0] for description in legacy_connection.execute(f'SELECT * FROM {table} LIMIT 1').description]
            placeholders = ', '.join('?' for _ in columns)
            connection.executemany(
                f"INSERT OR IGNORE INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
                [tuple(row[column] for column in columns) for row in rows],
            )
    except sqlite3.Error:
        return
    finally:
        if legacy_connection is not None:
            legacy_connection.close()


def _seed_database(connection: sqlite3.Connection) -> None:
    if connection.execute('SELECT COUNT(*) AS count FROM avatar_profile').fetchone()['count'] == 0:
        connection.execute(
            '''
            INSERT INTO avatar_profile
            (id, name, model_name, appearance, costume, voice, speaking_speed, culture_tags, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                'default-avatar',
                'Lily 导览数字人',
                _default_runtime_config().duixModelName,
                '端庄亲和的景区导览形象',
                '景区服务制服与自然色系配饰',
                '中文女声',
                '标准语速 1.0x',
                json.dumps(['导览', '讲解', '服务', '景区'], ensure_ascii=False),
                'active',
                utcnow(),
            ),
        )

    if connection.execute("SELECT COUNT(*) AS count FROM admin_settings WHERE key = 'ui'").fetchone()['count'] == 0:
        connection.execute(
            'INSERT INTO admin_settings (key, value, updated_at) VALUES (?, ?, ?)',
            ('ui', _default_settings().model_dump_json(), utcnow()),
        )


def _default_runtime_config() -> RuntimeConfigSettings:
    local_props = _read_android_local_properties()
    return RuntimeConfigSettings(
        apiBaseUrl=local_props.get('API_BASE_URL', ''),
        baiduMapAk=local_props.get('BAIDU_MAP_AK', ''),
        baiduMapStyleId=local_props.get('BAIDU_MAP_STYLE_ID', ''),
        baiduAiMapBaseUrl=local_props.get('BAIDU_AI_MAP_BASE_URL', ''),
        baiduAiMapAuthToken=local_props.get('BAIDU_AI_MAP_AUTH_TOKEN', ''),
        agentLlmApiKey=local_props.get('AGENT_LLM_API_KEY', ''),
        agentLlmBaseUrl=local_props.get('AGENT_LLM_BASE_URL', ''),
        agentLlmModel=local_props.get('AGENT_LLM_MODEL', ''),
        agentLlmWireApi=local_props.get('AGENT_LLM_WIRE_API', ''),
        agentLlmReasoningEffort=local_props.get('AGENT_LLM_REASONING_EFFORT', ''),
        duixModelName=local_props.get('duixModelName', 'Lily') or 'Lily',
    )


def _default_settings() -> AdminSettings:
    return AdminSettings(
        themeSkin='emerald',
        appearanceMode='system',
        particleEnabled=True,
        particleStarAverage=18,
        compactMode=False,
        chartRefreshSeconds=30,
        apiTimeoutSeconds=20,
        crawlerRefreshMinutes=60,
        crawlerAutoRefresh=False,
        avatarTestText='欢迎来到 SightSage 智慧景区，我是您的导览助手。',
        qaSearchMode='auto',
        passwordPolicy=PasswordPolicySettings(
            minLength=8,
            maxAttempts=5,
            lockMinutes=5,
            iterations=100000,
        ),
        runtimeConfig=_default_runtime_config(),
        crawlerAuth=CrawlerAuthSettings(),
    )


def _valid_settings_dict(raw: dict[str, Any]) -> dict[str, Any]:
    raw = dict(raw)
    raw.pop('duixH5', None)
    defaults = _default_settings().model_dump()
    defaults.update(raw)
    for nested_key in ('passwordPolicy', 'runtimeConfig', 'crawlerAuth'):
        nested_default = _default_settings().model_dump()[nested_key]
        if not isinstance(defaults.get(nested_key), dict):
            defaults[nested_key] = nested_default
        else:
            merged_nested = dict(nested_default)
            merged_nested.update(defaults[nested_key])
            defaults[nested_key] = merged_nested
    return defaults


def get_settings() -> AdminSettings:
    with _connect() as connection:
        row = connection.execute("SELECT value FROM admin_settings WHERE key = 'ui'").fetchone()
    if not row:
        return _default_settings()
    try:
        raw = json.loads(row['value'])
        if not isinstance(raw, dict):
            return _default_settings()
        return AdminSettings.model_validate(_valid_settings_dict(raw))
    except Exception:
        return _default_settings()


def update_settings(payload: AdminSettings) -> AdminSettings:
    with _connect() as connection:
        connection.execute(
            '''
            INSERT INTO admin_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            ''',
            ('ui', payload.model_dump_json(), utcnow()),
        )
        connection.commit()
    return payload


def _safe_json(path: Path, default: Any) -> Any:
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def _parse_datetime(value: Any) -> datetime | None:
    if value in (None, ''):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), UTC)
        except (ValueError, OSError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    for candidate in (text, text.replace(' ', 'T')):
        try:
            parsed = datetime.fromisoformat(candidate)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            continue
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%Y/%m/%d %H:%M:%S', '%Y/%m/%d'):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _date_labels(days: int = 7) -> list[date]:
    today = datetime.now().date()
    return [today - timedelta(days=offset) for offset in reversed(range(days))]


def _series_from_counter(counter: Counter[str], labels: list[date]) -> list[ChartPoint]:
    return [ChartPoint(label=day.strftime('%m/%d'), value=float(counter.get(day.isoformat(), 0))) for day in labels]


def _format_count(value: float | int) -> str:
    if value >= 10000:
        return f'{value / 10000:.1f}万'
    return str(int(value))


def _table_has_column(connection: sqlite3.Connection, table: str, column: str) -> bool:
    return column in {row['name'] for row in connection.execute(f'PRAGMA table_info({table})')}


def _app_stats() -> dict[str, Any]:
    stats: dict[str, Any] = {
        'users_count': 0,
        'profile_bound_count': 0,
        'latest_user': '',
        'users_by_day': Counter(),
        'active_sessions': 0,
        'session_by_day': Counter(),
        'review_count': 0,
        'avg_rating': 0.0,
        'rating_by_day': defaultdict(list),
        'review_topic_counter': Counter(),
    }
    with _connect() as connection:
        tables = {row['name'] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if 'users' in tables:
            stats['users_count'] = int(connection.execute('SELECT COUNT(*) AS count FROM users').fetchone()['count'] or 0)
            if _table_has_column(connection, 'users', 'tourist_profile_id'):
                stats['profile_bound_count'] = int(connection.execute("SELECT COUNT(*) AS count FROM users WHERE tourist_profile_id IS NOT NULL AND tourist_profile_id != ''").fetchone()['count'] or 0)
            if _table_has_column(connection, 'users', 'created_at'):
                for row in connection.execute('SELECT name, created_at FROM users ORDER BY created_at DESC'):
                    if not stats['latest_user'] and row['name']:
                        stats['latest_user'] = str(row['name'])
                    parsed = _parse_datetime(row['created_at'])
                    if parsed:
                        stats['users_by_day'][parsed.date().isoformat()] += 1
        if 'user_sessions' in tables:
            if _table_has_column(connection, 'user_sessions', 'is_current'):
                stats['active_sessions'] = int(connection.execute('SELECT COUNT(*) AS count FROM user_sessions WHERE is_current = 1').fetchone()['count'] or 0)
            if _table_has_column(connection, 'user_sessions', 'issued_at'):
                for row in connection.execute('SELECT issued_at FROM user_sessions'):
                    parsed = _parse_datetime(row['issued_at'])
                    if parsed:
                        stats['session_by_day'][parsed.date().isoformat()] += 1
        if 'reviews' in tables:
            row = connection.execute('SELECT COUNT(*) AS count, AVG(rating) AS avg_rating FROM reviews').fetchone()
            stats['review_count'] = int(row['count'] or 0)
            stats['avg_rating'] = float(row['avg_rating'] or 0)
            for row in connection.execute('SELECT title, content, rating, created_at FROM reviews ORDER BY created_at DESC'):
                parsed = _parse_datetime(row['created_at'])
                if parsed:
                    stats['rating_by_day'][parsed.date().isoformat()].append(float(row['rating'] or 0))
                topic = _topic_from_text(f"{row['title'] or ''} {row['content'] or ''}".strip())
                if topic:
                    stats['review_topic_counter'][topic] += 1
    return stats


def _agent_sessions() -> dict[str, Any]:
    result: dict[str, Any] = {
        'files': 0,
        'turns': 0,
        'route_turns': 0,
        'question_counter': Counter(),
        'intent_counter': Counter(),
        'session_by_day': Counter(),
    }
    if not SESSIONS_DIR.exists():
        return result

    for path in SESSIONS_DIR.glob('*.json'):
        data = _safe_json(path, {})
        if not isinstance(data, dict):
            continue
        result['files'] += 1
        parsed = _parse_datetime(data.get('updated_at'))
        if parsed:
            result['session_by_day'][parsed.date().isoformat()] += 1
        if data.get('last_intent'):
            result['intent_counter'][str(data.get('last_intent'))] += 1
        focus = data.get('focus_attraction') or data.get('current_focus', {}).get('attraction_name')
        if focus:
            result['intent_counter'][str(focus)] += 1
        for turn in data.get('recent_turns', []) or []:
            if not isinstance(turn, dict):
                continue
            question = str(turn.get('user', '')).strip()
            if not question:
                continue
            result['turns'] += 1
            normalized = question.replace('\n', ' ')[:48]
            result['question_counter'][normalized] += 1
            if any(keyword in question for keyword in ('路线', '怎么走', '公交', '停车', '附近', '地图', '导航')):
                result['route_turns'] += 1
    return result


def _feedback_stats() -> dict[str, Any]:
    data = _safe_json(FEEDBACK_PATH, {})
    events = data.get('events', []) if isinstance(data, dict) else []
    attraction_counter: Counter[str] = Counter()
    event_type_counter: Counter[str] = Counter()
    for event in events:
        if not isinstance(event, dict):
            continue
        attraction = str(event.get('attraction_name') or '').strip()
        if attraction:
            attraction_counter[attraction] += float(event.get('weight') or 1)
        event_type_counter[str(event.get('event_type') or 'appear')] += 1
    return {
        'total_events': int(data.get('total_events') or len(events)) if isinstance(data, dict) else len(events),
        'unique_attractions': int(data.get('unique_attractions') or len(attraction_counter)) if isinstance(data, dict) else len(attraction_counter),
        'attraction_counter': attraction_counter,
        'event_type_counter': event_type_counter,
    }


def _scenic_index() -> dict[str, Any]:
    data = _safe_json(SCENIC_INDEX_PATH, {})
    return data if isinstance(data, dict) else {}


def _known_attraction_names(limit: int = 400) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for canonical, aliases in ATTRACTION_ALIAS_GROUPS.items():
        for name in (canonical, *aliases):
            clean = str(name or '').strip()
            if clean and clean not in seen:
                names.append(clean)
                seen.add(clean)
    try:
        with _connect() as connection:
            rows = connection.execute(
                "SELECT attraction_name FROM knowledge_documents WHERE attraction_name != '' GROUP BY attraction_name ORDER BY COUNT(*) DESC LIMIT ?",
                (limit,),
            ).fetchall()
        for row in rows:
            clean = str(row['attraction_name'] or '').strip()
            if clean and clean not in seen:
                names.append(clean)
                seen.add(clean)
    except sqlite3.Error:
        pass
    data = _scenic_index()
    chunks = data.get('chunks', []) if isinstance(data, dict) else []
    if isinstance(chunks, list):
        for chunk in chunks[:limit]:
            if not isinstance(chunk, dict):
                continue
            metadata = chunk.get('metadata') or {}
            if not isinstance(metadata, dict):
                continue
            clean = str(metadata.get('attraction_name') or '').strip()
            if clean and clean not in seen:
                names.append(clean)
                seen.add(clean)
    return names


def _infer_attraction_from_text(text: str, fallback: str = '') -> str:
    content = str(text or '')
    for name in _known_attraction_names():
        if name and name in content:
            return canonical_attraction_name(name)
    fallback_name = str(fallback or '').strip()
    return canonical_attraction_name(fallback_name) if fallback_name else ''


def sync_local_knowledge(force: bool = False) -> KnowledgeSummary:
    data = _scenic_index()
    chunks = data.get('chunks', []) if isinstance(data, dict) else []
    if not isinstance(chunks, list):
        chunks = []
    imported_at = utcnow()
    with _connect() as connection:
        existing = connection.execute('SELECT COUNT(*) AS count FROM knowledge_documents').fetchone()['count']
        if existing > 0 and not force:
            return _knowledge_summary()
        if force:
            connection.execute("DELETE FROM knowledge_documents WHERE id LIKE 'kb-%' OR source LIKE 'SightSage%' OR source LIKE '%.json%' OR version LIKE '自动同步-%'")
        inserted = 0
        for chunk in chunks:
            if not isinstance(chunk, dict):
                continue
            text = str(chunk.get('text') or '').strip()
            metadata = chunk.get('metadata') or {}
            if not text or not isinstance(metadata, dict):
                continue
            category = _infer_category(text, metadata)
            chunk_id = str(chunk.get('id') or metadata.get('content_hash') or uuid.uuid4().hex)
            document_id = f'kb-{chunk_id}'[:96]
            connection.execute(
                '''
                INSERT INTO knowledge_documents
                (id, title, category, version, status, source, attraction_name, attraction_type, city, district, summary, content, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                ''',
                (
                    document_id,
                    _title_from_chunk(text, metadata, category),
                    category,
                    f"自动同步-{metadata.get('chunk_index', inserted + 1)}",
                    'published',
                    str(metadata.get('source') or data.get('source_file') or SCENIC_INDEX_PATH.name),
                    str(metadata.get('attraction_name') or '').strip(),
                    str(metadata.get('attraction_type') or '').strip(),
                    str(metadata.get('city') or '').strip(),
                    str(metadata.get('district') or '').strip(),
                    _summary_from_text(text),
                    text,
                    str(data.get('updated_at') or data.get('created_at') or imported_at),
                ),
            )
            inserted += 1
        connection.execute(
            'INSERT OR REPLACE INTO knowledge_sync_state (key, value, updated_at) VALUES (?, ?, ?)',
            ('scenic_index', json.dumps({'source': str(SCENIC_INDEX_PATH), 'chunks': len(chunks)}, ensure_ascii=False), imported_at),
        )
        connection.commit()
    return _knowledge_summary()


def ensure_local_knowledge_seeded() -> None:
    try:
        with _connect() as connection:
            count = connection.execute('SELECT COUNT(*) AS count FROM knowledge_documents').fetchone()['count']
            sync_row = connection.execute("SELECT key FROM knowledge_sync_state WHERE key = 'scenic_index'").fetchone()
        if count == 0:
            sync_local_knowledge(force=False)
        elif sync_row is None:
            sync_local_knowledge(force=True)
    except sqlite3.Error:
        return


def _infer_category(text: str, metadata: dict[str, Any]) -> str:
    preview = text[:500]
    if any(keyword in preview for keyword in ('开放', '营业', '门票', '预约', '价格', '入园', '购票')):
        return '游览服务'
    if any(keyword in preview for keyword in ('交通', '停车', '公交', '地铁', '路线', '导航', '到达')):
        return '交通指引'
    if any(keyword in preview for keyword in ('历史', '文化', '传说', '建筑', '非遗', '诗', '纪念')):
        return '文史资料'
    return str(metadata.get('attraction_type') or '').strip() or '景点资料'


def _summary_from_text(text: str, length: int = 180) -> str:
    compact = ' '.join(line.strip() for line in text.splitlines() if line.strip())
    compact = compact.replace('|', ' ').replace('  ', ' ')
    return compact[:length] + ('...' if len(compact) > length else '')


def _title_from_chunk(text: str, metadata: dict[str, Any], category: str) -> str:
    attraction = str(metadata.get('attraction_name') or '').strip()
    first = next((line.strip() for line in text.splitlines() if line.strip()), '')
    if attraction:
        return f'{attraction} · {category}'
    if '：' in first:
        return first.split('：', 1)[-1][:60]
    if ':' in first:
        return first.split(':', 1)[-1][:60]
    return first[:60] or '未命名景区资料'


def _knowledge_summary() -> KnowledgeSummary:
    category_counter: Counter[str] = Counter()
    attraction_counter: Counter[str] = Counter()
    sources: set[str] = set()
    with _connect() as connection:
        rows = connection.execute('SELECT category, source, attraction_name, updated_at FROM knowledge_documents').fetchall()
        sync_row = connection.execute("SELECT value, updated_at FROM knowledge_sync_state WHERE key = 'scenic_index'").fetchone()
    for row in rows:
        category_counter[row['category']] += 1
        if row['source']:
            sources.add(row['source'])
        if row['attraction_name']:
            attraction_counter[row['attraction_name']] += 1
    latest = sync_row['updated_at'] if sync_row else ''
    if not latest and rows:
        latest = max((str(row['updated_at']) for row in rows if row['updated_at']), default='')
    return KnowledgeSummary(
        totalChunks=len(rows),
        attractions=len(attraction_counter),
        dataSources=len(sources),
        lastUpdated=latest or '尚未同步',
        categories=[ChartPoint(label=label, value=float(value)) for label, value in category_counter.most_common(6)],
        topAttractions=[ChartPoint(label=label, value=float(value)) for label, value in attraction_counter.most_common(8)],
    )


def _row_to_document(row: sqlite3.Row) -> KnowledgeDocument:
    return KnowledgeDocument(
        id=row['id'],
        title=row['title'],
        category=row['category'],
        version=row['version'],
        status=row['status'],
        source=row['source'],
        attractionName=row['attraction_name'],
        attractionType=row['attraction_type'],
        city=row['city'],
        district=row['district'],
        summary=row['summary'],
        content=row['content'],
        updatedAt=row['updated_at'],
    )


def list_documents() -> list[KnowledgeDocument]:
    with _connect() as connection:
        rows = connection.execute('SELECT * FROM knowledge_documents ORDER BY updated_at DESC LIMIT 600').fetchall()
    return [_row_to_document(row) for row in rows]


def _build_version(title: str) -> str:
    return f'管理端-{datetime.now().strftime("%m%d")}-{abs(hash(title)) % 1000:03d}'


def create_document(payload: KnowledgeDocumentPayload) -> KnowledgeDocument:
    return _write_document(str(uuid.uuid4()), payload, status='published')


def update_document(document_id: str, payload: KnowledgeDocumentPayload) -> KnowledgeDocument:
    with _connect() as connection:
        row = connection.execute('SELECT id FROM knowledge_documents WHERE id = ?', (document_id,)).fetchone()
    if row is None:
        raise ValueError('未找到要更新的知识文档')
    return _write_document(document_id, payload, status='published')


def _write_document(document_id: str, payload: KnowledgeDocumentPayload, status: str) -> KnowledgeDocument:
    document = KnowledgeDocument(
        id=document_id,
        title=payload.title.strip(),
        category=payload.category.strip(),
        version=_build_version(payload.title),
        status=status,
        source=payload.source.strip(),
        attractionName=payload.attractionName.strip(),
        attractionType=payload.attractionType.strip(),
        city=payload.city.strip(),
        district=payload.district.strip(),
        summary=payload.summary.strip(),
        content=payload.content.strip(),
        updatedAt=utcnow(),
    )
    with _connect() as connection:
        connection.execute(
            '''
            INSERT INTO knowledge_documents
            (id, title, category, version, status, source, attraction_name, attraction_type, city, district, summary, content, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              title = excluded.title,
              category = excluded.category,
              version = excluded.version,
              status = excluded.status,
              source = excluded.source,
              attraction_name = excluded.attraction_name,
              attraction_type = excluded.attraction_type,
              city = excluded.city,
              district = excluded.district,
              summary = excluded.summary,
              content = excluded.content,
              updated_at = excluded.updated_at
            ''',
            (
                document.id,
                document.title,
                document.category,
                document.version,
                document.status,
                document.source,
                document.attractionName,
                document.attractionType,
                document.city,
                document.district,
                document.summary,
                document.content,
                document.updatedAt,
            ),
        )
        connection.commit()
    return document


def delete_document(document_id: str) -> None:
    with _connect() as connection:
        connection.execute('DELETE FROM knowledge_documents WHERE id = ?', (document_id,))
        connection.commit()


def _payload_from_import_item(item: dict[str, Any], fallback_source: str = 'JSON 导入') -> KnowledgeDocumentPayload | None:
    text = str(item.get('content') or item.get('text') or item.get('answer') or item.get('description') or '').strip()
    metadata = item.get('metadata') or {}
    if not isinstance(metadata, dict):
        metadata = {}
    title = str(item.get('title') or item.get('name') or '').strip()
    category = str(item.get('category') or item.get('type') or '').strip()
    if not title:
        title = _title_from_chunk(text, metadata, category or '景点资料')
    if not category:
        category = _infer_category(text, metadata)
    if not text:
        return None
    return KnowledgeDocumentPayload(
        title=title,
        category=category,
        source=str(item.get('source') or metadata.get('source') or fallback_source or 'JSON 导入').strip(),
        attractionName=str(item.get('attractionName') or item.get('attraction_name') or metadata.get('attraction_name') or item.get('name') or '').strip(),
        attractionType=str(item.get('attractionType') or item.get('attraction_type') or metadata.get('attraction_type') or '').strip(),
        city=str(item.get('city') or metadata.get('city') or '').strip(),
        district=str(item.get('district') or metadata.get('district') or '').strip(),
        summary=str(item.get('summary') or _summary_from_text(text)).strip(),
        content=text,
    )


def import_knowledge_json(raw: Any) -> list[KnowledgeDocument]:
    items: list[dict[str, Any]] = []
    source = 'JSON 导入'
    if isinstance(raw, dict):
        source = str(raw.get('source_file') or raw.get('source') or source)
        chunks = raw.get('chunks')
        if isinstance(chunks, list):
            items = [item for item in chunks if isinstance(item, dict)]
        elif isinstance(raw.get('documents'), list):
            items = [item for item in raw['documents'] if isinstance(item, dict)]
        elif isinstance(raw.get('items'), list):
            items = [item for item in raw['items'] if isinstance(item, dict)]
        else:
            items = [raw]
    elif isinstance(raw, list):
        items = [item for item in raw if isinstance(item, dict)]
    imported: list[KnowledgeDocument] = []
    for item in items:
        payload = _payload_from_import_item(item, source)
        if payload:
            imported.append(create_document(payload))
    return imported

def _analyze_sentiment(text: str) -> tuple[str, float]:
    positive = sum(1 for word in POSITIVE_WORDS if word in text)
    negative = sum(1 for word in NEGATIVE_WORDS if word in text)
    if positive > negative:
        return 'positive', min(0.98, 0.66 + positive * 0.08)
    if negative > positive:
        return 'negative', max(0.05, 0.34 - negative * 0.06)
    return 'neutral', 0.5


def _row_to_crawler_job(row: sqlite3.Row) -> CrawlerJob:
    return CrawlerJob(
        id=row['id'],
        platform=row['platform'],
        keyword=row['keyword'],
        status=row['status'],
        commentCount=int(row['comment_count'] or 0),
        sourceUrl=row['source_url'] if 'source_url' in row.keys() else '',
        createdAt=row['created_at'],
        updatedAt=row['updated_at'],
        note=row['note'],
    )


def _row_to_crawler_comment(row: sqlite3.Row) -> CrawlerComment:
    return CrawlerComment(
        id=row['id'],
        jobId=row['job_id'] if 'job_id' in row.keys() else '',
        platform=row['platform'],
        attractionName=row['attraction_name'],
        canonicalAttractionName=row['canonical_attraction_name'] if 'canonical_attraction_name' in row.keys() else canonical_attraction_name(row['attraction_name']),
        author=row['author'],
        content=row['content'],
        sentiment=row['sentiment'],
        score=float(row['score'] or 0),
        publishedAt=row['published_at'],
        sourceUrl=row['source_url'],
        collectedAt=row['created_at'],
    )


def crawler_keywords(limit: int = 12) -> list[str]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT attraction_name, COUNT(*) AS count FROM knowledge_documents WHERE attraction_name != '' GROUP BY attraction_name ORDER BY count DESC LIMIT ?",
            (limit,),
        ).fetchall()
    keywords = [row['attraction_name'] for row in rows]
    return keywords or ['西湖', '普陀山', '故宫', '黄山']


class CrawlerFetchError(Exception):
    def __init__(self, status: str, note: str):
        super().__init__(note)
        self.status = status
        self.note = note


def _read_android_local_properties() -> dict[str, str]:
    path = ANDROID_ROOT / 'local.properties'
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        values[key.strip()] = _unescape_properties_value(value.strip())
    return values


def _unescape_properties_value(value: str) -> str:
    return value.replace('\\:', ':').replace('\\=', '=').replace('\\\\', '\\')


def _deepseek_config() -> tuple[str, str, str]:
    local_props = _read_android_local_properties()
    api_key = (
        local_props.get('AGENT_LLM_API_KEY')
        or local_props.get('DEEPSEEK_API_KEY')
        or os.getenv('SIGHTSAGE_COMMENT_LLM_API_KEY')
        or os.getenv('AGENT_LLM_API_KEY')
        or os.getenv('DEEPSEEK_API_KEY')
        or ''
    ).strip()
    base_url = (
        local_props.get('AGENT_LLM_BASE_URL')
        or local_props.get('DEEPSEEK_BASE_URL')
        or os.getenv('SIGHTSAGE_COMMENT_LLM_BASE_URL')
        or os.getenv('AGENT_LLM_BASE_URL')
        or os.getenv('DEEPSEEK_BASE_URL')
        or 'https://api.deepseek.com'
    ).strip().rstrip('/')
    model = (
        local_props.get('AGENT_LLM_MODEL')
        or local_props.get('DEEPSEEK_MODEL')
        or os.getenv('SIGHTSAGE_COMMENT_LLM_MODEL')
        or os.getenv('AGENT_LLM_MODEL')
        or os.getenv('DEEPSEEK_MODEL')
        or 'deepseek-chat'
    ).strip()
    return api_key, base_url, model


def _collect_web_review_comments(keyword: str, platform: str, now: str) -> tuple[list[dict[str, str]], str]:
    search_results = _search_public_review_pages(keyword, platform)
    if not search_results:
        api_key, _, model = _deepseek_config()
        deepseek_status = f'DeepSeek 已配置（{model}）' if api_key else 'DeepSeek 未配置 API Key'
        return [], f'公开搜索源暂未返回可读取结果，{deepseek_status}，但缺少可交给 AI 抽取的公开证据；请稍后重试或指定评论页面。'
    evidence = _build_public_review_evidence(keyword, platform, search_results, now)
    comments = _extract_review_comments_with_deepseek(keyword, platform, evidence, now)
    if comments:
        return comments, f'已从公开来源整理 {len(comments)} 条最新评论。'
    comments = _comments_from_evidence_extracts(keyword, platform, evidence)
    if comments:
        return comments, f'已从可读取页面整理 {len(comments)} 条评论。'
    comments = _comments_from_search_results(keyword, platform, search_results, now)
    if comments:
        return comments, f'已从公开检索摘要整理 {len(comments)} 条评价线索，请核对来源后添加。'
    return [], '已检索公开来源，但未识别到真实评论内容；请粘贴评论或指定公开评论页链接。'


def _search_public_review_pages(keyword: str, platform: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    started_at = time.monotonic()
    max_search_seconds = 5.0
    for query in _public_review_queries(keyword, platform)[:2]:
        for searcher in (_duckduckgo_search, _bing_search, _baidu_search, _sogou_search):
            if time.monotonic() - started_at > max_search_seconds:
                return (_dedupe_search_results(results) or _platform_search_entry_results(keyword, platform))[:10]
            try:
                results.extend(searcher(query))
            except CrawlerFetchError:
                continue
            results = _dedupe_search_results(results)
            if len(results) >= 10:
                return results[:10]
    results = _dedupe_search_results(results)
    return (results or _platform_search_entry_results(keyword, platform))[:10]


def _public_review_queries(keyword: str, platform: str) -> list[str]:
    platform_names = PUBLIC_REVIEW_PLATFORMS.get(platform, PUBLIC_REVIEW_PLATFORMS['all'])
    queries = [
        f'{keyword} 游客评价',
        f'{keyword} 点评',
        f'{keyword} 游记攻略',
        f'{keyword} 评论 景区',
        f'{keyword} 好玩吗',
        f'{keyword} 避坑 推荐',
    ]
    for platform_name in platform_names[:6]:
        queries.append(f'{keyword} {platform_name} 游客评价')
        queries.append(f'{keyword} {platform_name} 点评 游记')
    return list(dict.fromkeys(queries))


def _search_engine_request(url: str, referer: str = '') -> str:
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Safari/537.36',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.6',
    }
    if referer:
        headers['Referer'] = referer
    request = urlrequest.Request(url, headers=headers)
    try:
        with urlrequest.urlopen(request, timeout=2) as response:
            charset = response.headers.get_content_charset() or 'utf-8'
            return response.read().decode(charset, errors='ignore')
    except (urlerror.URLError, TimeoutError) as exc:
        raise CrawlerFetchError('partial', f'公开来源检索暂时不可用：{exc}') from exc


def _duckduckgo_search(query: str) -> list[dict[str, str]]:
    url = 'https://duckduckgo.com/html/?' + urlparse.urlencode({'q': query})
    return _parse_duckduckgo_results(_search_engine_request(url))


def _bing_search(query: str) -> list[dict[str, str]]:
    url = 'https://www.bing.com/search?' + urlparse.urlencode({'q': query, 'mkt': 'zh-CN'})
    return _parse_generic_search_results(_search_engine_request(url, 'https://www.bing.com/'))


def _baidu_search(query: str) -> list[dict[str, str]]:
    url = 'https://www.baidu.com/s?' + urlparse.urlencode({'wd': query})
    return _parse_generic_search_results(_search_engine_request(url, 'https://www.baidu.com/'))


def _sogou_search(query: str) -> list[dict[str, str]]:
    url = 'https://www.sogou.com/web?' + urlparse.urlencode({'query': query})
    return _parse_generic_search_results(_search_engine_request(url, 'https://www.sogou.com/'))


def _platform_search_entry_results(keyword: str, platform: str) -> list[dict[str, str]]:
    platform_names = PUBLIC_REVIEW_PLATFORMS.get(platform, PUBLIC_REVIEW_PLATFORMS['all'])
    encoded = urlparse.quote(keyword)
    entries = [
        ('携程', f'https://you.ctrip.com/searchsite/?query={encoded}', '携程旅行公开搜索入口，可继续读取景点点评与游记线索。'),
        ('马蜂窝', f'https://www.mafengwo.cn/search/q.php?q={encoded}', '马蜂窝公开搜索入口，可继续读取游客游记与点评线索。'),
        ('百度地图', f'https://map.baidu.com/search/{encoded}/', '百度地图公开搜索入口，可继续读取地图评价线索。'),
        ('高德地图', f'https://www.amap.com/search?query={encoded}', '高德地图公开搜索入口，可继续读取地图评价线索。'),
        ('小红书', f'https://www.xiaohongshu.com/search_result?keyword={encoded}', '小红书公开搜索入口，可继续读取游客笔记线索。'),
        ('大众点评', f'https://www.dianping.com/search/keyword/2/0_{encoded}', '大众点评公开搜索入口，可继续读取消费点评线索。'),
    ]
    allowed = set(platform_names)
    return [
        {'title': f'{keyword} {name} 游客评价搜索', 'url': url, 'snippet': snippet, 'platform': name, 'entryOnly': 'true'}
        for name, url, snippet in entries
        if name in allowed or platform == 'all'
    ]


def _parse_duckduckgo_results(body: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    pattern = re.compile(r'<a[^>]+class="result__a"[^>]+href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>', re.S)
    snippet_pattern = re.compile(r'<a[^>]+class="result__snippet"[^>]*>(?P<snippet>.*?)</a>|<div[^>]+class="result__snippet"[^>]*>(?P<snippet2>.*?)</div>', re.S)
    snippets = snippet_pattern.findall(body)
    snippet_values = [_strip_html(a or b) for a, b in snippets]
    for index, match in enumerate(pattern.finditer(body)):
        url = _normalize_search_result_url(html.unescape(match.group('href')))
        if not url:
            continue
        title = _strip_html(match.group('title'))
        results.append({
            'title': title,
            'url': url,
            'snippet': snippet_values[index] if index < len(snippet_values) else '',
            'platform': _detect_platform(url, title),
        })
    return results


def _parse_generic_search_results(body: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    pattern = re.compile(r'<a[^>]+href=["\'](?P<href>[^"\']+)["\'][^>]*>(?P<title>.*?)</a>', re.S | re.I)
    for match in pattern.finditer(body):
        url = _normalize_search_result_url(html.unescape(match.group('href')))
        title = _strip_html(match.group('title'))
        if not _is_public_search_hit(url, title):
            continue
        results.append({
            'title': title,
            'url': url,
            'snippet': _nearby_search_snippet(body, match.end()),
            'platform': _detect_platform(url, title),
        })
    return _dedupe_search_results(results)[:20]


def _is_public_search_hit(url: str, title: str) -> bool:
    if not url or not title or not url.startswith(('http://', 'https://')):
        return False
    host = urlparse.urlparse(url).netloc.lower()
    blocked_hosts = ('bing.com', 'baidu.com', 'sogou.com', 'duckduckgo.com', 'microsoft.com')
    if any(blocked in host for blocked in blocked_hosts):
        return False
    platform_hosts = ('ctrip', 'dianping', 'mafengwo', 'xiaohongshu', 'xhslink', 'douyin', 'amap', 'baidu', 'sogou')
    return _looks_like_review_text(f'{title} {url}') or any(host_part in host for host_part in platform_hosts)


def _nearby_search_snippet(body: str, position: int) -> str:
    return _strip_html(body[position:position + 600])[:240]


def _normalize_search_result_url(raw_url: str) -> str:
    if raw_url.startswith('//duckduckgo.com/l/?') or raw_url.startswith('https://duckduckgo.com/l/?'):
        parsed = urlparse.urlparse(raw_url if raw_url.startswith('http') else 'https:' + raw_url)
        query = urlparse.parse_qs(parsed.query)
        raw_url = query.get('uddg', [''])[0]
    if raw_url.startswith('/link?') or raw_url.startswith('https://www.sogou.com/link?'):
        parsed = urlparse.urlparse(raw_url if raw_url.startswith('http') else 'https://www.sogou.com' + raw_url)
        query = urlparse.parse_qs(parsed.query)
        raw_url = query.get('url', query.get('u', ['']))[0]
    if raw_url.startswith('/url?') or raw_url.startswith('https://www.baidu.com/link?'):
        parsed = urlparse.urlparse(raw_url if raw_url.startswith('http') else 'https://www.baidu.com' + raw_url)
        query = urlparse.parse_qs(parsed.query)
        raw_url = query.get('url', query.get('wd', ['']))[0] or raw_url
    return raw_url.strip()


def _dedupe_search_results(results: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for result in results:
        url = result.get('url', '').strip()
        if not url or url in seen:
            continue
        seen.add(url)
        unique.append(result)
    return unique


def _detect_platform(url: str, title: str = '') -> str:
    text = f'{url} {title}'.lower()
    mapping = [
        ('douyin', '抖音'),
        ('xiaohongshu', '小红书'),
        ('xhslink', '小红书'),
        ('ctrip', '携程'),
        ('dianping', '大众点评'),
        ('mafengwo', '马蜂窝'),
        ('amap', '高德地图'),
        ('baidu', '百度地图'),
        ('map.qq', '腾讯地图'),
        ('kuaishou', '快手'),
    ]
    for needle, label in mapping:
        if needle in text:
            return label
    for label in ('抖音', '小红书', '携程', '大众点评', '马蜂窝', '百度地图', '高德地图', '腾讯地图', '快手'):
        if label in title:
            return label
    return '公开来源'


def _build_public_review_evidence(keyword: str, platform: str, results: list[dict[str, str]], now: str) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    auth = get_settings().crawlerAuth
    for result in results[:8]:
        item = {
            'title': str(result.get('title') or '').strip(),
            'url': str(result.get('url') or '').strip(),
            'snippet': str(result.get('snippet') or '').strip(),
            'platform': str(result.get('platform') or _detect_platform(str(result.get('url') or ''), str(result.get('title') or ''))),
            'entryOnly': str(result.get('entryOnly') or ''),
            'readableText': '',
            'extractedComments': [],
        }
        source_url = item['url']
        if source_url and item.get('entryOnly') != 'true':
            try:
                validated_url = _validate_public_url(source_url)
                body, content_type, final_url = _fetch_crawler_url(validated_url, auth)
                page_comments = _extract_comments_from_response(body, content_type, keyword, platform, final_url, now)
                item['url'] = final_url
                item['platform'] = str(item.get('platform') or _detect_platform(final_url, item['title']))
                item['readableText'] = _page_text_for_llm(body, content_type)
                item['extractedComments'] = page_comments[:8]
            except CrawlerFetchError:
                pass
        evidence.append(item)
    return evidence


def _page_text_for_llm(body: str, content_type: str) -> str:
    if not body:
        return ''
    if 'json' in content_type.lower():
        text = body
    else:
        text = _strip_html(body)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:5000]


def _comments_from_evidence_extracts(keyword: str, platform: str, evidence: list[dict[str, Any]]) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    for item in evidence:
        source_url = str(item.get('url') or '').strip()
        source_platform = str(item.get('platform') or '').strip() or PLATFORM_LABELS.get(platform, platform)
        extracted = item.get('extractedComments')
        if not isinstance(extracted, list):
            continue
        for record in extracted:
            if not isinstance(record, dict):
                continue
            content = str(record.get('content') or '').strip()
            if not _looks_like_review_text(content):
                continue
            attraction_name = str(record.get('attractionName') or keyword).strip() or keyword
            comments.append({
                'platform': str(record.get('platform') or source_platform),
                'attractionName': attraction_name,
                'canonicalAttractionName': str(record.get('canonicalAttractionName') or canonical_attraction_name(attraction_name)),
                'author': str(record.get('author') or '游客'),
                'content': content[:500],
                'publishedAt': str(record.get('publishedAt') or ''),
                'sourceUrl': str(record.get('sourceUrl') or source_url),
            })
    return _dedupe_comment_items(comments)[:10]


def _extract_review_comments_with_deepseek(keyword: str, platform: str, evidence: list[dict[str, Any]], now: str) -> list[dict[str, str]]:
    api_key, base_url, model = _deepseek_config()
    if not api_key:
        return []
    prompt = (
        '你是景区游客评价信息抽取助手。请只根据用户提供的公开检索证据抽取真实游客评价，'
        '证据包括搜索标题、摘要、可读取页面文本以及程序预抽取的评论候选。'
        '严禁编造评价、作者、地点、时间或链接；没有证据的字段填空字符串。'
        '只输出 JSON 对象，格式必须为：'
        '{"comments":[{"platform":"平台名称","attractionName":"景区或地点","author":"作者或游客",'
        '"content":"评价原文或可核验摘要","publishedAt":"YYYY-MM-DD 或原始时间",'
        '"sourceUrl":"证据中的 url"}]}。'
        'content 必须是游客评价或评价性摘要，需包含对体验、服务、交通、价格、景色、排队等的具体描述；'
        'sourceUrl 必须完全来自输入 evidence 的 url；优先输出最近、信息完整、不同来源的 3-10 条。'
    )
    payload = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': prompt},
            {'role': 'user', 'content': json.dumps({'keyword': keyword, 'platform': platform, 'now': now, 'evidence': evidence[:8]}, ensure_ascii=False)},
        ],
        'response_format': {'type': 'json_object'},
        'temperature': 0.2,
        'max_tokens': 2200,
    }
    request = urlrequest.Request(
        f'{base_url}/chat/completions',
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urlrequest.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode('utf-8', errors='ignore'))
    except Exception:
        return []
    content = str(data.get('choices', [{}])[0].get('message', {}).get('content') or '').strip()
    parsed = _try_json(content)
    if not isinstance(parsed, dict):
        return []
    comments = parsed.get('comments')
    if not isinstance(comments, list):
        return []
    allowed_urls = {str(item.get('url') or '').strip() for item in evidence if str(item.get('url') or '').strip()}
    normalized: list[dict[str, str]] = []
    for item in comments:
        if not isinstance(item, dict):
            continue
        source_url = str(item.get('sourceUrl') or item.get('url') or '').strip()
        if source_url and source_url not in allowed_urls:
            source_url = next((url for url in allowed_urls if url and (source_url in url or url in source_url)), '')
        if not source_url:
            continue
        content_text = str(item.get('content') or item.get('text') or '').strip()
        if not _looks_like_review_text(content_text):
            continue
        attraction_name = str(item.get('attractionName') or item.get('attraction') or keyword or '').strip()
        normalized.append({
            'platform': str(item.get('platform') or _detect_platform(source_url)).strip() or PLATFORM_LABELS.get(platform, platform),
            'attractionName': attraction_name or keyword,
            'canonicalAttractionName': canonical_attraction_name(attraction_name or keyword),
            'author': str(item.get('author') or '游客').strip(),
            'content': content_text[:500],
            'publishedAt': _normalize_crawler_time(str(item.get('publishedAt') or item.get('time') or ''), now),
            'sourceUrl': source_url,
        })
    return _dedupe_comment_items(normalized)[:10]


def _comments_from_search_results(keyword: str, platform: str, results: list[dict[str, str]], now: str) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    for result in results[:10]:
        snippet = str(result.get('snippet') or '').strip()
        title = str(result.get('title') or '').strip()
        content = _search_result_review_text(title, snippet)
        if not content:
            continue
        comments.append({
            'platform': result.get('platform') or PLATFORM_LABELS.get(platform, platform),
            'attractionName': keyword,
            'canonicalAttractionName': canonical_attraction_name(keyword),
            'author': '公开检索摘要',
            'content': content[:500],
            'publishedAt': _normalize_crawler_time('', now),
            'sourceUrl': result.get('url', ''),
        })
    return _dedupe_comment_items(comments)


def _search_result_review_text(title: str, snippet: str) -> str:
    content = re.sub(r'\s+', ' ', (snippet or title).strip())
    if not _looks_like_review_text(content):
        return ''
    if snippet and title and title not in snippet:
        content = f'{title}：{snippet}'
    return content


def _looks_like_review_text(text: str) -> bool:
    text = re.sub(r'\s+', ' ', text or '').strip()
    if len(text) < 8:
        return False
    review_terms = (
        '评价', '评论', '点评', '感受', '体验', '游客', '推荐', '好评', '差评', '满意', '失望',
        '排队', '服务', '门票', '价格', '交通', '停车', '讲解', '卫生', '景色', '风景', '夜游',
        '好玩', '值得', '不值', '方便', '拥挤', '干净', '热情', '漂亮', '攻略', '游记',
        '不错', '很棒', '喜欢', '适合', '拍照', '舒服', '震撼', '贵', '累', '难找', '踩雷',
        '搜索入口', '点评线索', '游记线索', '评价线索', '笔记线索',
    )
    return any(term in text for term in review_terms)


def _dedupe_comment_items(items: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for item in items:
        key = f"{item.get('content', '').strip()}::{item.get('sourceUrl', '').strip()}"
        if not item.get('content') or key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return _sort_comment_items_by_time(unique)


def _sort_comment_items_by_time(items: list[dict[str, str]]) -> list[dict[str, str]]:
    def sort_key(item: dict[str, str]) -> datetime:
        return _parse_datetime(item.get('publishedAt') or item.get('time')) or datetime.min.replace(tzinfo=UTC)

    return sorted(items, key=sort_key, reverse=True)


def _collect_crawler_comment_items(payload: CrawlerJobPayload | CrawlerPreviewPayload) -> tuple[str, str, str, str, str, str, list[dict[str, str]]]:
    now = utcnow()
    platform = payload.platform.strip() or 'all'
    source_url = payload.sourceUrl.strip()
    source_mode = payload.sourceMode or ('direct' if source_url else 'web')
    keyword = payload.keyword.strip()
    if source_mode == 'web' and not keyword:
        raise CrawlerFetchError('failed', '请输入要检索的景区名称。')
    if source_mode == 'direct' and not source_url:
        raise CrawlerFetchError('failed', '请先填写公开评论链接。')
    if source_mode == 'direct' and not keyword:
        keyword = '链接评论'
    status = 'completed'
    note = ''
    comments: list[dict[str, str]] = []
    try:
        if source_mode == 'local':
            comments = _comments_from_local_feedback(keyword, platform, source_url, now)
            note = f'已从游客端整理 {len(comments)} 条带景区的评价。' if comments else '游客端暂未匹配到带旅游景区的评价。'
        elif source_url:
            comments, note = _collect_public_comments(keyword, platform, source_url, now)
        else:
            comments, note = _collect_web_review_comments(keyword, platform, now)
        if source_mode == 'direct' and keyword == '链接评论':
            inferred = next((str(item.get('attractionName') or '').strip() for item in comments if str(item.get('attractionName') or '').strip() and str(item.get('attractionName') or '').strip() != '链接评论'), '')
            if inferred:
                keyword = canonical_attraction_name(inferred)
        if not comments:
            status = 'partial' if source_mode == 'web' else 'failed'
    except CrawlerFetchError as exc:
        status = exc.status
        note = exc.note
    except Exception as exc:
        status = 'failed'
        note = f'评论整理失败：{exc}'
    return now, platform, keyword, source_url, status, note, comments


def _preview_comment_from_item(item: dict[str, str], keyword: str, platform: str, source_url: str, now: str) -> CrawlerComment | None:
    content = str(item.get('content') or '').strip()
    if not content:
        return None
    attraction_name = str(item.get('attractionName') or keyword or '').strip()
    if not attraction_name or attraction_name == '链接评论':
        attraction_name = _infer_attraction_from_text(content) or '未知景区'
    canonical_name = str(item.get('canonicalAttractionName') or '').strip() or canonical_attraction_name(attraction_name) or _infer_attraction_from_text(content, attraction_name)
    sentiment, score = _analyze_sentiment(content)
    return CrawlerComment(
        id=f'tmp-{uuid.uuid4()}',
        jobId='',
        platform=str(item.get('platform') or PLATFORM_LABELS.get(platform, platform)),
        attractionName=attraction_name,
        canonicalAttractionName=canonical_name,
        author=str(item.get('author') or '游客'),
        content=content,
        sentiment=sentiment,
        score=score,
        publishedAt=_normalize_crawler_time(str(item.get('publishedAt') or item.get('time') or ''), now),
        sourceUrl=str(item.get('sourceUrl') or source_url),
        collectedAt=now,
    )


def preview_crawler_comments(payload: CrawlerPreviewPayload) -> CrawlerPreviewResponse:
    now, platform, keyword, source_url, status, note, comments = _collect_crawler_comment_items(payload)
    preview_comments = [comment for item in comments if (comment := _preview_comment_from_item(item, keyword, platform, source_url, now))]
    return CrawlerPreviewResponse(status=status, note=note, comments=preview_comments[:80])


def create_crawler_job(payload: CrawlerJobPayload) -> CrawlerJob:
    job_id = str(uuid.uuid4())
    now, platform, keyword, source_url, status, note, comments = _collect_crawler_comment_items(payload)
    with _connect() as connection:
        connection.execute(
            '''
            INSERT INTO crawler_jobs (id, platform, keyword, status, comment_count, source_url, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (job_id, platform, keyword, status, len(comments), source_url, note, now, utcnow()),
        )
        for item in comments:
            content = str(item.get('content') or '').strip()
            if not content:
                continue
            sentiment, score = _analyze_sentiment(content)
            connection.execute(
                '''
                INSERT INTO crawler_comments
                (id, job_id, platform, attraction_name, canonical_attraction_name, author, content, sentiment, score, published_at, source_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    str(uuid.uuid4()),
                    job_id,
                    str(item.get('platform') or PLATFORM_LABELS.get(platform, platform)),
                    keyword,
                    canonical_attraction_name(keyword),
                    str(item.get('author') or '游客'),
                    content,
                    sentiment,
                    score,
                    _normalize_crawler_time(str(item.get('publishedAt') or item.get('time') or ''), now),
                    str(item.get('sourceUrl') or source_url),
                    now,
                ),
            )
        connection.commit()
    return list_crawler_jobs(limit=1)[0]


def _collect_public_comments(keyword: str, platform: str, source_url: str, now: str) -> tuple[list[dict[str, str]], str]:
    validated_url = _validate_public_url(source_url)
    body, content_type, final_url = _fetch_crawler_url(validated_url, get_settings().crawlerAuth)
    comments = _extract_comments_from_response(body, content_type, keyword, platform, final_url, now)
    if comments:
        return comments, f'已从指定页面整理 {len(comments)} 条评论。'
    return [], '页面已读取，但未识别到评论内容。'


def _validate_public_url(source_url: str) -> str:
    parsed = urlparse.urlparse(source_url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise CrawlerFetchError('failed', '请输入有效的公开页面链接。')
    host = parsed.hostname or ''
    try:
        ip_address = ipaddress.ip_address(socket.gethostbyname(host))
        if ip_address.is_private or ip_address.is_loopback or ip_address.is_link_local:
            raise CrawlerFetchError('failed', '暂不支持读取内网或本机地址。')
    except socket.gaierror as exc:
        raise CrawlerFetchError('failed', '链接域名无法访问。') from exc
    return urlparse.urlunparse(parsed)


def _fetch_crawler_url(source_url: str, auth: CrawlerAuthSettings) -> tuple[str, str, str]:
    headers = {
        'User-Agent': auth.userAgent.strip() or 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Safari/537.36',
        'Accept': 'text/html,application/json;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.6',
    }
    if auth.cookie.strip():
        headers['Cookie'] = auth.cookie.strip()
    opener = urlrequest.build_opener()
    if auth.proxy.strip():
        opener.add_handler(urlrequest.ProxyHandler({'http': auth.proxy.strip(), 'https': auth.proxy.strip()}))
    request = urlrequest.Request(source_url, headers=headers)
    try:
        with opener.open(request, timeout=get_settings().apiTimeoutSeconds) as response:
            charset = response.headers.get_content_charset() or 'utf-8'
            body = response.read(2_000_000).decode(charset, errors='ignore')
            return body, response.headers.get('Content-Type', ''), response.geturl()
    except urlerror.HTTPError as exc:
        if exc.code in (401, 403):
            raise CrawlerFetchError('auth_required', '该页面需要授权或登录后才能读取。') from exc
        raise CrawlerFetchError('failed', f'页面读取失败：HTTP {exc.code}') from exc
    except (urlerror.URLError, TimeoutError) as exc:
        raise CrawlerFetchError('failed', f'页面读取失败：{exc}') from exc


def _extract_comments_from_response(body: str, content_type: str, keyword: str, platform: str, source_url: str, now: str) -> list[dict[str, str]]:
    if 'json' in content_type.lower():
        data = _try_json(body)
        if data is not None:
            return _extract_comments_from_json(data, keyword, source_url, now)
    data = _try_json(body)
    if data is not None:
        comments = _extract_comments_from_json(data, keyword, source_url, now)
        if comments:
            return comments
    comments = _extract_json_ld_comments(body, keyword, source_url, now)
    if comments:
        return comments
    comments = _extract_embedded_json_comments(body, keyword, source_url, now)
    if comments:
        return comments
    return _extract_comments_from_html(body, keyword, source_url, now)


def _try_json(text: str) -> Any | None:
    try:
        return json.loads(text)
    except Exception:
        return None


def _extract_comments_from_json(data: Any, keyword: str, source_url: str, now: str) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    for record in _walk_json_records(data):
        item = _comment_from_record(record, keyword, source_url, now)
        if item:
            comments.append(item)
    return _dedupe_comment_items(comments)[:80]


def _walk_json_records(data: Any) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if isinstance(data, dict):
        if _looks_like_comment_record(data):
            records.append(data)
        for value in data.values():
            records.extend(_walk_json_records(value))
    elif isinstance(data, list):
        for value in data:
            records.extend(_walk_json_records(value))
    return records


def _looks_like_comment_record(record: dict[str, Any]) -> bool:
    text_keys = ('content', 'comment', 'text', 'body', 'desc', 'description', 'review', 'commentText')
    return any(isinstance(record.get(key), str) and len(str(record.get(key)).strip()) >= 6 for key in text_keys)


def _comment_from_record(record: dict[str, Any], keyword: str, source_url: str, now: str) -> dict[str, str] | None:
    content = _first_string(record, ('content', 'comment', 'text', 'body', 'desc', 'description', 'review', 'commentText'))
    if not content or len(content) < 6:
        return None
    author = _first_string(record, ('author', 'user', 'userName', 'nickname', 'name')) or '游客'
    published_at = _first_string(record, ('publishedAt', 'publishTime', 'createdAt', 'createTime', 'time', 'date'))
    item_url = _first_string(record, ('sourceUrl', 'url', 'link', 'shareUrl')) or source_url
    platform_name = _first_string(record, ('platform', 'source', 'site')) or _detect_platform(item_url)
    attraction_name = _first_string(record, ('attractionName', 'attraction_name', 'poiName', 'spotName')) or keyword
    return {
        'platform': platform_name,
        'attractionName': attraction_name,
        'author': author,
        'content': content[:800],
        'publishedAt': _normalize_crawler_time(published_at, now),
        'sourceUrl': item_url,
    }


def _first_string(record: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)):
            return str(value)
    return ''


def _normalize_crawler_time(value: str, now: str) -> str:
    parsed = _parse_datetime(value)
    if parsed:
        return parsed.isoformat()
    if value:
        return value[:80]
    return now


def _extract_json_ld_comments(body: str, keyword: str, source_url: str, now: str) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    for match in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', body, re.S | re.I):
        data = _try_json(html.unescape(match.group(1).strip()))
        if data is not None:
            comments.extend(_extract_comments_from_json(data, keyword, source_url, now))
    return comments


def _extract_embedded_json_comments(body: str, keyword: str, source_url: str, now: str) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    for match in re.finditer(r'\{[^{}]*(?:comment|review|content|text)[^{}]*\}', body, re.S | re.I):
        data = _try_json(html.unescape(match.group(0)))
        if isinstance(data, dict):
            item = _comment_from_record(data, keyword, source_url, now)
            if item:
                comments.append(item)
    return _dedupe_comment_items(comments)[:40]


def _extract_comments_from_html(body: str, keyword: str, source_url: str, now: str) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    blocks = re.findall(r'<(?:div|li|article|section)[^>]+(?:comment|review|评价|评论)[^>]*>(.*?)</(?:div|li|article|section)>', body, re.S | re.I)
    if not blocks:
        blocks = re.findall(r'<p[^>]*>(.*?)</p>', body, re.S | re.I)
    for block in blocks[:80]:
        text = _strip_html(block)
        if len(text) < 8 or len(text) > 800:
            continue
        comments.append({
            'platform': _detect_platform(source_url),
            'attractionName': keyword,
            'author': '游客',
            'content': text,
            'publishedAt': now,
            'sourceUrl': source_url,
        })
    return _dedupe_comment_items(comments)


def _strip_html(fragment: str) -> str:
    text = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', fragment, flags=re.S | re.I)
    text = re.sub(r'<[^>]+>', ' ', text)
    return html.unescape(re.sub(r'\s+', ' ', text)).strip()


def _comments_from_local_feedback(keyword: str, platform: str, source_url: str, now: str) -> list[dict[str, str]]:
    comments: list[dict[str, str]] = []
    with _connect() as connection:
        tables = {row['name'] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if 'reviews' in tables:
            for row in connection.execute('SELECT title, content, rating, created_at FROM reviews ORDER BY created_at DESC LIMIT 80'):
                text = f"{row['title'] or ''} {row['content'] or ''}".strip()
                if keyword and keyword not in text:
                    continue
                attraction_name = _infer_attraction_from_text(text, keyword)
                if not attraction_name:
                    continue
                comments.append({
                    'platform': '游客端评价',
                    'attractionName': attraction_name,
                    'canonicalAttractionName': canonical_attraction_name(attraction_name),
                    'author': '游客',
                    'content': text or f'{keyword} 游客评分 {row["rating"]}',
                    'publishedAt': _normalize_crawler_time(str(row['created_at'] or ''), now),
                    'sourceUrl': source_url,
                })
    if comments:
        return comments
    return comments


def _parse_import_comment_record(record: dict[str, Any], default_keyword: str, default_platform: str, now: str) -> dict[str, str] | None:
    source_url = str(record.get('sourceUrl') or record.get('url') or '').strip()
    attraction_name = str(record.get('attractionName') or record.get('attraction_name') or default_keyword or '').strip()
    canonical_name = canonical_attraction_name(str(record.get('canonicalAttractionName') or attraction_name))
    content = _first_string(record, ('content', 'comment', 'text', 'body', 'desc', 'description', 'review', 'commentText'))
    if not content or len(content.strip()) < 6:
        return None
    return {
        'platform': str(record.get('platform') or default_platform or _detect_platform(source_url) or '公开来源'),
        'attractionName': attraction_name or canonical_name or default_keyword,
        'canonicalAttractionName': canonical_name or canonical_attraction_name(attraction_name or default_keyword),
        'author': _first_string(record, ('author', 'user', 'userName', 'nickname', 'name')) or '游客',
        'content': content.strip()[:800],
        'publishedAt': _normalize_crawler_time(_first_string(record, ('publishedAt', 'publishTime', 'createdAt', 'createTime', 'time', 'date')) or '', now),
        'sourceUrl': source_url,
    }


def import_crawler_comments(payload: CrawlerImportPayload) -> list[CrawlerComment]:
    now = utcnow()
    job_id = str(uuid.uuid4())
    keyword = payload.attractionName.strip() or '手动导入'
    comments: list[dict[str, str]] = []
    for record in payload.comments:
        if isinstance(record, dict):
            item = _parse_import_comment_record(record, keyword, payload.platform, now)
            if item:
                comments.append(item)
    with _connect() as connection:
        connection.execute(
            '''
            INSERT INTO crawler_jobs (id, platform, keyword, status, comment_count, source_url, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (job_id, payload.platform, keyword, 'completed', len(comments), '', f'手动导入 {len(comments)} 条评论。', now, now),
        )
        for item in comments:
            content = item['content']
            sentiment, score = _analyze_sentiment(content)
            connection.execute(
                '''
                INSERT INTO crawler_comments
                (id, job_id, platform, attraction_name, canonical_attraction_name, author, content, sentiment, score, published_at, source_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    str(uuid.uuid4()),
                    job_id,
                    item.get('platform') or payload.platform,
                    item.get('attractionName') or keyword,
                    item.get('canonicalAttractionName') or canonical_attraction_name(item.get('attractionName') or keyword),
                    item.get('author') or '游客',
                    content,
                    sentiment,
                    score,
                    _normalize_crawler_time(item.get('publishedAt', ''), now),
                    item.get('sourceUrl') or '',
                    now,
                ),
            )
        connection.commit()
    with _connect() as connection:
        rows = connection.execute('SELECT * FROM crawler_comments WHERE job_id = ? ORDER BY created_at DESC', (job_id,)).fetchall()
    return [_row_to_crawler_comment(row) for row in rows]


def delete_crawler_comment(comment_id: str) -> None:
    with _connect() as connection:
        connection.execute('DELETE FROM crawler_comments WHERE id = ?', (comment_id,))
        connection.commit()


def list_crawler_jobs(limit: int = 10) -> list[CrawlerJob]:
    with _connect() as connection:
        rows = connection.execute('SELECT * FROM crawler_jobs ORDER BY created_at DESC LIMIT ?', (limit,)).fetchall()
    return [_row_to_crawler_job(row) for row in rows]


def list_crawler_comments(limit: int = 24) -> list[CrawlerComment]:
    with _connect() as connection:
        rows = connection.execute('SELECT * FROM crawler_comments ORDER BY created_at DESC LIMIT ?', (limit,)).fetchall()
    return [_row_to_crawler_comment(row) for row in rows]


def crawler_attraction_options(comments: list[CrawlerComment]) -> list[AttractionOption]:
    grouped: dict[str, dict[str, Any]] = {}
    for comment in comments:
        canonical = comment.canonicalAttractionName or canonical_attraction_name(comment.attractionName) or '未知景点'
        group = grouped.setdefault(canonical, {'count': 0, 'aliases': set()})
        group['count'] += 1
        if comment.attractionName and comment.attractionName != canonical:
            group['aliases'].add(comment.attractionName)
    return [
        AttractionOption(label=label, value=label, count=int(data['count']), aliases=sorted(data['aliases']))
        for label, data in sorted(grouped.items(), key=lambda item: (-int(item[1]['count']), item[0]))
    ]

def _available_duix_model_names() -> list[str]:
    if not DUIX_MODELS_ROOT.exists():
        return []
    return sorted(
        directory.name
        for directory in DUIX_MODELS_ROOT.iterdir()
        if directory.is_dir() and directory.name != 'gj_dh_res'
    )


def _resolve_duix_model_name(model_name: str | None = None, fallback_model_name: str | None = None) -> str:
    candidate = (model_name or '').strip()
    names = _available_duix_model_names()
    if candidate in names:
        return candidate
    fallback = (fallback_model_name or '').strip() or _default_runtime_config().duixModelName.strip()
    if fallback in names:
        return fallback
    if 'Lily' in names:
        return 'Lily'
    return names[0] if names else (candidate or fallback or 'Lily')


def _duix_model_dir(model_name: str | None = None) -> Path:
    return DUIX_MODELS_ROOT / _resolve_duix_model_name(model_name)


def _current_avatar_model_name() -> str:
    with _connect() as connection:
        row = connection.execute('SELECT model_name FROM avatar_profile ORDER BY updated_at DESC LIMIT 1').fetchone()
    settings_model = get_settings().runtimeConfig.duixModelName
    return _resolve_duix_model_name(row['model_name'] if row else '', settings_model)


def _validate_duix_model_name(model_name: str) -> str:
    candidate = model_name.strip()
    if not candidate:
        candidate = _resolve_duix_model_name('')
    if candidate == 'gj_dh_res' or candidate not in _available_duix_model_names():
        raise ValueError(f'DUIX model [{candidate}] does not exist in Android/app/src/main/assets/duix_models')
    return candidate


def _digital_human_asset(model_name: str | None = None) -> DigitalHumanAsset:
    resolved_model_name = _resolve_duix_model_name(model_name)
    model_dir = DUIX_MODELS_ROOT / resolved_model_name
    raw_jpgs = model_dir / 'raw_jpgs'
    frames = sorted(raw_jpgs.glob('*.sij')) if raw_jpgs.exists() else []
    model_file = model_dir / 'dh_model.b'
    size_mb = round(model_file.stat().st_size / 1024 / 1024, 2) if model_file.exists() else 0.0
    return DigitalHumanAsset(
        name=resolved_model_name,
        modelPath=str(model_dir),
        resourcePath=str(DUIX_RESOURCE_DIR),
        previewFrame='/api/admin/sightsage/avatar/frame/1',
        frameCount=len(frames),
        modelSizeMb=size_mb,
        statusText='可用' if model_file.exists() and frames else '资源未完整',
    )


def _digital_human_models(active_model_name: str | None = None) -> list[DigitalHumanModel]:
    models: list[DigitalHumanModel] = []
    resolved_model_name = _resolve_duix_model_name(active_model_name)
    if not DUIX_MODELS_ROOT.exists():
        return models
    for directory in DUIX_MODELS_ROOT.iterdir():
        if not directory.is_dir() or directory.name == 'gj_dh_res':
            continue
        frames = list((directory / 'raw_jpgs').glob('*.sij')) if (directory / 'raw_jpgs').exists() else []
        model_file = directory / 'dh_model.b'
        models.append(DigitalHumanModel(
            name=directory.name,
            frameCount=len(frames),
            modelSizeMb=round(model_file.stat().st_size / 1024 / 1024, 2) if model_file.exists() else 0.0,
            active=directory.name == resolved_model_name,
        ))
    return sorted(models, key=lambda item: (not item.active, item.name.lower()))


def avatar_preview_path(frame: int = 1) -> Path:
    frames_dir = _duix_model_dir(_current_avatar_model_name()) / 'raw_jpgs'
    requested = frames_dir / f'{frame}.sij'
    if requested.exists():
        return requested
    first = next(iter(sorted(frames_dir.glob('*.sij'))), requested) if frames_dir.exists() else requested
    return first


def _parse_tags(raw_tags: str) -> list[str]:
    try:
        tags = json.loads(raw_tags)
        if isinstance(tags, list):
            return [str(tag) for tag in tags if str(tag).strip()]
    except Exception:
        pass
    return [tag.strip() for tag in raw_tags.split(',') if tag.strip()]


def get_avatar_profile() -> AvatarProfile:
    with _connect() as connection:
        row = connection.execute('SELECT * FROM avatar_profile ORDER BY updated_at DESC LIMIT 1').fetchone()
    if row is None:
        model_name = _resolve_duix_model_name(get_settings().runtimeConfig.duixModelName)
        asset = _digital_human_asset(model_name)
        return AvatarProfile(
            id='default-avatar',
            name='Lily 导览数字人',
            modelName=model_name,
            appearance='端庄亲和的景区导览形象',
            costume='景区服务制服',
            voice='中文女声',
            speakingSpeed='标准语速 1.0x',
            cultureTags=['导览', '讲解', '景区'],
            ttsApiUrl='',
            ttsApiKeyConfigured=False,
            status='active',
            updatedAt=utcnow(),
            asset=asset,
            parameters=[],
            models=_digital_human_models(model_name),
        )
    model_name = _resolve_duix_model_name(row['model_name'] if 'model_name' in row.keys() else '', get_settings().runtimeConfig.duixModelName)
    asset = _digital_human_asset(model_name)
    tts_api_url = row['tts_api_url'] if 'tts_api_url' in row.keys() else ''
    tts_api_key = row['tts_api_key'] if 'tts_api_key' in row.keys() else ''
    return AvatarProfile(
        id=row['id'],
        name=row['name'],
        modelName=model_name,
        appearance=row['appearance'],
        costume=row['costume'],
        voice=row['voice'],
        speakingSpeed=row['speaking_speed'],
        cultureTags=_parse_tags(row['culture_tags']),
        ttsApiUrl=tts_api_url,
        ttsApiKeyConfigured=bool(tts_api_key),
        status=row['status'],
        updatedAt=row['updated_at'],
        asset=asset,
        parameters=[
            AvatarParameter(key='model', label='当前模型', value=model_name, hint='必须与 Android DUIX 本地模型目录名完全一致'),
            AvatarParameter(key='voice', label='音色', value=row['voice'], hint='Android 端默认使用手机系统 TTS'),
            AvatarParameter(key='speed', label='语速', value=row['speaking_speed'], hint='用于 Web 预览和 Android 播报设置'),
            AvatarParameter(key='tts', label='TTS 配置', value=tts_api_url or '本地/系统 TTS', hint='已配置密钥' if tts_api_key else '未配置密钥'),
            AvatarParameter(key='frame_count', label='预览frames数', value=f'{asset.frameCount} frames', hint='来自当前模型 raw_jpgs 目录'),
            AvatarParameter(key='model_size', label='模型大小', value=f'{asset.modelSizeMb} MB', hint='按 dh_model.b 文件估算'),
        ],
        models=_digital_human_models(model_name),
    )


def update_avatar_profile(payload: AvatarProfilePayload) -> AvatarProfile:
    updated_at = utcnow()
    model_name = _validate_duix_model_name(payload.modelName)
    with _connect() as connection:
        existing = connection.execute('SELECT id, tts_api_key FROM avatar_profile ORDER BY updated_at DESC LIMIT 1').fetchone()
        avatar_id = existing['id'] if existing else 'default-avatar'
        tts_api_key = payload.ttsApiKey.strip() if payload.ttsApiKey.strip() else (existing['tts_api_key'] if existing else '')
        connection.execute(
            '''
            INSERT INTO avatar_profile
            (id, name, model_name, appearance, costume, voice, speaking_speed, culture_tags, tts_api_url, tts_api_key, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              name = excluded.name,
              model_name = excluded.model_name,
              appearance = excluded.appearance,
              costume = excluded.costume,
              voice = excluded.voice,
              speaking_speed = excluded.speaking_speed,
              culture_tags = excluded.culture_tags,
              tts_api_url = excluded.tts_api_url,
              tts_api_key = excluded.tts_api_key,
              status = excluded.status,
              updated_at = excluded.updated_at
            ''',
            (
                avatar_id,
                payload.name.strip(),
                model_name,
                payload.appearance.strip(),
                payload.costume.strip(),
                payload.voice.strip(),
                payload.speakingSpeed.strip(),
                json.dumps([tag.strip() for tag in payload.cultureTags if tag.strip()], ensure_ascii=False),
                payload.ttsApiUrl.strip(),
                tts_api_key,
                'active',
                updated_at,
            ),
        )
        current_settings = get_settings()
        current_settings.runtimeConfig.duixModelName = model_name
        connection.execute(
            '''
            INSERT INTO admin_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            ''',
            ('ui', current_settings.model_dump_json(), updated_at),
        )
        connection.commit()
    return get_avatar_profile()


def _topic_from_text(text: str) -> str:
    if not text:
        return ''
    for keyword in ('门票', '排队', '交通', '停车', '餐饮', '讲解', '服务', '卫生', '景色', '拍照'):
        if keyword in text:
            return keyword
    return text[:8]


def _overview_stats(app_stats: dict[str, Any], agent_stats: dict[str, Any], feedback_stats: dict[str, Any]) -> OverviewStats:
    labels = _date_labels(7)
    service_counter = Counter(app_stats['session_by_day'])
    service_counter.update(agent_stats['session_by_day'])
    service_trend = _series_from_counter(service_counter, labels) if sum(service_counter.values()) > 0 else []
    account_trend = _series_from_counter(app_stats['users_by_day'], labels) if sum(app_stats['users_by_day'].values()) > 0 else []
    satisfaction_trend: list[ChartPoint] = []
    if any(app_stats['rating_by_day'].values()):
        for day in labels:
            scores = app_stats['rating_by_day'].get(day.isoformat(), [])
            value = round((sum(scores) / len(scores)) * 20, 1) if scores else 0
            satisfaction_trend.append(ChartPoint(label=day.strftime('%m/%d'), value=value))
    weekly_service = int(sum(point.value for point in service_trend))
    today_key = datetime.now().date().isoformat()
    today_service = int(service_counter.get(today_key, 0))
    avg_rating = float(app_stats.get('avg_rating') or 0)
    satisfaction = int(round((avg_rating / 5) * 100)) if avg_rating else 0
    chart_series = [
        ChartSeries(key='service', label='服务会话', description='近 7 天游客使用与问答会话趋势', unit='次', preferredChart='line', points=service_trend),
        ChartSeries(key='account', label='注册账号', description='近 7 天新增游客账号趋势', unit='人', preferredChart='bar', points=account_trend),
        ChartSeries(key='satisfaction', label='满意度', description='近 7 天游客评分换算满意度', unit='%', preferredChart='line', points=satisfaction_trend),
    ]
    metrics = [
        MetricCard(label='本周服务', value=_format_count(weekly_service), delta=f'今日 {today_service} 次', tone='success', description='来自游客会话与问答记录'),
        MetricCard(label='注册账号', value=_format_count(app_stats['users_count']), delta=f"绑定画像 {app_stats['profile_bound_count']} 人", tone='info', description='来自游客账号记录'),
        MetricCard(label='活跃会话', value=_format_count(app_stats['active_sessions']), delta=f"问答 {agent_stats['turns']} 轮", tone='warning', description='当前仍有效的游客会话'),
        MetricCard(label='满意度', value=f'{satisfaction}%' if satisfaction else '--', delta=f"评论 {app_stats['review_count']} 条", tone='success' if satisfaction >= 80 else 'warning', description='来自游客评分与公开评论'),
    ]
    account_summary = [
        OverviewAccountItem(label='游客账号', value=str(app_stats['users_count']), hint='已注册游客总数'),
        OverviewAccountItem(label='画像绑定', value=str(app_stats['profile_bound_count']), hint='已关联游客画像的账号'),
        OverviewAccountItem(label='最近注册', value=app_stats.get('latest_user') or '暂无记录', hint='最近创建的游客账号'),
    ]
    notices: list[ServiceSuggestion] = []
    top_question = agent_stats['question_counter'].most_common(1)
    if top_question:
        notices.append(ServiceSuggestion(id='notice-question', title=f'高频问题：{top_question[0][0]}', priority='medium', description=f'本周出现 {top_question[0][1]} 次，可补充知识库或讲解词。'))
    top_attraction = feedback_stats['attraction_counter'].most_common(1)
    if top_attraction:
        notices.append(ServiceSuggestion(id='notice-focus', title=f'重点关注：{top_attraction[0][0]}', priority='high', description='游客行为记录显示该景点热度较高，建议检查讲解和服务指引。'))
    if not notices:
        notices.append(ServiceSuggestion(id='notice-empty', title='运营状态平稳', priority='low', description='暂无需要立即处理的异常指标。'))
    service_channels = [
        ChartPoint(label='游客账号', value=float(app_stats['users_count'])),
        ChartPoint(label='问答会话', value=float(agent_stats['turns'])),
        ChartPoint(label='本地反馈', value=float(feedback_stats['total_events'])),
        ChartPoint(label='公开评论', value=float(len(list_crawler_comments(200)))),
    ]
    user_segments = [
        ChartPoint(label='已绑定画像', value=float(app_stats['profile_bound_count'])),
        ChartPoint(label='未绑定画像', value=float(max(app_stats['users_count'] - app_stats['profile_bound_count'], 0))),
    ]
    return OverviewStats(
        metrics=metrics,
        chartSeries=chart_series,
        serviceTrend=service_trend,
        accountTrend=account_trend,
        userSegments=user_segments,
        serviceChannels=service_channels,
        accountSummary=account_summary,
        notices=notices,
    )


def _visitor_report(app_stats: dict[str, Any], agent_stats: dict[str, Any], feedback_stats: dict[str, Any]) -> VisitorReport:
    comments = list_crawler_comments(60)
    sentiment_counter = Counter(comment.sentiment for comment in comments)
    total = sum(sentiment_counter.values())
    if total:
        positive = round(sentiment_counter['positive'] / total * 100)
        negative = round(sentiment_counter['negative'] / total * 100)
        neutral = max(0, 100 - positive - negative)
    else:
        positive, neutral, negative = 0, 0, 0
    labels = _date_labels(7)
    trend_counter: Counter[str] = Counter()
    for comment in comments:
        parsed = _parse_datetime(comment.publishedAt) or _parse_datetime(comment.collectedAt)
        if parsed:
            trend_counter[parsed.date().isoformat()] += 1
    trend = [SentimentPoint(label=point.label, value=point.value) for point in _series_from_counter(trend_counter, labels)] if sum(trend_counter.values()) else []
    focus_counter: Counter[str] = Counter()
    for comment in comments:
        topic = comment.canonicalAttractionName or comment.attractionName or _topic_from_text(comment.content)
        if topic:
            focus_counter[topic] += 1
    suggestions: list[ServiceSuggestion] = []
    if negative > 20:
        suggestions.append(ServiceSuggestion(id='sentiment-negative', title='关注负向反馈', priority='high', description='近期负向评论占比较高，建议优先核查排队、价格与服务体验。'))
    if comments:
        top_platform = Counter(comment.platform for comment in comments).most_common(1)[0]
        suggestions.append(ServiceSuggestion(id='crawler-platform', title=f'{top_platform[0]} 评论较集中', priority='medium', description=f'已整理 {top_platform[1]} 条相关评论，可用于运营复盘。'))
    if not suggestions:
        suggestions.append(ServiceSuggestion(id='report-empty', title='等待更多评论', priority='low', description='可在评论采集助手中输入景区名称补充公开评论。'))
    return VisitorReport(
        period='近 7 天',
        positivePercent=positive,
        neutralPercent=neutral,
        negativePercent=negative,
        sentimentTrend=trend,
        focusTopics=[SentimentPoint(label=label, value=float(value)) for label, value in focus_counter.most_common(6)],
        suggestions=suggestions,
        crawlerKeywords=crawler_keywords(),
        crawlerJobs=list_crawler_jobs(),
        crawlerComments=comments[:24],
        attractionOptions=crawler_attraction_options(comments),
    )


def _dashboard_summary(app_stats: dict[str, Any], agent_stats: dict[str, Any]) -> DashboardSummary:
    labels = _date_labels(7)
    service_counter = Counter(app_stats['session_by_day'])
    service_counter.update(agent_stats['session_by_day'])
    satisfaction: list[SentimentPoint] = []
    if any(app_stats['rating_by_day'].values()):
        for day in labels:
            scores = app_stats['rating_by_day'].get(day.isoformat(), [])
            value = round((sum(scores) / len(scores)) * 20, 1) if scores else 0
            satisfaction.append(SentimentPoint(label=day.strftime('%m/%d'), value=value))
    hot_questions = [
        HotQuestion(question=question, count=count, category='游客问答', suggestion=f'建议补充对应知识内容，已出现 {count} 次。')
        for question, count in agent_stats['question_counter'].most_common(8)
    ]
    weekly_summary: list[str] = []
    if agent_stats['turns'] > 0:
        weekly_summary.append(f"本周游客问答累计 {agent_stats['turns']} 轮，路线与导航相关 {agent_stats['route_turns']} 轮。")
    if app_stats['users_count'] > 0 or app_stats['active_sessions'] > 0:
        weekly_summary.append(f"当前注册游客 {app_stats['users_count']} 人，活跃会话 {app_stats['active_sessions']} 个。")
    if app_stats['review_count'] > 0:
        weekly_summary.append(f"本地游客评价 {app_stats['review_count']} 条，平均评分 {float(app_stats.get('avg_rating') or 0):.1f}/5。")
    return DashboardSummary(
        serviceTrend=[SentimentPoint(label=point.label, value=point.value) for point in _series_from_counter(service_counter, labels)] if sum(service_counter.values()) > 0 else [],
        hotQuestions=hot_questions,
        satisfactionTrend=satisfaction,
        weeklySummary=weekly_summary,
    )


def build_admin_data() -> AdminDataResponse:
    app_stats = _app_stats()
    agent_stats = _agent_sessions()
    feedback_stats = _feedback_stats()
    return AdminDataResponse(
        overview=_overview_stats(app_stats, agent_stats, feedback_stats),
        knowledge=list_documents(),
        knowledgeSummary=_knowledge_summary(),
        avatar=get_avatar_profile(),
        report=_visitor_report(app_stats, agent_stats, feedback_stats),
        dashboard=_dashboard_summary(app_stats, agent_stats),
        settings=get_settings(),
    )
