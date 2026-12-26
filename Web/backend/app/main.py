from __future__ import annotations

from typing import Any
import importlib
import importlib.util
import sys

from fastapi import FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import database

ANDROID_BACKEND_APP_DIR = database.ANDROID_ROOT / 'backend' / 'app'
ANDROID_AGENT_PACKAGE = '_sightsage_android_backend_app'


def _load_android_agent_bridge():
    package = sys.modules.get(ANDROID_AGENT_PACKAGE)
    if package is None:
        package_init = ANDROID_BACKEND_APP_DIR / '__init__.py'
        spec = importlib.util.spec_from_file_location(
            ANDROID_AGENT_PACKAGE,
            package_init,
            submodule_search_locations=[str(ANDROID_BACKEND_APP_DIR)],
        )
        if spec is None or spec.loader is None:
            raise RuntimeError('Unable to load Android tourist Agent package.')
        package = importlib.util.module_from_spec(spec)
        sys.modules[ANDROID_AGENT_PACKAGE] = package
        spec.loader.exec_module(package)
    return importlib.import_module(f'{ANDROID_AGENT_PACKAGE}.agent_bridge')


def _agent_unavailable_status(reason: str) -> dict[str, Any]:
    detail = reason or 'Tourist Agent service is not enabled.'
    return {
        'llm_status': 'unavailable',
        'llm_model': 'not connected',
        'answer_llm_status': 'unavailable',
        'answer_llm_model': 'not connected',
        'brain_status': 'unavailable',
        'brain_model': 'not connected',
        'baidu_mcp_status': 'unknown',
        'baidu_ai_map_status': 'unknown',
        'baidu_place_status': 'unknown',
        'llm': {'status': 'unavailable', 'message': detail},
        'decision_brain': {'status': 'unavailable', 'message': detail},
        'baidu_mcp': {'status': 'unknown', 'message': 'Waiting for tourist Agent status.'},
        'baidu_ai_map': {'status': 'unknown', 'message': 'Waiting for tourist Agent status.'},
        'baidu_place': {'status': 'unknown', 'message': 'Waiting for tourist Agent status.'},
        'available_tools': [],
        'core_modules': {'status': 'unavailable', 'message': detail},
        'answer_llm': {'status': 'unavailable', 'message': detail},
    }


def _agent_degraded_chat(payload: dict[str, Any], reason: str) -> dict[str, Any]:
    session_id = str(payload.get('session_id') or 'web_agent')
    text = str(payload.get('text') or '').strip()
    answer = f'Tourist Agent service is temporarily unavailable: {reason or "check Android/backend Agent dependencies and configuration."}'
    return {
        'status': 'degraded',
        'session_id': session_id,
        'answer': answer,
        'sources': [],
        'location_status': payload.get('location') or {},
        'facility_plan': None,
        'route_plan': None,
        'weather': None,
        'decision': {
            'intent': 'unavailable',
            'tools': [],
            'resolved_tools': [],
            'fallback_tools': [],
            'search_mode': str(payload.get('search_mode') or 'auto'),
            'decision_source': 'web_admin_fallback',
            'notes': reason,
        },
        'query_analysis': {
            'original_question': text,
            'normalized_question': text,
            'effective_question': text,
            'search_queries': [text] if text else [],
            'intent_hint': 'unavailable',
            'model': '',
            'strategy': 'fallback',
        },
        'tool_results': [],
        'assistant_mode': 'web_admin_fallback',
        'suggestions': [
            'Ensure Web backend can access Android/backend/app/agent_runtime.',
            'Check Agent API keys and local data files.',
        ],
        'digital_human': {
            'enabled': False,
            'status': 'reserved',
            'voice_text': answer,
            'expression': 'friendly',
            'gesture': 'guide',
            'voice_style': 'warm',
            'lip_sync_payload': None,
            'avatar_action_payload': None,
        },
    }


from .schemas import (
    AdminSettings,
    AvatarProfile,
    AvatarProfilePayload,
    CrawlerComment,
    CrawlerImportPayload,
    CrawlerJob,
    CrawlerJobPayload,
    CrawlerPreviewPayload,
    CrawlerPreviewResponse,
    KnowledgeDocument,
    KnowledgeDocumentPayload,
    KnowledgeSummary,
)


database.init_database()

app = FastAPI(
    title='SightSage Admin API',
    description='景区管理端知识库、数字人形象、游客感受度、数据大屏与系统设置接口。',
    version='1.1.0',
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


@app.get('/api/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}


@app.get('/api/admin/sightsage')
def get_admin_data():
    return database.build_admin_data()


@app.post('/api/admin/sightsage/knowledge', response_model=KnowledgeDocument, status_code=status.HTTP_201_CREATED)
def create_knowledge_document(payload: KnowledgeDocumentPayload):
    return database.create_document(payload)


@app.post('/api/admin/sightsage/knowledge/sync', response_model=KnowledgeSummary)
def sync_knowledge(force: bool = Query(default=False)):
    return database.sync_local_knowledge(force=force)


@app.post('/api/admin/sightsage/knowledge/import', response_model=list[KnowledgeDocument])
def import_knowledge(payload: Any):
    imported = database.import_knowledge_json(payload)
    if not imported:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='未从 JSON 中识别到可导入的知识文档')
    return imported


@app.put('/api/admin/sightsage/knowledge/{document_id}', response_model=KnowledgeDocument)
def update_knowledge_document(document_id: str, payload: KnowledgeDocumentPayload):
    try:
        return database.update_document(document_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.delete('/api/admin/sightsage/knowledge/{document_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_knowledge_document(document_id: str):
    database.delete_document(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get('/api/admin/sightsage/avatar', response_model=AvatarProfile)
def get_avatar_profile():
    return database.get_avatar_profile()


@app.put('/api/admin/sightsage/avatar', response_model=AvatarProfile)
def update_avatar_profile(payload: AvatarProfilePayload):
    try:
        return database.update_avatar_profile(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.get('/api/admin/sightsage/avatar/preview')
def avatar_preview(frame: int = Query(default=1, ge=1, le=999)):
    path = database.avatar_preview_path(frame)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='数字人预览帧不存在')
    return FileResponse(path, media_type='image/jpeg', filename=f'avatar-{frame}.jpg')


@app.get('/api/admin/sightsage/avatar/frame/{frame}')
def avatar_frame(frame: int):
    path = database.avatar_preview_path(frame)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='数字人帧不存在')
    return FileResponse(path, media_type='image/jpeg', filename=f'avatar-{frame}.jpg')


@app.post('/api/admin/sightsage/crawler/jobs', response_model=CrawlerJob, status_code=status.HTTP_201_CREATED)
def create_crawler_job(payload: CrawlerJobPayload):
    return database.create_crawler_job(payload)


@app.get('/api/admin/sightsage/crawler/jobs', response_model=list[CrawlerJob])
def list_crawler_jobs():
    return database.list_crawler_jobs()


@app.post('/api/admin/sightsage/crawler/preview', response_model=CrawlerPreviewResponse)
def preview_crawler_comments(payload: CrawlerPreviewPayload):
    return database.preview_crawler_comments(payload)


@app.post('/api/admin/sightsage/crawler/import', response_model=list[CrawlerComment])
def import_crawler_comments(payload: CrawlerImportPayload):
    imported = database.import_crawler_comments(payload)
    if not imported:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='未识别到可导入的评论内容')
    return imported


@app.delete('/api/admin/sightsage/crawler/comments/{comment_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_crawler_comment(comment_id: str):
    database.delete_crawler_comment(comment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.put('/api/admin/sightsage/settings', response_model=AdminSettings)
def update_settings(payload: AdminSettings):
    return database.update_settings(payload)


@app.get('/api/admin/sightsage/agent/status')
def get_agent_status():
    try:
        bridge = _load_android_agent_bridge()
        agent = bridge.get_tourist_agent()
        return agent.get_status()
    except Exception as exc:
        return _agent_unavailable_status(str(exc))


@app.get('/api/v1/agent/status')
def get_agent_status_v1():
    return get_agent_status()


@app.post('/api/admin/sightsage/agent/chat')
def chat_with_agent(payload: dict[str, Any]):
    try:
        bridge = _load_android_agent_bridge()
        agent = bridge.get_tourist_agent()
        location = bridge.build_agent_location_payload(
            location=payload.get('location'),
            location_name=payload.get('location_name'),
            latitude=payload.get('latitude'),
            longitude=payload.get('longitude'),
        )
        return agent.ask(
            text=str(payload.get('text') or ''),
            session_id=str(payload.get('session_id') or 'web_agent'),
            tourist_id=str(payload.get('tourist_id') or '').strip() or None,
            behavior_profile=None,
            voice_transcript=payload.get('voice_transcript') or None,
            image_urls=payload.get('image_urls') or [],
            location=location,
            user_emotion=payload.get('user_emotion') or None,
            search_mode=str(payload.get('search_mode') or 'auto'),
        )
    except Exception as exc:
        return _agent_degraded_chat(payload, str(exc))


@app.post('/api/v1/agent/chat')
def chat_with_agent_v1(payload: dict[str, Any]):
    return chat_with_agent(payload)
