import type {
  AdminData,
  AdminSettings,
  AgentChatRequestPayload,
  AgentChatResponse,
  AgentStatusResponse,
  AvatarProfile,
  AvatarProfilePayload,
  CrawlerComment,
  CrawlerImportPayload,
  CrawlerJob,
  CrawlerJobPayload,
  CrawlerPreviewResponse,
  KnowledgeDocument,
  KnowledgeDocumentPayload,
  KnowledgeSummary,
} from '../types';

const configuredApiBase = import.meta.env.VITE_API_BASE_URL?.trim() ?? '';
export const apiBase = configuredApiBase.replace(/\/+$/, '');

export class ApiError extends Error {
  status: number;
  body: string;

  constructor(status: number, body: string, fallback: string) {
    super(formatApiErrorMessage(status, body, fallback));
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }
}

function formatApiErrorMessage(status: number, body: string, fallback: string) {
  if (!body) return fallback;
  try {
    const parsed = JSON.parse(body) as { detail?: unknown; message?: unknown };
    const detail = parsed.detail ?? parsed.message;
    if (typeof detail === 'string' && detail.trim()) return detail;
  } catch {
    // Keep non-JSON response bodies as-is.
  }
  return body;
}

async function requestJson<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers ?? {}),
    },
  });

  if (!response.ok) {
    const message = await response.text();
    throw new ApiError(response.status, message, `请求失败：${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export function assetUrl(path: string) {
  return `${apiBase}${path}`;
}

export function fetchAdminData() {
  return requestJson<AdminData>('/api/admin/sightsage');
}

export function syncKnowledge(force = false) {
  return requestJson<KnowledgeSummary>(`/api/admin/sightsage/knowledge/sync?force=${force ? 'true' : 'false'}`, {
    method: 'POST',
  });
}

export function importKnowledge(payload: unknown) {
  return requestJson<KnowledgeDocument[]>('/api/admin/sightsage/knowledge/import', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function createKnowledgeDocument(payload: KnowledgeDocumentPayload) {
  return requestJson<KnowledgeDocument>('/api/admin/sightsage/knowledge', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateKnowledgeDocument(id: string, payload: KnowledgeDocumentPayload) {
  return requestJson<KnowledgeDocument>(`/api/admin/sightsage/knowledge/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteKnowledgeDocument(id: string) {
  return requestJson<void>(`/api/admin/sightsage/knowledge/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
}

export function createCrawlerJob(payload: CrawlerJobPayload) {
  return requestJson<CrawlerJob>('/api/admin/sightsage/crawler/jobs', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchCrawlerJobs() {
  return requestJson<CrawlerJob[]>('/api/admin/sightsage/crawler/jobs');
}

export function previewCrawlerComments(payload: CrawlerJobPayload) {
  return requestJson<CrawlerPreviewResponse>('/api/admin/sightsage/crawler/preview', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function importCrawlerComments(payload: CrawlerImportPayload) {
  return requestJson<CrawlerComment[]>('/api/admin/sightsage/crawler/import', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteCrawlerComment(id: string) {
  return requestJson<void>(`/api/admin/sightsage/crawler/comments/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
}

export function updateAvatarProfile(payload: AvatarProfilePayload) {
  return requestJson<AvatarProfile>('/api/admin/sightsage/avatar', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function updateSettings(payload: AdminSettings) {
  return requestJson<AdminSettings>('/api/admin/sightsage/settings', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

function toRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function toStringArray(value: unknown) {
  return Array.isArray(value) ? value.map((item) => String(item)).filter(Boolean) : [];
}

function toRecordArray(value: unknown) {
  return Array.isArray(value) ? value.map(toRecord) : [];
}

function normalizeAgentChat(raw: unknown): AgentChatResponse {
  const data = toRecord(raw);
  const decision = toRecord(data.decision);
  const digitalHuman = toRecord(data.digital_human ?? data.digitalHuman);
  return {
    status: String(data.status ?? ''),
    sessionId: String(data.session_id ?? data.sessionId ?? ''),
    answer: String(data.answer ?? ''),
    sources: toRecordArray(data.sources),
    locationStatus: toRecord(data.location_status ?? data.locationStatus),
    facilityPlan: data.facility_plan ? toRecord(data.facility_plan) : null,
    routePlan: data.route_plan ? toRecord(data.route_plan) : null,
    weather: data.weather ? toRecord(data.weather) : null,
    decision: {
      intent: String(decision.intent ?? ''),
      tools: toStringArray(decision.tools),
      resolvedTools: toStringArray(decision.resolved_tools ?? decision.resolvedTools),
      fallbackTools: toStringArray(decision.fallback_tools ?? decision.fallbackTools),
      searchMode: String(decision.search_mode ?? decision.searchMode ?? ''),
      decisionSource: String(decision.decision_source ?? decision.decisionSource ?? ''),
      notes: String(decision.notes ?? ''),
    },
    queryAnalysis: data.query_analysis ? toRecord(data.query_analysis) : null,
    toolResults: Array.isArray(data.tool_results)
      ? data.tool_results.map((item) => {
        const tool = toRecord(item);
        return {
          tool: String(tool.tool ?? ''),
          ok: Boolean(tool.ok),
          message: String(tool.message ?? ''),
          data: toRecord(tool.data),
          sources: toRecordArray(tool.sources),
        };
      })
      : [],
    assistantMode: String(data.assistant_mode ?? data.assistantMode ?? ''),
    suggestions: toStringArray(data.suggestions),
    digitalHuman: {
      enabled: Boolean(digitalHuman.enabled),
      status: String(digitalHuman.status ?? ''),
      voiceText: String(digitalHuman.voice_text ?? digitalHuman.voiceText ?? ''),
      expression: String(digitalHuman.expression ?? 'friendly'),
      gesture: String(digitalHuman.gesture ?? 'guide'),
      voiceStyle: String(digitalHuman.voice_style ?? digitalHuman.voiceStyle ?? 'warm'),
      lipSyncPayload: digitalHuman.lip_sync_payload ? toRecord(digitalHuman.lip_sync_payload) : null,
      avatarActionPayload: digitalHuman.avatar_action_payload ? toRecord(digitalHuman.avatar_action_payload) : null,
    },
  };
}

function normalizeAgentStatus(raw: unknown): AgentStatusResponse {
  const data = toRecord(raw);
  return {
    llmStatus: String(data.llm_status ?? data.llmStatus ?? ''),
    llmModel: String(data.llm_model ?? data.llmModel ?? ''),
    answerLlmStatus: String(data.answer_llm_status ?? data.answerLlmStatus ?? ''),
    answerLlmModel: String(data.answer_llm_model ?? data.answerLlmModel ?? ''),
    brainStatus: String(data.brain_status ?? data.brainStatus ?? ''),
    brainModel: String(data.brain_model ?? data.brainModel ?? ''),
    baiduMcpStatus: String(data.baidu_mcp_status ?? data.baiduMcpStatus ?? ''),
    baiduAiMapStatus: String(data.baidu_ai_map_status ?? data.baiduAiMapStatus ?? ''),
    baiduPlaceStatus: String(data.baidu_place_status ?? data.baiduPlaceStatus ?? ''),
    llm: toRecord(data.llm),
    decisionBrain: toRecord(data.decision_brain ?? data.decisionBrain),
    baiduMcp: toRecord(data.baidu_mcp ?? data.baiduMcp),
    baiduAiMap: toRecord(data.baidu_ai_map ?? data.baiduAiMap),
    baiduPlace: toRecord(data.baidu_place ?? data.baiduPlace),
    availableTools: toRecordArray(data.available_tools ?? data.availableTools),
    coreModules: toRecord(data.core_modules ?? data.coreModules),
    answerLlm: toRecord(data.answer_llm ?? data.answerLlm),
  };
}

export async function fetchAgentStatus() {
  try {
    return normalizeAgentStatus(await requestJson<unknown>('/api/admin/sightsage/agent/status'));
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 404) throw error;
    return normalizeAgentStatus(await requestJson<unknown>('/api/v1/agent/status'));
  }
}

export async function sendAgentMessage(payload: AgentChatRequestPayload) {
  const requestOptions = {
    method: 'POST',
    body: JSON.stringify(payload),
  };
  try {
    return normalizeAgentChat(await requestJson<unknown>('/api/admin/sightsage/agent/chat', requestOptions));
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 404) throw error;
    return normalizeAgentChat(await requestJson<unknown>('/api/v1/agent/chat', requestOptions));
  }
}
