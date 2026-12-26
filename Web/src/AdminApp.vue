<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import type { Component } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { ArrowLeft, ArrowRight, ChatDotRound, Connection, DataLine, Delete, Document, EditPen, Lock, Menu, Monitor, Plus, RefreshRight, Search, Setting, TrendCharts, UserFilled, View } from '@element-plus/icons-vue';
import * as echarts from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { ApiError, assetUrl, createKnowledgeDocument, deleteCrawlerComment, deleteKnowledgeDocument, fetchAdminData, fetchAgentStatus, importCrawlerComments, importKnowledge, previewCrawlerComments, sendAgentMessage, syncKnowledge, updateAvatarProfile, updateKnowledgeDocument, updateSettings } from './lib/api';
import type { AdminData, AdminSettings, AgentChatRequestPayload, AgentChatResponse, AgentStatusResponse, AvatarProfilePayload, ChartPoint, CrawlerComment, CrawlerJobPayload, KnowledgeDocument, KnowledgeDocumentPayload, PanelKey } from './types';

echarts.use([LineChart, BarChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);

type NavItem = { key: PanelKey; label: string; description: string; icon: Component };
type EChartsInstance = ReturnType<typeof echarts.init>;
type ChatRole = 'user' | 'assistant' | 'system';
type AvatarChatMessage = { id: string; role: ChatRole; text: string; time: string };
type AvatarSpeechResult = { text: string; audio?: string; spokenByDuix?: boolean; agentReply?: AgentChatResponse };
type SpeechRecognitionEventLike = { results?: ArrayLike<ArrayLike<{ transcript?: string }>> };
type SpeechRecognitionLike = { lang: string; interimResults: boolean; maxAlternatives: number; onresult: ((event: SpeechRecognitionEventLike) => void) | null; onerror: (() => void) | null; onend: (() => void) | null; start: () => void };
type CollectorMode = 'ai' | 'link' | 'visitor';
type CollectorView = 'cloud' | 'cards';
type CollectorModeOption = { value: CollectorMode; label: string; description: string; buttonText: string; placeholder: string };
type CollectorBubble = { label: string; count: number; level: number; radius: number; x: number; y: number; vx: number; vy: number; colorIndex: number };
type AgentModuleCard = { label: string; status: string; model?: string; detail?: string };
type AgentChatLog = { id: string; role: 'user' | 'assistant'; text: string; time: string; reply?: AgentChatResponse };
type AgentRouteOptionView = {
  index: number;
  mode: string;
  label: string;
  summary: string;
  distance: string;
  duration: string;
  deepLinkAppUrl: string;
  source: string;
  steps: string[];
  polylineCount: number;
  liveText: string;
  isSelected: boolean;
};
type AgentRouteCandidateView = {
  index: number;
  name: string;
  address: string;
  distance: string;
  latitude: number | null;
  longitude: number | null;
  optionsCount: number;
  selectedOptionIndex: number;
  selectedOptionLabel: string;
  isSelected: boolean;
};
type AgentRouteView = {
  summary: string;
  origin: string;
  destination: string;
  location: string;
  mode: string;
  distance: string;
  duration: string;
  alreadyArrived: boolean;
  deepLinkAppUrl: string;
  selectedCandidateIndex: number;
  selectedCandidateName: string;
  candidates: AgentRouteCandidateView[];
  options: AgentRouteOptionView[];
  routePoints: Array<{ latitude: number; longitude: number }>;
  selectedOption?: AgentRouteOptionView | null;
};
type WebLocationContext = {
  location_name: string;
  latitude: number;
  longitude: number;
  location: Record<string, unknown>;
};
type RoutePreviewPoint = {
  x: number;
  y: number;
  label: string;
  kind: 'origin' | 'destination' | 'via';
};
type AgentFacilityCandidateView = {
  index: number;
  name: string;
  address: string;
  summary: string;
  distance: string;
  deepLinkAppUrl: string;
  source: string;
};
type AgentFacilityView = {
  summary: string;
  searchType: string;
  displayLabel: string;
  searchAnchor: string;
  selectedIndex: number;
  candidates: AgentFacilityCandidateView[];
};
type ClickParticle = { id: string; x: number; y: number; tx: number; ty: number; size: number; delay: number; duration: number; rotate: number };
const panelMeta: Record<PanelKey, { title: string; description: string }> = {
  overview: { title: '数据总览', description: '用户使用、注册账号、服务人数与满意度趋势。' },
  knowledge: { title: '知识库管理', description: '维护讲解词、文史资料、常见问题和景点知识。' },
  avatar: { title: '数字人形象', description: '查看本地数字人效果，切换共享 DUIX 模型。' },
  report: { title: '游客感受度', description: '采集公开评论，分析游客关注点与情感趋势。' },
  agent: { title: '游客 Agent', description: '监控游客端智能体状态，测试问答、来源和数字人语音文本。' },
  dashboard: { title: '数据大屏', description: '面向游客中心投屏展示核心运营指标。' },
  settings: { title: '系统设置', description: '密码安全、主题皮肤、数字人和评论采集参数。' },
};
const navItems: NavItem[] = [
  { key: 'overview', label: '数据总览', description: '使用与服务', icon: DataLine },
  { key: 'knowledge', label: '知识库管理', description: '资料维护', icon: Document },
  { key: 'avatar', label: '数字人形象', description: '对话测试', icon: UserFilled },
  { key: 'report', label: '游客感受度', description: '舆情分析', icon: TrendCharts },
  { key: 'agent', label: '游客 Agent', description: '状态测试', icon: ChatDotRound },
  { key: 'dashboard', label: '数据大屏', description: '投屏总览', icon: Monitor },
  { key: 'settings', label: '系统设置', description: '主题安全', icon: Setting },
];
const avatarQuickTests = [
  { label: '问候测试', text: '请用一句话向游客问好，并介绍你是谁。' },
  { label: '讲解测试', text: '请用一段简短的话介绍普陀山景区的文化特色。' },
  { label: '语音测试', text: '请朗读：欢迎来到 SightSage 智慧景区，当前语音输出测试正常。' },
];
const collectorModes: CollectorModeOption[] = [
  { value: 'ai', label: 'AI检索评价', description: '根据景区名称检索公开来源中的真实游客评价。', buttonText: 'AI检索', placeholder: '请输入景区名称，如：桂林市两江景区' },
  { value: 'link', label: '链接解析评价', description: '根据公开评论链接解析页面中的评价内容。', buttonText: '解析链接', placeholder: '请粘贴公开评论链接' },
  { value: 'visitor', label: '游客端评价', description: '从游客端已发表且带旅游景区的评价中检索。', buttonText: '检索游客端评价', placeholder: '' },
];
const defaultSettings: AdminSettings = {
  themeSkin: 'emerald', appearanceMode: 'system', particleEnabled: true, particleStarAverage: 18, compactMode: false,
  chartRefreshSeconds: 30, apiTimeoutSeconds: 20, crawlerRefreshMinutes: 60, crawlerAutoRefresh: false,
  avatarTestText: '欢迎来到 SightSage 智慧景区，我是您的 AI 导游。', qaSearchMode: 'auto',
  passwordPolicy: { minLength: 8, maxAttempts: 5, lockMinutes: 5, iterations: 100000 },
  runtimeConfig: { apiBaseUrl: '', baiduMapAk: '', baiduMapStyleId: '', baiduAiMapBaseUrl: '', baiduAiMapAuthToken: '', agentLlmApiKey: '', agentLlmBaseUrl: '', agentLlmModel: '', agentLlmWireApi: '', agentLlmReasoningEffort: '', duixModelName: 'Lily' },
  crawlerAuth: { cookie: '', userAgent: '', proxy: '', publicOnly: true },
};
const activePanel = ref<PanelKey>('overview');
const loading = ref(true); const saving = ref(false); const error = ref(''); const adminData = ref<AdminData | null>(null);
const knowledgeSearch = ref(''); const selectedKnowledgeCategory = ref('全部'); const documentDialogVisible = ref(false); const editingDocumentId = ref<string | null>(null); const knowledgeImportText = ref('');
const overviewChartRef = ref<HTMLDivElement | null>(null); const reportChartRef = ref<HTMLDivElement | null>(null); const dashboardChartRef = ref<HTMLDivElement | null>(null);
const overviewChart = ref<EChartsInstance | null>(null); const reportChart = ref<EChartsInstance | null>(null); const dashboardChart = ref<EChartsInstance | null>(null);
const selectedChartKey = ref('service'); const clickedChartPoint = ref<{ label: string; value: number } | null>(null);
const sidebarCollapsed = ref(false); const avatarInput = ref(''); const avatarChat = ref<AvatarChatMessage[]>([]); const avatarTestText = ref(defaultSettings.avatarTestText);
const duixStatus = ref('本地数字人已就绪，可使用浏览器语音回退。'); const duixBooting = ref(false); const avatarTesting = ref(false); const duixSessionReady = ref(false); const localAvatarSpeaking = ref(false); const browserSpeechSupported = typeof window !== 'undefined' && 'speechSynthesis' in window;
let localAvatarTimer: number | null = null;
let wordCloudFrame = 0; let wordCloudLastTime = 0; let wordCloudPointer: { x: number; y: number; active: boolean } | null = null; let reducedMotionQuery: MediaQueryList | null = null;
const selectedComment = ref<CrawlerComment | null>(null); const commentDialogVisible = ref(false); const selectedReportAttraction = ref('all');
const collectorMode = ref<CollectorMode>('ai'); const collectorInput = ref(''); const temporaryReviews = ref<CrawlerComment[]>([]); const selectedTemporaryReviewIds = ref<string[]>([]); const collectorResultNote = ref('');
const collectorView = ref<CollectorView>('cloud'); const selectedWordBubble = ref(''); const clickParticles = ref<ClickParticle[]>([]);
const cursorFollowerRef = ref<HTMLDivElement | null>(null);
let cursorFollowerFrame = 0; let cursorFollowerX = -100; let cursorFollowerY = -100; let cursorFollowerVisible = false;
const wordCloudRef = ref<HTMLDivElement | null>(null); const collectorWordBubbles = ref<CollectorBubble[]>([]); const prefersReducedMotion = ref(false);
const agentStatus = ref<AgentStatusResponse | null>(null); const agentStatusLoading = ref(false); const agentTesting = ref(false); const agentInput = ref('桂林七星公园附近有什么适合亲子游的路线？'); const agentSessionId = ref(`web_agent_${Date.now()}`); const agentChat = ref<AgentChatLog[]>([]);
const knowledgeForm = reactive<KnowledgeDocumentPayload>({ title: '', category: '讲解词', source: '管理端补写', attractionName: '', attractionType: '', city: '', district: '', summary: '', content: '' });
const avatarForm = reactive<AvatarProfilePayload>({ name: '', modelName: 'Lily', appearance: '', costume: '', voice: '', speakingSpeed: '', cultureTags: [], ttsApiUrl: '', ttsApiKey: '' });
const settingsForm = reactive<AdminSettings>(structuredClone(defaultSettings)); const passwordForm = reactive({ current: '', next: '', confirm: '' });
const currentMeta = computed(() => panelMeta[activePanel.value]);
const overview = computed(() => adminData.value?.overview ?? null); const documents = computed(() => adminData.value?.knowledge ?? []); const knowledgeSummary = computed(() => adminData.value?.knowledgeSummary ?? null);
const avatar = computed(() => adminData.value?.avatar ?? null); const report = computed(() => adminData.value?.report ?? null); const dashboard = computed(() => adminData.value?.dashboard ?? null);
const appModeClass = computed(() => (settingsForm.appearanceMode === 'dark' ? 'mode-dark' : 'mode-light')); const appSkinClass = computed(() => `skin-${settingsForm.themeSkin}`);
const localAvatarFrame = ref(1);
const avatarPreviewVersion = ref(Date.now());
const avatarFrameSrc = computed(() => assetUrl(`/api/admin/sightsage/avatar/frame/${localAvatarFrame.value}?model=${encodeURIComponent(avatar.value?.modelName || avatarForm.modelName || 'Lily')}&v=${avatarPreviewVersion.value}`));
const chartOptions = computed(() => overview.value?.chartSeries.map((series) => ({ label: series.label, value: series.key })) ?? []);
const currentChartSeries = computed(() => overview.value?.chartSeries.find((series) => series.key === selectedChartKey.value) ?? overview.value?.chartSeries[0]);
const syncDateTime = computed(() => splitDateTime(knowledgeSummary.value?.lastUpdated)); const maxServiceChannel = computed(() => maxValue(overview.value?.serviceChannels ?? [])); const maxFocusTopic = computed(() => maxValue(report.value?.focusTopics ?? []));
const dashboardHotQuestions = computed(() => dashboard.value?.hotQuestions.slice(0, 5) ?? []); const reportComments = computed(() => report.value?.crawlerComments ?? []); const crawlerKeywords = computed(() => report.value?.crawlerKeywords.slice(0, 8) ?? []);
const reportAttractionOptions = computed(() => report.value?.attractionOptions ?? []);
const filteredReportComments = computed(() => {
  const scoped = selectedReportAttraction.value === 'all' ? reportComments.value : reportComments.value.filter((comment) => (comment.canonicalAttractionName || comment.attractionName) === selectedReportAttraction.value);
  const word = selectedWordBubble.value.trim();
  if (!word) return scoped;
  return scoped.filter((comment) => `${comment.canonicalAttractionName} ${comment.attractionName} ${comment.content}`.includes(word));
});
const currentCollectorMode = computed(() => collectorModes.find((mode) => mode.value === collectorMode.value) ?? collectorModes[0]);
const selectedTemporaryReviews = computed(() => temporaryReviews.value.filter((comment) => selectedTemporaryReviewIds.value.includes(comment.id)));
const wordCloudMotionEnabled = computed(() => settingsForm.particleEnabled && !prefersReducedMotion.value);
const collectorSubmitDisabled = computed(() => saving.value || (collectorMode.value !== 'visitor' && !collectorInput.value.trim()));
const avatarModeLabel = computed(() => avatar.value?.modelName ? `本地模型：${avatar.value.modelName}` : (browserSpeechSupported ? '本地数字人模式' : '静态本地模式'));
const avatarModeTagType = computed(() => avatar.value?.asset.statusText.includes('可用') ? 'success' : 'info');
const currentChartHasData = computed(() => hasPointData(currentChartSeries.value?.points));
const reportChartHasData = computed(() => hasPointData(report.value?.sentimentTrend));
const dashboardChartHasData = computed(() => hasPointData(dashboard.value?.serviceTrend) || hasPointData(dashboard.value?.satisfactionTrend));
const dashboardMetrics = computed(() => hasAnyDashboardData.value ? (overview.value?.metrics ?? []) : []);
const hasAnyDashboardData = computed(() => {
  const metrics = overview.value?.metrics ?? [];
  const metricTotal = metrics.reduce((total, metric) => total + numberFromDisplayValue(metric.value), 0);
  return metricTotal > 0 || hasPointData(dashboard.value?.serviceTrend) || hasPointData(dashboard.value?.satisfactionTrend) || (dashboard.value?.hotQuestions.length ?? 0) > 0;
});
const dashboardSummaries = computed(() => dashboard.value?.weeklySummary ?? []);
const reportFocusTopics = computed(() => report.value?.focusTopics ?? []);
const agentModuleCards = computed<AgentModuleCard[]>(() => {
  const status = agentStatus.value;
  if (!status) return [];
  return [
    { label: 'LLM 主模型', status: status.llmStatus || 'unknown', model: status.llmModel, detail: agentStatusDetail(status.llm) },
    { label: '回答模型', status: status.answerLlmStatus || 'unknown', model: status.answerLlmModel, detail: agentStatusDetail(status.answerLlm) },
    { label: '决策 Brain', status: status.brainStatus || 'unknown', model: status.brainModel, detail: agentStatusDetail(status.decisionBrain) },
    { label: '百度 MCP', status: status.baiduMcpStatus || 'unknown', detail: agentStatusDetail(status.baiduMcp) },
    { label: 'AI 地图', status: status.baiduAiMapStatus || 'unknown', detail: agentStatusDetail(status.baiduAiMap) },
    { label: '地点检索', status: status.baiduPlaceStatus || 'unknown', detail: agentStatusDetail(status.baiduPlace) },
  ];
});
const agentAvailableTools = computed(() => agentStatus.value?.availableTools ?? []);
const latestAgentReply = computed(() => [...agentChat.value].reverse().find((message) => message.role === 'assistant')?.reply ?? null);
const latestAgentRoute = computed<AgentRouteView | null>(() => buildAgentRouteView(latestAgentReply.value?.routePlan));
const latestAgentFacility = computed<AgentFacilityView | null>(() => buildAgentFacilityView(latestAgentReply.value?.facilityPlan));
const webLocationContext = ref<WebLocationContext | null>(null);
const webLocationStatus = ref<string>('定位中...');
const webLocationSupported = computed(() => typeof window !== 'undefined' && 'geolocation' in navigator);
let webLocationWatchId: number | null = null;
const knowledgeCategories = computed(() => ['全部', ...Array.from(new Set(documents.value.map((doc) => doc.category).filter(Boolean)))]);
const filteredDocuments = computed(() => { const keyword = knowledgeSearch.value.trim().toLowerCase(); return documents.value.filter((doc) => { const matchCategory = selectedKnowledgeCategory.value === '全部' || doc.category === selectedKnowledgeCategory.value; const content = `${doc.title} ${doc.category} ${doc.attractionName} ${doc.source} ${doc.summary} ${doc.content}`.toLowerCase(); return matchCategory && (!keyword || content.includes(keyword)); }); });
function syncSelectedChartKey() {
  const series = overview.value?.chartSeries ?? [];
  const seriesWithData = series.find((item) => item.points.length > 0) ?? series[0];
  if (seriesWithData && !series.some((item) => item.key === selectedChartKey.value && item.points.length > 0)) selectedChartKey.value = seriesWithData.key;
}
async function scheduleChartRender() {
  await nextTick();
  await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
  renderCharts(); resizeCharts();
  await new Promise<void>((resolve) => setTimeout(resolve, 80));
  renderCharts(); resizeCharts();
}
async function loadAdminData() {
  loading.value = true;
  error.value = '';
  try {
    adminData.value = await fetchAdminData();
    fillAvatarForm();
    fillSettingsForm();
    syncSelectedChartKey();
    if (avatarChat.value.length === 0) pushAvatarMessage('system', '管理端已连接当前数字人形象，可输入问题测试讲解和语音输出。');
  } catch (requestError) { error.value = requestError instanceof Error ? requestError.message : '管理端数据加载失败'; }
  finally { loading.value = false; await scheduleChartRender(); }
}
async function loadAgentStatus(showToast = false) {
  agentStatusLoading.value = true;
  try {
    agentStatus.value = await fetchAgentStatus();
    if (showToast) ElMessage.success('游客 Agent 状态已刷新。');
  } catch (requestError) {
    agentStatus.value = null;
    if (showToast) ElMessage.error(agentRequestErrorMessage(requestError, '游客 Agent 状态读取失败。'));
  } finally {
    agentStatusLoading.value = false;
  }
}
function agentRequestErrorMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError && error.status === 404) return '游客 Agent 接口未找到，请先启动 Web 后端或 Android/backend 服务。';
  if (error instanceof Error && error.message.trim()) return error.message;
  return fallback;
}
async function askTouristAgent(question: string, sessionId = agentSessionId.value) {
  const payload: AgentChatRequestPayload = {
    session_id: sessionId,
    text: question,
    search_mode: 'auto',
  };
  if (webLocationContext.value) {
    payload.location_name = webLocationContext.value.location_name;
    payload.latitude = webLocationContext.value.latitude;
    payload.longitude = webLocationContext.value.longitude;
    payload.location = webLocationContext.value.location;
  }
  return sendAgentMessage(payload);
}
async function sendAgentTestMessage() {
  const question = agentInput.value.trim();
  if (!question || agentTesting.value) return ElMessage.warning('请输入要测试的游客问题。');
  agentInput.value = '';
  agentTesting.value = true;
  agentChat.value = [...agentChat.value, { id: `agent-user-${Date.now()}`, role: 'user', text: question, time: formatNow() }];
  try {
    const reply = await askTouristAgent(question);
    agentChat.value = [...agentChat.value, { id: `agent-assistant-${Date.now()}`, role: 'assistant', text: reply.answer || reply.digitalHuman.voiceText || 'Agent 未返回文本。', time: formatNow(), reply }];
  } catch (requestError) {
    const friendlyMessage = agentRequestErrorMessage(requestError, '游客 Agent 测试失败。');
    agentChat.value = [...agentChat.value, { id: `agent-assistant-${Date.now()}`, role: 'assistant', text: friendlyMessage, time: formatNow() }];
    ElMessage.error(friendlyMessage);
  } finally {
    agentTesting.value = false;
  }
}
function resetAgentSession() {
  agentSessionId.value = `web_agent_${Date.now()}`;
  agentChat.value = [];
  ElMessage.success('已创建新的 Web 测试会话。');
}
function agentStatusDetail(value: Record<string, unknown>) {
  const candidates = ['status', 'config_status', 'model', 'provider', 'message', 'reason'];
  return candidates.map((key) => value[key]).find((item) => typeof item === 'string' && item.trim()) as string | undefined;
}
function agentToolName(tool: Record<string, unknown>) {
  return String(tool.name ?? tool.tool ?? tool.id ?? tool.label ?? '未命名工具');
}
function agentToolDescription(tool: Record<string, unknown>) {
  return String(tool.description ?? tool.summary ?? tool.type ?? '可由游客 Agent 调度。');
}
function agentNumberDisplay(value: unknown, unit = '') {
  const numberValue = Number(value);
  if (!Number.isFinite(numberValue) || numberValue < 0) return '—';
  if (unit === 'm') return numberValue >= 1000 ? `${(numberValue / 1000).toFixed(numberValue >= 10000 ? 0 : 1)} km` : `${Math.round(numberValue)} m`;
  if (unit === 's') {
    const minutes = Math.floor(numberValue / 60);
    const seconds = Math.round(numberValue % 60);
    return minutes > 0 ? `${minutes} 分 ${seconds} 秒` : `${seconds} 秒`;
  }
  return Number.isInteger(numberValue) ? `${numberValue}` : `${numberValue.toFixed(1)}`;
}
function agentString(value: unknown, fallback = '') {
  return typeof value === 'string' && value.trim() ? value : fallback;
}
function agentArray(value: unknown) {
  return Array.isArray(value) ? value : [];
}
function agentNumberValue(value: unknown, fallback = 0) {
  const numberValue = Number(value);
  return Number.isFinite(numberValue) ? numberValue : fallback;
}
function agentLocationPoint(value: unknown): { latitude: number; longitude: number } | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  const latitude = Number(record.latitude ?? record.lat ?? record.y);
  const longitude = Number(record.longitude ?? record.lng ?? record.lon ?? record.x);
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return null;
  return { latitude, longitude };
}
function agentRoutePointsFromRecord(raw: Record<string, unknown>) {
  const points = agentArray(raw.polyline_points ?? raw.polylinePoints);
  return points
    .map((point) => agentLocationPoint(point))
    .filter((point): point is { latitude: number; longitude: number } => Boolean(point));
}
function buildAgentRouteView(raw: Record<string, unknown> | null | undefined): AgentRouteView | null {
  if (!raw) return null;
  const route = raw.route && typeof raw.route === 'object' && !Array.isArray(raw.route) ? raw.route as Record<string, unknown> : raw;
  const selectedOption = route.selected_option && typeof route.selected_option === 'object' && !Array.isArray(route.selected_option)
    ? route.selected_option as Record<string, unknown>
    : route.selected_real_route && typeof route.selected_real_route === 'object' && !Array.isArray(route.selected_real_route)
      ? route.selected_real_route as Record<string, unknown>
      : null;
  const optionList = agentArray(route.real_route_options ?? route.route_options).filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object' && !Array.isArray(item));
  const fallbackSteps = agentArray(route.steps).filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object' && !Array.isArray(item));
  const selectedIndex = Number(selectedOption?.index ?? route.selected_option_index ?? optionList[0]?.index ?? 0) || 0;
  const options = optionList.map((option, index) => {
    const optionPoints = agentRoutePointsFromRecord(option);
    const steps = agentArray(option.steps).map((step) => {
      if (typeof step === 'string') return step;
      if (!step || typeof step !== 'object' || Array.isArray(step)) return '';
      const record = step as Record<string, unknown>;
      return `${agentString(record.road_name, '路线步骤')} ${agentNumberDisplay(record.distance, 'm')}`.trim();
    }).filter(Boolean);
    const polylinePoints = agentArray(option.polyline_points).length;
    return {
      index: Number(option.index ?? index) || index,
      mode: agentString(option.mode, agentString(route.selected_mode, agentString(route.mode, 'unknown'))),
      label: agentString(option.display_label, agentString(option.summary, `方案 ${index + 1}`)),
      summary: agentString(option.summary, agentString(route.tts_tips, '')),
      distance: agentNumberDisplay(option.distance_meters ?? route.distance_meters, 'm'),
      duration: agentNumberDisplay(option.duration_seconds ?? route.duration_seconds, 's'),
      deepLinkAppUrl: agentString(option.deeplink_app_url, agentString(route.deeplink_app_url, '')),
      source: agentString(option.source, ''),
      steps,
      polylineCount: polylinePoints,
      liveText: option.is_live === true ? '实时' : '离线',
      isSelected: Number(option.index ?? index) === selectedIndex,
    } satisfies AgentRouteOptionView;
  });
  const routeDistance = agentNumberDisplay(selectedOption?.distance_meters ?? route.distance_meters, 'm');
  const routeDuration = agentNumberDisplay(selectedOption?.duration_seconds ?? route.duration_seconds, 's');
  const summary = agentString(selectedOption?.summary, agentString(raw.summary, agentString(route.tts_tips, '')));
  const origin = agentString(raw.location, agentString(route.location, agentString(raw.origin, '')));
  const destination = agentString(raw.destination, agentString(route.destination, ''));
  const deepLinkAppUrl = agentString(selectedOption?.deeplink_app_url, agentString(route.deeplink_app_url, ''));
  const routePoints = agentRoutePointsFromRecord(selectedOption ?? route);
  if (!summary && !origin && !destination && !options.length && !fallbackSteps.length && !selectedOption && !routePoints.length) return null;
  return {
    summary,
    origin,
    destination,
    location: origin,
    mode: agentString(selectedOption?.mode, agentString(route.selected_mode, agentString(route.mode, 'unknown'))),
    selectedCandidateIndex: 0,
    selectedCandidateName: destination,
    candidates: [],
    distance: routeDistance,
    duration: routeDuration,
    alreadyArrived: route.already_arrived === true || raw.already_arrived === true,
    deepLinkAppUrl,
    options: options.length ? options : [{
      index: selectedIndex,
      mode: agentString(route.mode, 'unknown'),
      label: agentString(selectedOption?.display_label, '默认路线'),
      summary,
      distance: routeDistance,
      duration: routeDuration,
      deepLinkAppUrl,
      source: agentString(selectedOption?.source, ''),
      steps: fallbackSteps.map((step, index) => `${agentString(step.road_name, `步骤 ${index + 1}`)} ${agentNumberDisplay(step.distance, 'm')}`),
      polylineCount: 0,
      liveText: '默认',
      isSelected: true,
    }],
    routePoints,
    selectedOption: options.find((option) => option.isSelected) ?? null,
  };
}
function buildWebLocationContext(position: GeolocationPosition): WebLocationContext {
  const latitude = position.coords.latitude;
  const longitude = position.coords.longitude;
  return {
    location_name: '浏览器当前位置',
    latitude,
    longitude,
    location: {
      source: 'browser_geolocation',
      latitude,
      longitude,
      accuracy: position.coords.accuracy,
      altitude: position.coords.altitude,
      heading: position.coords.heading,
      speed: position.coords.speed,
      timestamp: position.timestamp,
    },
  };
}
function syncWebLocation(position: GeolocationPosition) {
  webLocationContext.value = buildWebLocationContext(position);
  webLocationStatus.value = `已定位：${position.coords.latitude.toFixed(5)}, ${position.coords.longitude.toFixed(5)}`;
}
function syncWebLocationError(error: GeolocationPositionError) {
  const message = error.code === error.PERMISSION_DENIED
    ? '定位已关闭，游客 Agent 仅使用默认上下文。'
    : error.code === error.POSITION_UNAVAILABLE
      ? '定位不可用，游客 Agent 仅使用默认上下文。'
      : '定位超时，游客 Agent 仅使用默认上下文。';
  webLocationContext.value = null;
  webLocationStatus.value = message;
}
function startWebLocationTracking() {
  if (!webLocationSupported.value || typeof navigator === 'undefined' || !navigator.geolocation) {
    webLocationStatus.value = '当前浏览器不支持定位。';
    return;
  }
  webLocationStatus.value = '正在获取浏览器定位...';
  navigator.geolocation.getCurrentPosition(syncWebLocation, syncWebLocationError, { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 });
  webLocationWatchId = navigator.geolocation.watchPosition(syncWebLocation, syncWebLocationError, { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 });
}
function stopWebLocationTracking() {
  if (webLocationWatchId !== null && typeof navigator !== 'undefined' && navigator.geolocation) {
    navigator.geolocation.clearWatch(webLocationWatchId);
    webLocationWatchId = null;
  }
}
function routePreviewPoints(route: AgentRouteView): RoutePreviewPoint[] {
  const points = route.routePoints.length ? route.routePoints : route.options.flatMap((option) => option.isSelected ? [] : []);
  if (!points.length) return [];
  const minLatitude = Math.min(...points.map((point) => point.latitude));
  const maxLatitude = Math.max(...points.map((point) => point.latitude));
  const minLongitude = Math.min(...points.map((point) => point.longitude));
  const maxLongitude = Math.max(...points.map((point) => point.longitude));
  const latitudeSpan = Math.max(maxLatitude - minLatitude, 0.0001);
  const longitudeSpan = Math.max(maxLongitude - minLongitude, 0.0001);
  return points.map((point, index) => ({
    x: ((point.longitude - minLongitude) / longitudeSpan) * 100,
    y: 100 - ((point.latitude - minLatitude) / latitudeSpan) * 100,
    label: index === 0 ? '起' : index === points.length - 1 ? '终' : `${index}`,
    kind: index === 0 ? 'origin' : index === points.length - 1 ? 'destination' : 'via',
  }));
}
function buildAgentFacilityView(raw: Record<string, unknown> | null | undefined): AgentFacilityView | null {
  if (!raw) return null;
  const items = agentArray(raw.top_candidates ?? raw.results).filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object' && !Array.isArray(item));
  const summary = agentString(raw.summary, '');
  const displayLabel = agentString(raw.display_label, '');
  const searchType = agentString(raw.search_type, '');
  const searchAnchor = agentString(raw.search_anchor, '');
  const selected = raw.selected && typeof raw.selected === 'object' && !Array.isArray(raw.selected) ? raw.selected as Record<string, unknown> : null;
  const selectedIndex = Number(raw.selected_index ?? selected?.index ?? items[0]?.index ?? 0) || 0;
  if (!summary && !displayLabel && !items.length) return null;
  return {
    summary,
    searchType,
    displayLabel,
    searchAnchor,
    selectedIndex,
    candidates: items.map((item, index) => ({
      index: Number(item.index ?? index) || index,
      name: agentString(item.name, `候选 ${index + 1}`),
      address: agentString(item.address, ''),
      summary: agentString(item.summary, ''),
      distance: agentNumberDisplay(item.distance_meters, 'm'),
      deepLinkAppUrl: agentString(item.deeplink_app_url, ''),
      source: agentString(item.source, ''),
    })),
  };
}
function statusTone(status: string): 'success' | 'warning' | 'info' | 'danger' {
  const normalized = status.toLowerCase();
  if (['ok', 'ready', 'active', 'available', 'configured'].some((word) => normalized.includes(word))) return 'success';
  if (['error', 'failed', 'unavailable', 'missing'].some((word) => normalized.includes(word))) return 'danger';
  if (['partial', 'degraded', 'disabled', 'unknown'].some((word) => normalized.includes(word))) return 'warning';
  return 'info';
}
function fillAvatarForm() {
  if (!adminData.value?.avatar) return;
  avatarForm.name = adminData.value.avatar.name; avatarForm.modelName = adminData.value.avatar.modelName; avatarForm.appearance = adminData.value.avatar.appearance; avatarForm.costume = adminData.value.avatar.costume || '系统默认';
  avatarForm.voice = adminData.value.avatar.voice; avatarForm.speakingSpeed = adminData.value.avatar.speakingSpeed; avatarForm.cultureTags = [...adminData.value.avatar.cultureTags]; avatarForm.ttsApiUrl = adminData.value.avatar.ttsApiUrl || ''; avatarForm.ttsApiKey = '';
}
function fillSettingsForm() {
  const source = adminData.value?.settings ?? defaultSettings;
  settingsForm.themeSkin = source.themeSkin; settingsForm.appearanceMode = source.appearanceMode; settingsForm.particleEnabled = source.particleEnabled; settingsForm.particleStarAverage = source.particleStarAverage ?? defaultSettings.particleStarAverage; settingsForm.compactMode = source.compactMode;
  settingsForm.chartRefreshSeconds = source.chartRefreshSeconds; settingsForm.apiTimeoutSeconds = source.apiTimeoutSeconds; settingsForm.crawlerRefreshMinutes = source.crawlerRefreshMinutes; settingsForm.crawlerAutoRefresh = source.crawlerAutoRefresh;
  settingsForm.avatarTestText = source.avatarTestText; settingsForm.qaSearchMode = source.qaSearchMode; Object.assign(settingsForm.passwordPolicy, source.passwordPolicy);
  Object.assign(settingsForm.runtimeConfig, source.runtimeConfig ?? defaultSettings.runtimeConfig); Object.assign(settingsForm.crawlerAuth, source.crawlerAuth ?? defaultSettings.crawlerAuth);
  avatarTestText.value = source.avatarTestText || defaultSettings.avatarTestText;
  duixStatus.value = avatar.value?.modelName ? `当前本地数字人模型：${avatar.value.modelName}` : '本地数字人已就绪，可使用浏览器语音回退。';
}
async function refreshDuixSessionIfNeeded() {
  return;
}
function openNewDocument() { editingDocumentId.value = null; resetKnowledgeForm(); documentDialogVisible.value = true; }
function editDocument(document: KnowledgeDocument) {
  editingDocumentId.value = document.id;
  knowledgeForm.title = document.title; knowledgeForm.category = document.category; knowledgeForm.source = document.source; knowledgeForm.attractionName = document.attractionName; knowledgeForm.attractionType = document.attractionType;
  knowledgeForm.city = document.city; knowledgeForm.district = document.district; knowledgeForm.summary = document.summary; knowledgeForm.content = document.content; knowledgeImportText.value = ''; documentDialogVisible.value = true;
}
function resetKnowledgeForm() { Object.assign(knowledgeForm, { title: '', category: '讲解词', source: '管理端补写', attractionName: '', attractionType: '', city: '', district: '', summary: '', content: '' }); knowledgeImportText.value = ''; }
function normalizeKnowledgeImportItem(parsed: unknown) {
  if (Array.isArray(parsed)) return parsed[0] as Record<string, unknown>;
  const record = parsed as Record<string, unknown>;
  if (Array.isArray(record.documents)) return record.documents[0] as Record<string, unknown>;
  if (Array.isArray(record.items)) return record.items[0] as Record<string, unknown>;
  if (Array.isArray(record.chunks)) return record.chunks[0] as Record<string, unknown>;
  return record;
}
function applyKnowledgeImportToForm() {
  if (!knowledgeImportText.value.trim()) return ElMessage.warning('请先粘贴知识 JSON');
  try {
    const item = normalizeKnowledgeImportItem(JSON.parse(knowledgeImportText.value));
    knowledgeForm.title = String(item.title ?? item.name ?? item.attraction_name ?? '未命名知识');
    knowledgeForm.content = String(item.content ?? item.text ?? item.answer ?? item.description ?? '');
    knowledgeForm.category = String(item.category ?? item.type ?? '景点资料'); knowledgeForm.source = String(item.source ?? item.source_excel ?? 'JSON 导入');
    knowledgeForm.attractionName = String(item.attractionName ?? item.attraction_name ?? item.name ?? ''); knowledgeForm.attractionType = String(item.attractionType ?? item.attraction_type ?? item.type ?? '');
    knowledgeForm.city = String(item.city ?? ''); knowledgeForm.district = String(item.district ?? ''); knowledgeForm.summary = String(item.summary ?? summarize(knowledgeForm.content));
    ElMessage.success('已读取 JSON 第一条内容，可继续编辑后保存');
  } catch (parseError) { ElMessage.error(parseError instanceof Error ? parseError.message : 'JSON 解析失败'); }
}
async function importKnowledgeJson() {
  if (!knowledgeImportText.value.trim()) return ElMessage.warning('请先粘贴知识 JSON');
  saving.value = true;
  try { const imported = await importKnowledge(JSON.parse(knowledgeImportText.value)); ElMessage.success(`已导入 ${imported.length} 条知识文档`); documentDialogVisible.value = false; resetKnowledgeForm(); await loadAdminData(); }
  catch (requestError) { ElMessage.error(requestError instanceof Error ? requestError.message : '导入知识 JSON 失败'); }
  finally { saving.value = false; }
}
async function saveDocument() {
  if (!knowledgeForm.title.trim() || !knowledgeForm.content.trim()) return ElMessage.warning('请填写知识文档标题和正文内容');
  saving.value = true;
  try {
    if (editingDocumentId.value) { await updateKnowledgeDocument(editingDocumentId.value, knowledgeForm); ElMessage.success('知识文档已更新'); }
    else { await createKnowledgeDocument(knowledgeForm); ElMessage.success('知识文档已创建'); }
    documentDialogVisible.value = false; resetKnowledgeForm(); await loadAdminData();
  } catch (requestError) { ElMessage.error(requestError instanceof Error ? requestError.message : '保存知识文档失败'); }
  finally { saving.value = false; }
}
async function removeDocument(document: KnowledgeDocument) {
  await ElMessageBox.confirm(`确认删除“${document.title}”？`, '删除知识文档', { type: 'warning' }); saving.value = true;
  try { await deleteKnowledgeDocument(document.id); ElMessage.success('知识文档已删除'); await loadAdminData(); }
  catch (requestError) { ElMessage.error(requestError instanceof Error ? requestError.message : '删除知识文档失败'); }
  finally { saving.value = false; }
}
async function handleKnowledgeSync() {
  saving.value = true;
  try { await syncKnowledge(false); ElMessage.success('已同步客户端数据到管理端本地知识库'); await loadAdminData(); }
  catch (requestError) { ElMessage.error(requestError instanceof Error ? requestError.message : '同步知识库失败'); }
  finally { saving.value = false; }
}
async function saveAvatar() {
  avatarForm.modelName = avatarForm.modelName || avatar.value?.modelName || settingsForm.runtimeConfig.duixModelName || 'Lily';
  avatarForm.voice = avatarForm.voice || 'Android TextToSpeech 中文女声';
  avatarForm.costume = avatarForm.costume || '系统默认';
  avatarForm.cultureTags = avatarForm.cultureTags.length ? avatarForm.cultureTags : ['DUIX', '景区讲解'];
  saving.value = true;
  try {
    const updated = await updateAvatarProfile(avatarForm);
    if (adminData.value) adminData.value.avatar = updated;
    settingsForm.runtimeConfig.duixModelName = updated.modelName;
    localAvatarFrame.value = 1;
    avatarPreviewVersion.value = Date.now();
    fillAvatarForm();
    ElMessage.success('数字人服务配置已保存');
  }
  catch (requestError) { ElMessage.error(requestError instanceof Error ? requestError.message : '保存数字人配置失败'); }
  finally { saving.value = false; }
}
async function switchAvatarModel(modelName: string) {
  if (!modelName || modelName === avatarForm.modelName) return;
  avatarForm.modelName = modelName;
  avatarForm.name = `${modelName} 本地数字人导游`;
  settingsForm.runtimeConfig.duixModelName = modelName;
  await saveAvatar();
  localAvatarFrame.value = 1;
  avatarPreviewVersion.value = Date.now();
  duixStatus.value = `已切换本地数字人模型：${modelName}，Android 端前台会自动同步。`;
}
function pushAvatarMessage(role: ChatRole, text: string) { avatarChat.value.push({ id: `${Date.now()}-${Math.random()}`, role, text, time: new Date().toLocaleTimeString('zh-CN', { hour12: false }) }); }
async function sendAvatarMessage() {
  const question = avatarInput.value.trim(); if (!question) return ElMessage.warning('请输入要测试的问题或讲解词');
  avatarInput.value = ''; await runAvatarInteraction(question);
}
async function runAvatarInteraction(question: string) {
  pushAvatarMessage('user', question);
  let answerResult: AvatarSpeechResult = { text: '' };
  try { answerResult = await askDuixOrLocal(question); }
  catch (requestError) { answerResult = { text: localKnowledgeAnswer(question) }; ElMessage.warning(requestError instanceof Error ? requestError.message : 'DUIX 会话不可用，已使用本地知识库测试'); }
  pushAvatarMessage('assistant', answerResult.text); if (!answerResult.spokenByDuix) await driveAvatarSpeech(answerResult.text, answerResult.audio); await nextTick();
}
async function runAvatarQuickTest(text: string, label: string) {
  avatarTesting.value = true;
  pushAvatarMessage('system', `${label}开始：正在检查数字人问答与语音输出链路。`);
  try { await runAvatarInteraction(text); duixStatus.value = '数字人互动检测完成，当前使用本地知识库与浏览器语音回退。'; }
  finally { avatarTesting.value = false; }
}
async function runAvatarHealthCheck() {
  await runAvatarQuickTest(avatarTestText.value || defaultSettings.avatarTestText, '一键检测');
}
async function askDuixOrLocal(question: string): Promise<AvatarSpeechResult> {
  duixStatus.value = '正在调用游客 Agent 生成数字人讲解文本...';
  try {
    const reply = await askTouristAgent(question, `avatar_web_${Date.now()}`);
    const text = reply.digitalHuman.voiceText || reply.answer || localKnowledgeAnswer(question);
    return { text, spokenByDuix: false, agentReply: reply };
  } catch (requestError) {
    ElMessage.warning(requestError instanceof Error ? requestError.message : '游客 Agent 暂不可用，已使用本地知识库测试。');
    return { text: localKnowledgeAnswer(question), spokenByDuix: false };
  }
}
function localKnowledgeAnswer(question: string) {
  const keyword = question.toLowerCase(); const matched = documents.value.find((doc) => `${doc.title} ${doc.attractionName} ${doc.summary} ${doc.content}`.toLowerCase().includes(keyword));
  if (matched) return `已从“${matched.title}”中找到相关内容：${matched.summary || summarize(matched.content)}`;
  return `${avatarTestText.value || settingsForm.avatarTestText} 当前未命中精确知识，我可以继续根据景区知识库为游客补充讲解。`;
}
async function driveAvatarSpeech(text: string, audio?: string) {
  void audio;
  duixStatus.value = 'Web 端使用本地帧预览，浏览器语音作为降级播放。';
  speakText(text);
}
function speakText(text: string) {
  if (!browserSpeechSupported) { duixStatus.value = '当前浏览器不支持语音播放，仅展示本地数字人画面。'; return; }
  startLocalAvatarPreview();
  window.speechSynthesis.cancel();
  localAvatarSpeaking.value = true;
  duixStatus.value = '浏览器语音降级播放中：声音可听，但无法保证真实口型同步。';
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = 'zh-CN';
  utterance.rate = avatarForm.speakingSpeed.includes('0.8') ? 0.85 : avatarForm.speakingSpeed.includes('1.2') ? 1.15 : 1;
  utterance.onend = () => { localAvatarSpeaking.value = false; stopLocalAvatarPreview(); duixStatus.value = '本地数字人已就绪，可继续输入问题。'; };
  utterance.onerror = () => { localAvatarSpeaking.value = false; stopLocalAvatarPreview(); duixStatus.value = '播放失败：浏览器语音未能完成播报。'; };
  window.speechSynthesis.speak(utterance);
}
function startLocalAvatarPreview() { if (duixSessionReady.value || localAvatarTimer !== null) return; const frameCount = Math.max(avatar.value?.asset.frameCount ?? 1, 1); localAvatarTimer = window.setInterval(() => { localAvatarFrame.value = localAvatarFrame.value >= frameCount ? 1 : localAvatarFrame.value + 1; }, 120); }
function stopLocalAvatarPreview() { if (localAvatarTimer === null) return; window.clearInterval(localAvatarTimer); localAvatarTimer = null; localAvatarFrame.value = 1; }
function stopAvatarText() { window.speechSynthesis?.cancel(); localAvatarSpeaking.value = false; stopLocalAvatarPreview(); duixStatus.value = '本地数字人播放已停止。'; }
function stopDuixSession() { window.speechSynthesis?.cancel(); localAvatarSpeaking.value = false; stopLocalAvatarPreview(); duixSessionReady.value = false; }
function startAvatarVoiceInput() {
  const SpeechRecognition = (window as unknown as { SpeechRecognition?: new () => SpeechRecognitionLike; webkitSpeechRecognition?: new () => SpeechRecognitionLike }).SpeechRecognition ?? (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognitionLike }).webkitSpeechRecognition;
  if (!SpeechRecognition) return ElMessage.warning('当前浏览器不支持语音输入，请手动输入问题。');
  const recognition = new SpeechRecognition();
  recognition.lang = 'zh-CN';
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  duixStatus.value = '正在聆听语音输入。';
  recognition.onresult = (event: SpeechRecognitionEventLike) => { avatarInput.value = event.results?.[0]?.[0]?.transcript ?? avatarInput.value; duixStatus.value = '已识别语音内容，可点击发送。'; };
  recognition.onerror = () => { duixStatus.value = '语音输入失败，请检查麦克风权限。'; };
  recognition.onend = () => { if (duixStatus.value.includes('聆听')) duixStatus.value = '本地数字人已就绪，可继续输入问题。'; };
  recognition.start();
}
async function initDuixSession() {
  duixSessionReady.value = true;
  const modelName = avatarForm.modelName || avatar.value?.modelName || 'Lily';
  duixStatus.value = `Web 端正在预览本地模型：${modelName}；Android 前台会自动同步。`;
  ElMessage.info('Web 端展示本地帧预览；真实 DUIX 渲染由 Android 加载本地模型。');
}

async function saveSettings() {
  saving.value = true;
  try { settingsForm.avatarTestText = avatarTestText.value || defaultSettings.avatarTestText; settingsForm.runtimeConfig.duixModelName = avatarForm.modelName || avatar.value?.modelName || settingsForm.runtimeConfig.duixModelName || 'Lily'; const settings = await updateSettings(settingsForm); if (adminData.value) adminData.value.settings = settings; ElMessage.success('系统设置已保存'); fillSettingsForm(); await refreshDuixSessionIfNeeded(); }
  catch (requestError) { ElMessage.error(requestError instanceof Error ? requestError.message : '保存设置失败'); }
  finally { saving.value = false; }
}
function submitPasswordChange() {
  if (!passwordForm.current || !passwordForm.next || passwordForm.next !== passwordForm.confirm) return ElMessage.warning('请检查当前密码、新密码和确认密码');
  if (passwordForm.next.length < settingsForm.passwordPolicy.minLength) return ElMessage.warning(`新密码至少 ${settingsForm.passwordPolicy.minLength} 位`);
  ElMessage.success('密码格式已校验；接入登录服务后将同步生效'); Object.assign(passwordForm, { current: '', next: '', confirm: '' });
}
function collectorPayload(): CrawlerJobPayload {
  const input = collectorInput.value.trim();
  if (collectorMode.value === 'ai') return { platform: 'all', keyword: input, sourceUrl: '', sourceMode: 'web' };
  if (collectorMode.value === 'link') return { platform: 'all', keyword: '', sourceUrl: input, sourceMode: 'direct' };
  return { platform: 'local', keyword: '', sourceUrl: '', sourceMode: 'local' };
}
async function generateTemporaryReviews() {
  if (collectorMode.value === 'ai' && !collectorInput.value.trim()) return ElMessage.warning('请输入景区名称后再检索。');
  if (collectorMode.value === 'link' && !collectorInput.value.trim()) return ElMessage.warning('请先填写公开评论链接。');
  saving.value = true;
  try {
    const response = await previewCrawlerComments(collectorPayload());
    temporaryReviews.value = response.comments;
    selectedTemporaryReviewIds.value = response.comments.map((comment) => comment.id);
    collectorResultNote.value = response.note || (response.comments.length ? '评价已生成，请选择需要加入右侧分析的卡片。' : '未生成可用评价。');
    if (response.comments.length) collectorView.value = 'cards';
    if (response.comments.length) ElMessage.success(`已生成 ${response.comments.length} 条临时评价卡片。`);
    else ElMessage.warning(collectorResultNote.value);
  } catch (requestError) {
    temporaryReviews.value = [];
    selectedTemporaryReviewIds.value = [];
    collectorResultNote.value = '';
    ElMessage.error(requestError instanceof Error ? requestError.message : '评价生成失败。');
  } finally {
    saving.value = false;
    await forceReloadReportChart();
  }
}
function clearTemporaryReviews() {
  temporaryReviews.value = [];
  selectedTemporaryReviewIds.value = [];
  collectorResultNote.value = '';
  collectorView.value = 'cloud';
}
function toggleTemporaryReview(comment: CrawlerComment, checked: boolean) {
  if (checked && !selectedTemporaryReviewIds.value.includes(comment.id)) selectedTemporaryReviewIds.value = [...selectedTemporaryReviewIds.value, comment.id];
  if (!checked) selectedTemporaryReviewIds.value = selectedTemporaryReviewIds.value.filter((id) => id !== comment.id);
}
async function addTemporaryReviewsToAnalysis() {
  if (selectedTemporaryReviews.value.length === 0) return ElMessage.warning('请先选择要添加的评价卡片。');
  saving.value = true;
  try {
    const imported = await importCrawlerComments({
      platform: collectorMode.value === 'visitor' ? '游客端评价' : 'all',
      attractionName: selectedTemporaryReviews.value[0]?.canonicalAttractionName || selectedTemporaryReviews.value[0]?.attractionName || '',
      comments: selectedTemporaryReviews.value.map((comment) => ({
        platform: comment.platform,
        attractionName: comment.attractionName,
        canonicalAttractionName: comment.canonicalAttractionName,
        author: comment.author,
        content: comment.content,
        publishedAt: comment.publishedAt,
        sourceUrl: comment.sourceUrl,
      })),
    });
    ElMessage.success(`已添加 ${imported.length} 条评价到右侧分析。`);
    clearTemporaryReviews();
    await reloadReportDataAndChart();
  } catch (requestError) {
    ElMessage.error(requestError instanceof Error ? requestError.message : '添加评价失败。');
  } finally {
    saving.value = false;
  }
}
function buildCollectorWordBubbles(comments: CrawlerComment[]): CollectorBubble[] {
  const counter = new Map<string, number>();
  const preferredWords = ['门票', '排队', '交通', '停车', '餐饮', '讲解', '服务', '卫生', '景色', '拍照', '夜游', '亲子', '路线', '拥挤', '舒适', '推荐', '方便', '漂亮', '公园', '山', '湖', '洞', '桥', '塔', '园区'];
  const stopWords = ['游客', '评价', '评论', '感觉', '不错', '真的', '非常', '比较', '景区', '公开来源', '公开检索摘要'];
  comments.forEach((comment) => {
    const attraction = comment.canonicalAttractionName || comment.attractionName;
    if (attraction && !stopWords.includes(attraction)) counter.set(attraction, (counter.get(attraction) ?? 0) + 4);
    preferredWords.forEach((word) => { if (comment.content.includes(word)) counter.set(word, (counter.get(word) ?? 0) + 1); });
    extractScenicTokens(`${comment.attractionName} ${comment.canonicalAttractionName} ${comment.content}`).forEach((word) => {
      if (!stopWords.includes(word)) counter.set(word, (counter.get(word) ?? 0) + 1);
    });
  });
  return Array.from(counter.entries()).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([label, count], index) => {
    const level = Math.min(4, Math.max(1, count + (index < 3 ? 1 : 0)));
    const radius = Math.max(42, Math.min(86, 34 + Math.sqrt(count) * 13 + (4 - Math.min(index, 4)) * 3));
    const column = index % 3;
    const row = Math.floor(index / 3);
    return { label, count, level, radius, x: 78 + column * 146 + (row % 2) * 22, y: 76 + row * 132, vx: (Math.random() - .5) * .28, vy: (Math.random() - .5) * .28, colorIndex: index % 5 };
  });
}
function extractScenicTokens(text: string) {
  const matches = text.match(/[\u4e00-\u9fa5]{2,8}(?:公园|景区|景点|山|湖|洞|桥|塔|园|寺|馆|江|河|峰|岩|寨|古镇|瀑布)/g) ?? [];
  return Array.from(new Set(matches.map((item) => item.trim()).filter(Boolean)));
}
function selectWordBubble(label: string) { selectedWordBubble.value = selectedWordBubble.value === label ? '' : label; }
function clearWordBubbleFilter() { selectedWordBubble.value = ''; }
function refreshWordBubbles() {
  collectorWordBubbles.value = buildCollectorWordBubbles(reportComments.value);
  if (!wordCloudMotionEnabled.value) arrangeStaticWordBubbles();
}
function arrangeStaticWordBubbles() {
  const wrap = wordCloudRef.value;
  const width = Math.max(280, wrap?.clientWidth || 560);
  let x = 0;
  let y = 0;
  let rowHeight = 0;
  collectorWordBubbles.value = collectorWordBubbles.value.map((bubble) => {
    const diameter = bubble.radius * 2;
    if (x + diameter > width && x > 0) { x = 0; y += rowHeight + 14; rowHeight = 0; }
    const next = { ...bubble, x: x + bubble.radius + 8, y: y + bubble.radius + 8, vx: 0, vy: 0 };
    x += diameter + 14;
    rowHeight = Math.max(rowHeight, diameter);
    return next;
  });
}
function handleWordCloudPointer(event: PointerEvent) {
  const rect = wordCloudRef.value?.getBoundingClientRect();
  if (!rect) return;
  wordCloudPointer = { x: event.clientX - rect.left, y: event.clientY - rect.top, active: true };
}
function clearWordCloudPointer() { wordCloudPointer = null; }
function startWordCloudPhysics() {
  stopWordCloudPhysics();
  wordCloudLastTime = performance.now();
  wordCloudFrame = requestAnimationFrame(stepWordCloudPhysics);
}
function stopWordCloudPhysics() {
  if (wordCloudFrame) cancelAnimationFrame(wordCloudFrame);
  wordCloudFrame = 0;
}
function stepWordCloudPhysics(now: number) {
  const wrap = wordCloudRef.value;
  if (!wrap || !wordCloudMotionEnabled.value) { stopWordCloudPhysics(); arrangeStaticWordBubbles(); return; }
  const dt = Math.min(32, now - wordCloudLastTime || 16) / 16.67;
  wordCloudLastTime = now;
  const width = Math.max(240, wrap.clientWidth);
  const height = Math.max(260, wrap.clientHeight);
  const next = collectorWordBubbles.value.map((bubble) => ({ ...bubble }));
  next.forEach((bubble, index) => {
    const pulse = Math.sin(now / 1100 + index) * .012;
    bubble.vx += pulse;
    bubble.vy += Math.cos(now / 1300 + index) * .01;
    if (wordCloudPointer) {
      const dx = bubble.x - wordCloudPointer.x;
      const dy = bubble.y - wordCloudPointer.y;
      const distance = Math.max(1, Math.hypot(dx, dy));
      const influence = bubble.radius + 92;
      if (distance < influence) {
        const force = (influence - distance) / influence * .62;
        bubble.vx += dx / distance * force;
        bubble.vy += dy / distance * force;
      }
    }
    bubble.x += bubble.vx * dt;
    bubble.y += bubble.vy * dt;
    bubble.vx *= .992;
    bubble.vy *= .992;
    const speed = Math.hypot(bubble.vx, bubble.vy);
    const maxSpeed = 2.2;
    if (speed > maxSpeed) { bubble.vx = bubble.vx / speed * maxSpeed; bubble.vy = bubble.vy / speed * maxSpeed; }
    if (bubble.x - bubble.radius < 8) { bubble.x = bubble.radius + 8; bubble.vx = Math.abs(bubble.vx) * .86; }
    if (bubble.x + bubble.radius > width - 8) { bubble.x = width - bubble.radius - 8; bubble.vx = -Math.abs(bubble.vx) * .86; }
    if (bubble.y - bubble.radius < 8) { bubble.y = bubble.radius + 8; bubble.vy = Math.abs(bubble.vy) * .86; }
    if (bubble.y + bubble.radius > height - 8) { bubble.y = height - bubble.radius - 8; bubble.vy = -Math.abs(bubble.vy) * .86; }
  });
  for (let i = 0; i < next.length; i += 1) {
    for (let j = i + 1; j < next.length; j += 1) {
      resolveBubbleCollision(next[i], next[j]);
    }
  }
  collectorWordBubbles.value = next;
  wordCloudFrame = requestAnimationFrame(stepWordCloudPhysics);
}
function resolveBubbleCollision(a: CollectorBubble, b: CollectorBubble) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const distance = Math.max(.01, Math.hypot(dx, dy));
  const minDistance = a.radius + b.radius + 6;
  if (distance >= minDistance) return;
  const nx = dx / distance;
  const ny = dy / distance;
  const overlap = (minDistance - distance) / 2;
  a.x -= nx * overlap;
  a.y -= ny * overlap;
  b.x += nx * overlap;
  b.y += ny * overlap;
  const relativeVelocity = (b.vx - a.vx) * nx + (b.vy - a.vy) * ny;
  if (relativeVelocity > 0) return;
  const impulse = -relativeVelocity * .92;
  a.vx -= impulse * nx;
  a.vy -= impulse * ny;
  b.vx += impulse * nx;
  b.vy += impulse * ny;
}
function renderCursorFollower() {
  cursorFollowerFrame = 0;
  const element = cursorFollowerRef.value;
  if (!element) return;
  element.style.transform = `translate3d(${cursorFollowerX}px, ${cursorFollowerY}px, 0) translate3d(-50%, -50%, 0) scale(${cursorFollowerVisible ? 1 : .72})`;
  element.classList.toggle('visible', cursorFollowerVisible);
}
function queueCursorFollowerRender() {
  if (cursorFollowerFrame) return;
  cursorFollowerFrame = requestAnimationFrame(renderCursorFollower);
}
function handleShellMouseMove(event: MouseEvent) {
  if (!settingsForm.particleEnabled || prefersReducedMotion.value) {
    cursorFollowerVisible = false;
    queueCursorFollowerRender();
    return;
  }
  cursorFollowerX = event.clientX;
  cursorFollowerY = event.clientY;
  cursorFollowerVisible = true;
  queueCursorFollowerRender();
}
function handleShellMouseLeave() {
  cursorFollowerVisible = false;
  queueCursorFollowerRender();
}
function handleShellClick(event: MouseEvent) {
  if (!settingsForm.particleEnabled) return;
  const target = event.target as HTMLElement | null;
  if (target?.closest('button,a,input,textarea,.el-select,.el-slider,.el-switch,.el-dialog')) return;
  burstClickParticles(event.clientX, event.clientY);
}
function burstClickParticles(x: number, y: number) {
  const average = Math.min(48, Math.max(4, Math.round(settingsForm.particleStarAverage || defaultSettings.particleStarAverage)));
  const count = Math.max(4, Math.round(average * (0.64 + Math.random() * 0.48)));
  const particles: ClickParticle[] = Array.from({ length: count }, (_, index) => {
    const angle = (Math.PI * 2 * index) / count + Math.random() * 0.7;
    const distance = 34 + Math.random() * 86;
    return { id: `${Date.now()}-${index}-${Math.random()}`, x, y, tx: Math.cos(angle) * distance, ty: Math.sin(angle) * distance, size: 5 + Math.random() * 8, delay: Math.random() * 120, duration: 1100 + Math.random() * 500, rotate: Math.random() * 240 };
  });
  clickParticles.value = [...clickParticles.value.slice(-80), ...particles];
  window.setTimeout(() => { const ids = new Set(particles.map((particle) => particle.id)); clickParticles.value = clickParticles.value.filter((particle) => !ids.has(particle.id)); }, 2200);
}
async function refreshReportChart() {
  await forceReloadReportChart();
}
async function reloadReportDataAndChart() {
  await loadAdminData();
  await forceReloadReportChart();
}
async function forceReloadReportChart(retry = 0) {
  await waitForChartFrame();
  if (reportChartRef.value && !isRenderableChart(reportChartRef.value) && retry < 4) {
    await new Promise<void>((resolve) => setTimeout(resolve, 120));
    return forceReloadReportChart(retry + 1);
  }
  if (reportChart.value) reportChart.value.resize();
  renderReportChart(retry);
  reportChart.value?.resize();
}
async function waitForChartFrame() {
  await nextTick();
  await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
  await new Promise<void>((resolve) => setTimeout(resolve, 80));
}
async function removeComment(comment: CrawlerComment) {
  await ElMessageBox.confirm(`确认删除“${comment.canonicalAttractionName || comment.attractionName || '未知景区'}”的这条评论？`, '删除评论', { type: 'warning' });
  saving.value = true;
  try {
    await deleteCrawlerComment(comment.id);
    ElMessage.success('评论已删除。');
    await reloadReportDataAndChart();
    if (selectedReportAttraction.value !== 'all' && !reportAttractionOptions.value.some((item) => item.value === selectedReportAttraction.value)) selectedReportAttraction.value = 'all';
  } catch (requestError) {
    ElMessage.error(requestError instanceof Error ? requestError.message : '评论操作失败。');
  } finally {
    saving.value = false;
  }
}
function openCommentDetail(comment: CrawlerComment) { selectedComment.value = comment; commentDialogVisible.value = true; }
function renderCharts() { renderOverviewChart(); renderReportChart(); renderDashboardChart(); }
function renderOverviewChart() {
  if (!overviewChartRef.value || !currentChartSeries.value || !isRenderableChart(overviewChartRef.value)) return; if (!overviewChart.value) overviewChart.value = echarts.init(overviewChartRef.value); const series = currentChartSeries.value; if (!hasPointData(series.points)) { overviewChart.value.clear(); return; } const points = normalizePoints(series.points);
  const preferredChart = series.preferredChart || 'line'; overviewChart.value.setOption({ tooltip: { trigger: 'axis', backgroundColor: 'rgba(8, 24, 20, .94)', borderColor: '#2a6b4e', textStyle: { color: '#ecfff6' } }, grid: { left: 42, right: 24, top: 30, bottom: 34 }, xAxis: { type: 'category', data: points.map((point) => point.label), axisLine: { lineStyle: { color: '#8fb6a1' } }, axisLabel: { color: '#6c7a7d' } }, yAxis: { type: 'value', axisLabel: { color: '#6c7a7d' }, splitLine: { lineStyle: { color: 'rgba(42, 107, 78, .12)' } } }, series: [{ name: `${series.label}（${series.unit || '次'}）`, type: preferredChart, data: points.map((point) => point.value), smooth: preferredChart === 'line', barWidth: 28, symbolSize: 10, lineStyle: { width: 4, color: '#2a6b4e' }, itemStyle: { color: preferredChart === 'bar' ? '#2a6b4e' : '#f5a65b' }, areaStyle: preferredChart === 'line' ? { color: 'rgba(42, 107, 78, .18)' } : undefined }] });
  overviewChart.value.off('click'); overviewChart.value.on('click', (params: unknown) => { const event = params as { name?: unknown; value?: unknown }; clickedChartPoint.value = { label: String(event.name ?? ''), value: Number(event.value ?? 0) }; });
}
function renderReportChart(retry = 0) {
  if (!reportChartRef.value || !report.value) return; if (!isRenderableChart(reportChartRef.value)) { if (retry < 4) window.setTimeout(() => forceReloadReportChart(retry + 1), 120); return; } if (!reportChart.value || reportChart.value.isDisposed?.()) reportChart.value = echarts.init(reportChartRef.value); if (!hasPointData(report.value.sentimentTrend)) { reportChart.value.clear(); reportChart.value.resize(); return; } const points = normalizePoints(report.value.sentimentTrend);
  reportChart.value.setOption({ tooltip: { trigger: 'axis', backgroundColor: 'rgba(8, 24, 20, .94)', borderColor: '#2a6b4e', textStyle: { color: '#ecfff6' } }, grid: { left: 36, right: 18, top: 22, bottom: 28 }, xAxis: { type: 'category', data: points.map((point) => point.label), axisLabel: { color: '#6c7a7d' } }, yAxis: { type: 'value', axisLabel: { color: '#6c7a7d' }, splitLine: { lineStyle: { color: 'rgba(42, 107, 78, .12)' } } }, series: [{ name: '情感趋势', type: 'line', smooth: true, data: points.map((point) => point.value), symbolSize: 8, lineStyle: { width: 4, color: '#2a6b4e' }, areaStyle: { color: 'rgba(42, 107, 78, .16)' } }] }, true);
}
function renderDashboardChart() {
  if (!dashboardChartRef.value || !dashboard.value || !isRenderableChart(dashboardChartRef.value)) return; if (!dashboardChart.value) dashboardChart.value = echarts.init(dashboardChartRef.value); if (!dashboardChartHasData.value) { dashboardChart.value.clear(); return; } const service = normalizePoints(dashboard.value.serviceTrend); const satisfaction = normalizePoints(dashboard.value.satisfactionTrend); const axisPoints = service.length ? service : satisfaction;
  dashboardChart.value.setOption({ tooltip: { trigger: 'axis', backgroundColor: 'rgba(3, 20, 16, .96)', borderColor: '#65d6a2', textStyle: { color: '#ecfff6' } }, legend: { top: 0, right: 0, textStyle: { color: '#dffcef' } }, grid: { left: 38, right: 18, top: 34, bottom: 28 }, xAxis: { type: 'category', data: axisPoints.map((point) => point.label), axisLabel: { color: '#b7d9ca' }, axisLine: { lineStyle: { color: 'rgba(183, 217, 202, .35)' } } }, yAxis: { type: 'value', axisLabel: { color: '#b7d9ca' }, splitLine: { lineStyle: { color: 'rgba(183, 217, 202, .14)' } } }, series: [{ name: '服务人次', type: 'bar', data: service.map((point) => point.value), barWidth: 20, itemStyle: { color: '#65d6a2' } }, { name: '满意度', type: 'line', smooth: true, data: satisfaction.map((point) => point.value), symbolSize: 8, lineStyle: { width: 3, color: '#f5a65b' } }] });
}
function resizeCharts() { overviewChart.value?.resize(); reportChart.value?.resize(); dashboardChart.value?.resize(); nextTick(() => { if (!wordCloudMotionEnabled.value) arrangeStaticWordBubbles(); }); }
function normalizePoints(points: ChartPoint[] | undefined) { return (points ?? []).map((point) => ({ label: point.label || '暂无', value: Number.isFinite(Number(point.value)) ? Number(point.value) : 0 })); }
function hasPointData(points: ChartPoint[] | undefined) { return (points ?? []).length > 0; }
function isRenderableChart(element: HTMLElement) { return element.clientWidth > 0 && element.clientHeight > 0; }
function numberFromDisplayValue(value: string) { return Number.parseFloat(value.replace(/[,%]/g, '')) || 0; }
function maxValue(points: ChartPoint[]) { return Math.max(...points.map((point) => Number(point.value) || 0), 1); }
function percentWidth(value: number, max: number) { return `${Math.max(5, Math.round((Number(value) / max) * 100))}%`; }
function formatNumber(value: number | string | undefined) { const numberValue = Number(value ?? 0); return Number.isFinite(numberValue) ? numberValue.toLocaleString('zh-CN') : String(value ?? '0'); }
function splitDateTime(value: string | undefined) { if (!value || value === '未同步') return { date: '未同步', time: '--:--:--' }; const normalized = value.replace('T', ' '); const [datePart, timePart = ''] = normalized.split(' '); return { date: datePart, time: timePart.slice(0, 8) || '--:--:--' }; }
function formatNow() { return new Date().toLocaleTimeString('zh-CN', { hour12: false }); }
function formatDateTime(value: string | undefined) { const pair = splitDateTime(value); return `${pair.date} ${pair.time}`; }
function commentSourceLabel(comment: CrawlerComment) { return comment.sourceUrl ? '来源链接' : `${comment.platform || '本地'} · 本地公开记录`; }
function summarize(text: string) { return text.replace(/\s+/g, ' ').slice(0, 140); }
function friendlyMetricDescription(label: string, fallback: string) { if (label.includes('服务')) return '来自游客服务记录与智能问答使用情况'; if (label.includes('注册')) return '来自游客账号与画像绑定情况'; if (label.includes('会话')) return '当前仍有效的游客对话与登录会话'; if (label.includes('满意')) return '来自游客评价与服务反馈评分'; return fallback.replace(/app\.db|sessions|reviews|users 表|SQLite/gi, '业务数据'); }
function sentimentText(sentiment: string) { return sentiment === 'positive' ? '正向' : sentiment === 'negative' ? '负向' : '中性'; }
function sentimentType(sentiment: string) { return sentiment === 'positive' ? 'success' : sentiment === 'negative' ? 'danger' : 'warning'; }
watch(selectedChartKey, () => nextTick(() => { renderOverviewChart(); overviewChart.value?.resize(); }));
watch(activePanel, (panel, previousPanel) => {
  if (previousPanel === 'avatar' && panel !== 'avatar') stopDuixSession();
  scheduleChartRender();
  if (panel === 'report') { forceReloadReportChart(); nextTick(() => { refreshWordBubbles(); if (wordCloudMotionEnabled.value) startWordCloudPhysics(); }); }
  if (panel === 'agent' && !agentStatus.value) loadAgentStatus();
});
watch(() => report.value?.sentimentTrend.map((point) => `${point.label}:${point.value}`).join('|') ?? '', () => { if (activePanel.value === 'report') refreshReportChart(); });
watch(() => reportComments.value.map((comment) => `${comment.id}:${comment.content}:${comment.canonicalAttractionName}`).join('|'), () => nextTick(refreshWordBubbles), { immediate: true });
watch(wordCloudMotionEnabled, (enabled) => nextTick(() => { if (enabled) startWordCloudPhysics(); else { stopWordCloudPhysics(); arrangeStaticWordBubbles(); } }), { immediate: true });
watch(() => settingsForm.particleEnabled, () => nextTick(resizeCharts));
onMounted(async () => {
  reducedMotionQuery = window.matchMedia?.('(prefers-reduced-motion: reduce)') ?? null;
  prefersReducedMotion.value = Boolean(reducedMotionQuery?.matches);
  reducedMotionQuery?.addEventListener?.('change', (event) => { prefersReducedMotion.value = event.matches; });
  startWebLocationTracking();
  await loadAdminData();
  await loadAgentStatus();
  window.addEventListener('resize', resizeCharts);
  refreshWordBubbles();
});
onBeforeUnmount(() => { window.removeEventListener('resize', resizeCharts); stopWebLocationTracking(); if (cursorFollowerFrame) cancelAnimationFrame(cursorFollowerFrame); stopWordCloudPhysics(); overviewChart.value?.dispose(); reportChart.value?.dispose(); dashboardChart.value?.dispose(); stopDuixSession(); });
</script>
<template>
  <div class="app-shell" :class="[appModeClass, appSkinClass, { compact: settingsForm.compactMode, 'sidebar-collapsed': sidebarCollapsed }]" @mousemove="handleShellMouseMove" @mouseleave="handleShellMouseLeave" @click="handleShellClick">
    <div v-if="settingsForm.particleEnabled" class="particle-field" aria-hidden="true"><span v-for="i in 28" :key="i" :style="{ '--i': i }"></span></div><div v-if="settingsForm.particleEnabled" ref="cursorFollowerRef" class="cursor-follower" aria-hidden="true"></div><div v-if="settingsForm.particleEnabled" class="click-particle-layer" aria-hidden="true"><span v-for="particle in clickParticles" :key="particle.id" class="click-particle" :style="{ left: `${particle.x}px`, top: `${particle.y}px`, '--tx': `${particle.tx}px`, '--ty': `${particle.ty}px`, '--size': `${particle.size}px`, '--delay': `${particle.delay}ms`, '--duration': `${particle.duration}ms`, '--rotate': `${particle.rotate}deg` }"></span></div>
    <aside class="sidebar">
      <div class="brand-panel"><div class="brand-logo">SS</div><div class="brand-copy"><strong>SightSage</strong><span>景区管理端</span></div><el-button circle class="sidebar-toggle" :icon="sidebarCollapsed ? ArrowRight : ArrowLeft" :title="sidebarCollapsed ? '展开导航' : '收起导航'" @click="sidebarCollapsed = !sidebarCollapsed" /></div>
      <nav class="nav-list" aria-label="管理端导航"><button v-for="item in navItems" :key="item.key" class="nav-item" :class="{ active: activePanel === item.key }" :title="item.label" type="button" @click="activePanel = item.key"><el-icon><component :is="item.icon" /></el-icon><span><strong>{{ item.label }}</strong><em>{{ item.description }}</em></span></button></nav>
    </aside>
    <main class="workspace">
      <header class="topbar">
        <div class="topbar-left"><el-button circle :icon="Menu" class="menu-button"  /><div><p class="eyebrow">SightSage 运营中心</p><h1>{{ currentMeta.title }}</h1><p>{{ currentMeta.description }}</p></div></div>
        <div class="topbar-actions"><el-input class="global-search" :prefix-icon="Search" placeholder="搜索景点、文档、游客问题" /><el-button :icon="RefreshRight" @click="loadAdminData">刷新</el-button><el-button type="primary" :icon="View" @click="activePanel = 'dashboard'">投屏预览</el-button></div>
      </header>
      <el-alert v-if="error" :title="error" type="error" show-icon class="state-alert" />
      <section v-if="loading" class="loading-panel"><div class="loading-orbit"></div><strong>正在加载管理端本地数据...</strong></section>
      <section v-else class="screen-stage">
        <article v-show="activePanel === 'overview'" class="screen screen-overview">
          <section class="metric-grid overview-metrics">
            <div v-for="metric in overview?.metrics" :key="metric.label" class="metric-card"><span :class="['metric-dot', metric.tone]"></span><p>{{ metric.label }}</p><strong>{{ metric.value }}</strong><em>{{ metric.delta }}</em><small>{{ friendlyMetricDescription(metric.label, metric.description) }}</small></div>
          </section>
          <section class="panel-card chart-dock">
            <div class="panel-head chart-head"><div><h3>服务趋势</h3><p>{{ currentChartSeries?.description || '暂无真实趋势数据时显示空态。' }}</p></div><div class="chart-controls"><el-select v-model="selectedChartKey" placeholder="选择图表内容"><el-option v-for="option in chartOptions" :key="option.value" :label="option.label" :value="option.value" /></el-select><span class="chart-kind-label">{{ currentChartSeries?.preferredChart === 'bar' ? '柱状图' : '折线图' }}</span></div></div>
            <div class="chart-body"><div ref="overviewChartRef" class="echart-panel"></div><div v-if="!currentChartHasData" class="chart-empty">暂无真实趋势数据</div></div><div class="chart-click-tip">点击点位查看：<strong>{{ clickedChartPoint ? `${clickedChartPoint.label} / ${clickedChartPoint.value}` : '暂未选择' }}</strong></div>
          </section>
        </article>
        <article v-show="activePanel === 'knowledge'" class="screen screen-knowledge">
          <section class="knowledge-summary-grid"><div class="stat-card"><span>知识片段</span><strong>{{ formatNumber(knowledgeSummary?.totalChunks) }}</strong><small>管理端本地库</small></div><div class="stat-card"><span>覆盖景点</span><strong>{{ formatNumber(knowledgeSummary?.attractions) }}</strong><small>按景点名称统计</small></div><div class="stat-card"><span>数据来源</span><strong>{{ formatNumber(knowledgeSummary?.dataSources) }}</strong><small>客户端导入 / 管理端补写</small></div><div class="stat-card sync-card"><span>最近同步</span><strong>{{ syncDateTime.date }}</strong><small>{{ syncDateTime.time }}</small></div></section>
          <section class="panel-card full-table-card"><div class="panel-head table-head"><div><h3>知识文档列表</h3><p>显示管理端本地库中的真实资料，可继续编辑维护。</p></div><div class="table-actions"><el-input v-model="knowledgeSearch" :prefix-icon="Search" placeholder="搜索标题、景点、正文" clearable /><el-select v-model="selectedKnowledgeCategory"><el-option v-for="category in knowledgeCategories" :key="category" :label="category" :value="category" /></el-select><el-button :loading="saving" @click="handleKnowledgeSync">同步数据</el-button><el-button type="primary" :icon="Plus" @click="openNewDocument">新建文档</el-button></div></div>
            <el-table :data="filteredDocuments" height="100%" class="knowledge-table"><el-table-column prop="title" label="标题" min-width="260" show-overflow-tooltip /><el-table-column prop="category" label="类型" width="120" /><el-table-column prop="attractionName" label="景点" min-width="180" show-overflow-tooltip /><el-table-column prop="source" label="来源" min-width="180" show-overflow-tooltip /><el-table-column label="状态" width="110"><template #default><el-tag type="success">已发布</el-tag></template></el-table-column><el-table-column label="更新时间" width="150"><template #default="scope">{{ splitDateTime(scope.row.updatedAt).date }}</template></el-table-column><el-table-column label="操作" width="170" fixed="right"><template #default="scope"><el-button link type="primary" :icon="EditPen" @click="editDocument(scope.row)">编辑</el-button><el-button link type="danger" :icon="Delete" @click="removeDocument(scope.row)">删除</el-button></template></el-table-column></el-table>
          </section>
        </article>
        <article v-show="activePanel === 'avatar'" class="screen screen-avatar">
          <section class="panel-card avatar-preview-card">
            <div class="panel-head">
              <div>
                <h3>本地数字人</h3>
                <p>Web 端展示共享模型的本地帧预览；Android 端负责真实 DUIX 渲染并同步同一个 modelName。</p>
              </div>
              <div class="avatar-head-actions">
                <el-tag :type="avatarModeTagType">{{ avatarModeLabel }}</el-tag>
                <el-tag v-if="localAvatarSpeaking" type="warning">播报中</el-tag>
                <el-button size="small" :loading="avatarTesting" @click="runAvatarHealthCheck">一键检测</el-button>
              </div>
            </div>
            <div class="avatar-stage-wrap">
              <div class="avatar-stage live-avatar-stage">
                <img :src="avatarFrameSrc" :alt="`本地数字人帧预览：${avatar?.modelName || 'Lily'}`" />
              </div>
              <div class="avatar-status-pill">
                <span :class="{ speaking: localAvatarSpeaking || duixStatus.includes('播报中') || duixStatus.includes('???') }"></span>{{ duixStatus }}
              </div>
            </div>
            <div class="avatar-chat-panel">
              <div class="avatar-test-actions">
                <el-button v-for="test in avatarQuickTests" :key="test.label" size="small" :loading="avatarTesting" @click="runAvatarQuickTest(test.text, test.label)">{{ test.label }}</el-button>
                <el-button size="small" @click="startAvatarVoiceInput">语音输入</el-button>
              </div>
              <div class="chat-list">
                <div v-for="message in avatarChat" :key="message.id" :class="['chat-bubble', message.role]">
                  <span>{{ message.role === 'user' ? '管理员' : message.role === 'assistant' ? '数字人' : '系统' }} - {{ message.time }}</span>
                  <p>{{ message.text }}</p>
                </div>
              </div>
              <div class="chat-input-row">
                <el-input v-model="avatarInput" placeholder="请输入游客问题或讲解词" @keyup.enter="sendAvatarMessage" />
                <el-button type="primary" :loading="saving || avatarTesting" @click="sendAvatarMessage">发送</el-button>
                <el-button @click="stopAvatarText">停止</el-button>
              </div>
            </div>
          </section>
          <section class="panel-card avatar-settings-card">
            <div class="panel-head">
              <div>
                <h3>形象模型</h3>
                <p>点击本地 DUIX 模型即可保存为共享形象，Web 预览和 Android 端会使用同一个 modelName。</p>
              </div>
              <el-button :loading="duixBooting" @click="initDuixSession">刷新状态</el-button>
            </div>
            <div class="avatar-config-body scroll-region">
              <el-alert :title="duixStatus" type="success" show-icon :closable="false" />
              <div class="local-avatar-guide">
                <strong>Android 资产目录</strong>
                <span>模型目录需放在 Android/app/src/main/assets/duix_models 下，文件夹名必须与 modelName 完全一致。</span>
              </div>
              <div class="model-strip">
                <button v-for="model in avatar?.models" :key="model.name" type="button" class="model-pill" :class="{ active: model.active }" :disabled="saving" @click="switchAvatarModel(model.name)">
                  <strong>{{ model.name }}</strong>
                  <span>{{ model.frameCount }} 帧 · {{ model.modelSizeMb }} MB</span>
                  <em>{{ model.active ? '当前使用' : '点击切换' }}</em>
                </button>
              </div>
              <div class="parameter-grid">
                <div v-for="item in avatar?.parameters" :key="item.key" class="parameter-item">
                  <span>{{ item.label }}</span>
                  <strong>{{ item.value }}</strong>
                  <small>{{ item.hint }}</small>
                </div>
              </div>
              <el-form label-position="top" class="settings-form">
                <div class="form-two">
                  <el-form-item label="数字人名称"><el-input v-model="avatarForm.name" /></el-form-item>
                  <el-form-item label="当前模型"><el-input v-model="avatarForm.modelName" disabled /></el-form-item>
                </div>
                <div class="form-two">
                  <el-form-item label="语速"><el-input v-model="avatarForm.speakingSpeed" /></el-form-item>
                  <el-form-item label="音色"><el-input v-model="avatarForm.voice" /></el-form-item>
                </div>
                <el-form-item label="形象描述"><el-input v-model="avatarForm.appearance" /></el-form-item>
                <div class="form-two">
                  <el-form-item label="TTS 接口地址"><el-input v-model="avatarForm.ttsApiUrl" placeholder="https://..." /></el-form-item>
                  <el-form-item label="TTS 密钥"><el-input v-model="avatarForm.ttsApiKey" type="password" show-password :placeholder="avatar?.ttsApiKeyConfigured ? '已配置，留空则沿用' : '可选配置'" /></el-form-item>
                </div>
              </el-form>
              <div class="form-actions align-right">
                <el-button @click="fillAvatarForm">重置表单</el-button>
                <el-button type="primary" :loading="saving" @click="saveAvatar">保存形象</el-button>
              </div>
            </div>
          </section>
        </article>
        <article v-show="activePanel === 'report'" class="screen screen-report">
          <section class="panel-card analysis-card"><div class="panel-head compact-head"><h3>游客情感分析</h3><el-tag :type="reportComments.length ? 'success' : 'info'">真实评论 · {{ reportComments.length }}</el-tag></div><div class="sentiment-insights"><div class="sentiment-stats"><div><strong>{{ report?.positivePercent ?? 0 }}%</strong><span>正向</span></div><div><strong>{{ report?.neutralPercent ?? 0 }}%</strong><span>中性</span></div><div><strong>{{ report?.negativePercent ?? 0 }}%</strong><span>负向</span></div></div><div class="topic-list"><div v-for="topic in reportFocusTopics" :key="topic.label" class="bar-row"><div><span>{{ topic.label }}</span><strong>{{ formatNumber(topic.value) }}</strong></div><i :style="{ width: percentWidth(topic.value, maxFocusTopic) }"></i></div><div v-if="reportFocusTopics.length === 0" class="empty-hint">暂无真实关注点数据</div></div></div><div class="chart-body"><div ref="reportChartRef" class="report-chart"></div><div v-if="!reportChartHasData" class="chart-empty">暂无真实情感趋势，请先采集或同步真实评论</div></div></section>
          <section class="panel-card collector-card">
            <div class="panel-head collector-head">
              <div>
                <h3>评论采集助手</h3>
                <p>先生成临时评价卡片，确认后再添加到右侧分析。</p>
              </div>
              <el-tag class="collector-tag">临时结果</el-tag>
            </div>
            <div class="collector-mode-tabs">
              <button v-for="mode in collectorModes" :key="mode.value" type="button" class="collector-mode-tab" :class="{ active: collectorMode === mode.value }" :disabled="saving" @click="collectorMode = mode.value; collectorInput = ''; clearTemporaryReviews()">
                <strong>{{ mode.label }}</strong>
                <span>{{ mode.description }}</span>
              </button>
            </div>
            <div class="collector-search-row">
              <el-input v-if="collectorMode !== 'visitor'" v-model="collectorInput" class="collector-input" :placeholder="currentCollectorMode.placeholder" clearable @keyup.enter="generateTemporaryReviews" />
              <div v-else class="collector-no-input"><span>系统将从游客端已发表且带旅游景区的评价中检索。</span></div>
              <el-button type="primary" class="solid-action-button" :loading="saving" :disabled="collectorSubmitDisabled" @click="generateTemporaryReviews">{{ currentCollectorMode.buttonText }}</el-button>
            </div>
            <div class="temporary-review-panel">
              <div class="temporary-review-head">
                <span class="temporary-review-note">{{ collectorView === 'cloud' ? (selectedWordBubble ? `正在筛选：${selectedWordBubble}` : '点击词语筛选右侧评论。') : (collectorResultNote || '检索卡片可添加到右侧分析。') }}</span>
                <div class="temporary-review-actions">
                  <el-segmented v-model="collectorView" :options="[{ label: '词云', value: 'cloud' }, { label: `检索卡片 ${temporaryReviews.length}`, value: 'cards' }]" />
                  <el-button v-if="collectorView === 'cloud' && selectedWordBubble" text @click="clearWordBubbleFilter">清除筛选</el-button>
                  <el-button v-if="collectorView === 'cards'" text @click="clearTemporaryReviews">清空结果</el-button>
                  <el-button v-if="collectorView === 'cards'" type="primary" class="solid-action-button" :loading="saving" :disabled="selectedTemporaryReviews.length === 0" @click="addTemporaryReviewsToAnalysis">添加选中评价（{{ selectedTemporaryReviews.length }}）</el-button>
                </div>
              </div>
              <div v-if="collectorView === 'cloud'" ref="wordCloudRef" class="word-bubble-cloud" :class="{ static: !wordCloudMotionEnabled }" @pointermove="handleWordCloudPointer" @pointerleave="clearWordCloudPointer">
                <button v-for="bubble in collectorWordBubbles" :key="bubble.label" type="button" class="word-bubble" :class="[`level-${bubble.level}`, `tone-${bubble.colorIndex}`, { active: selectedWordBubble === bubble.label }]" :style="{ width: `${bubble.radius * 2}px`, height: `${bubble.radius * 2}px`, transform: `translate3d(${bubble.x - bubble.radius}px, ${bubble.y - bubble.radius}px, 0)` }" @pointerenter="handleWordCloudPointer" @click="selectWordBubble(bubble.label)"><strong>{{ bubble.label }}</strong><em>{{ bubble.count }}</em></button>
                <span v-if="collectorWordBubbles.length === 0" class="empty-hint">暂无可统计的景区相关词，请先添加评论。</span>
              </div>
              <div v-if="collectorView === 'cards' && temporaryReviews.length" class="temporary-review-grid">
                <article v-for="comment in temporaryReviews" :key="comment.id" class="temporary-review-card" :class="{ selected: selectedTemporaryReviewIds.includes(comment.id) }">
                  <div class="temporary-card-top">
                    <el-checkbox :model-value="selectedTemporaryReviewIds.includes(comment.id)" @change="(checked: boolean | string | number) => toggleTemporaryReview(comment, Boolean(checked))">加入分析</el-checkbox>
                    <el-tag :type="sentimentType(comment.sentiment)">{{ sentimentText(comment.sentiment) }}</el-tag>
                  </div>
                  <strong>{{ comment.canonicalAttractionName || comment.attractionName || '未知景区' }}</strong>
                  <p>{{ comment.content }}</p>
                  <span class="temporary-review-meta">{{ comment.platform }} · {{ comment.author || '游客' }} · {{ splitDateTime(comment.publishedAt).date }}</span>
                  <div class="temporary-review-source">
                    <a v-if="comment.sourceUrl" :href="comment.sourceUrl" target="_blank" rel="noreferrer">来源链接</a>
                    <em v-else>暂无来源链接</em>
                  </div>
                </article>
              </div>
              <div v-else-if="collectorView === 'cards' && collectorResultNote" class="temporary-review-empty">{{ collectorResultNote }}</div>
            </div>
          </section>
          <section class="panel-card comments-card">
            <div class="panel-head comments-head">
              <div>
                <h3>评价与情感分析</h3>
                <p>景区别名会归并为唯一规范景区，不重复展示。</p>
              </div>
              <el-select v-model="selectedReportAttraction" class="comment-filter" placeholder="评论范围">
                <el-option label="全部评论" value="all" />
                <el-option v-for="option in reportAttractionOptions" :key="option.value" :label="`${option.label} · ${option.count}`" :value="option.value" />
              </el-select>
            </div>
            <div class="comment-list">
              <div v-for="comment in filteredReportComments" :key="comment.id" class="comment-card">
                <button type="button" class="comment-card-body" @click="openCommentDetail(comment)">
                  <div class="comment-card-top">
                    <div>
                      <strong>{{ comment.canonicalAttractionName || comment.attractionName || '未知景区' }}</strong>
                      <small v-if="comment.attractionName && comment.canonicalAttractionName && comment.attractionName !== comment.canonicalAttractionName">来源名称：{{ comment.attractionName }}</small>
                    </div>
                    <el-tag :type="sentimentType(comment.sentiment)">{{ sentimentText(comment.sentiment) }}</el-tag>
                  </div>
                  <p>{{ comment.content }}</p>
                  <div class="comment-meta">
                    <span>{{ comment.platform }}</span>
                    <span>@{{ comment.author || '游客' }}</span>
                    <span>{{ splitDateTime(comment.publishedAt).date }}</span>
                  </div>
                </button>
                <div class="comment-install-row">
                  <a v-if="comment.sourceUrl" class="comment-action-link" :href="comment.sourceUrl" target="_blank" rel="noreferrer" @click.stop>来源链接</a>
                  <em v-else class="comment-action-muted">{{ commentSourceLabel(comment) }}</em>
                  <el-button class="comment-delete" size="small" type="primary" :loading="saving" @click.stop="removeComment(comment)">删除</el-button>
                </div>
              </div>
              <div v-if="filteredReportComments.length === 0" class="empty-hint">暂无真实评论数据，请先导入或同步评论。</div>
            </div>
          </section>
        </article>
        <article v-show="activePanel === 'agent'" class="screen screen-agent">
          <section class="panel-card agent-status-card"><div class="panel-head"><div><h3>游客 Agent 状态</h3><p>兼容游客端 Agent 状态接口，不影响 App 功能。</p></div><el-button :loading="agentStatusLoading" @click="loadAgentStatus(true)">刷新状态</el-button></div><div class="agent-module-grid"><div v-for="item in agentModuleCards" :key="item.label" class="agent-module-card"><span>{{ item.label }}</span><strong>{{ item.model || item.status || '未配置' }}</strong><el-tag :type="statusTone(item.status)">{{ item.status || 'unknown' }}</el-tag><small>{{ item.detail || '等待服务返回详情' }}</small></div><div v-if="!agentModuleCards.length" class="empty-hint">暂未读取到 Agent 状态，请确认后端已启动。</div></div><div class="agent-tool-list"><strong>可用工具</strong><div><el-tag v-for="tool in agentAvailableTools" :key="agentToolName(tool)" type="success" effect="plain">{{ agentToolName(tool) }}</el-tag><span v-if="!agentAvailableTools.length" class="muted-text">暂无工具列表</span></div></div></section>
          <section class="panel-card agent-test-card">
            <div class="panel-head">
              <div>
                <h3>Web 测试台</h3>
                <p>使用隔离会话 {{ agentSessionId }}，展示回答、路线、设施、来源和数字人文本。</p>
              </div>
              <el-button @click="resetAgentSession">新会话</el-button>
            </div>
            <div class="agent-chat-list">
              <div v-for="message in agentChat" :key="message.id" :class="['agent-chat-bubble', message.role]">
                <span>{{ message.role === 'user' ? '管理员测试' : '游客 Agent' }} · {{ message.time }}</span>
                <p>{{ message.text }}</p>
                <div v-if="message.reply" class="agent-reply-meta">
                  <el-tag :type="statusTone(message.reply.status)">{{ message.reply.status }}</el-tag>
                  <em>意图：{{ message.reply.decision.intent || '未识别' }}</em>
                  <em>模式：{{ message.reply.assistantMode || message.reply.decision.searchMode || 'auto' }}</em>
                </div>
              </div>
              <div v-if="agentChat.length === 0" class="empty-hint">输入游客问题后，可验证与 App 相同的 Agent 回复链路。</div>
            </div>
            <div class="agent-input-row">
              <el-input v-model="agentInput" type="textarea" :rows="2" placeholder="请输入游客问题" @keyup.enter.ctrl="sendAgentTestMessage" />
              <el-button type="primary" class="solid-action-button" :loading="agentTesting" @click="sendAgentTestMessage">发送测试</el-button>
            </div>
          </section>
          <section class="panel-card agent-detail-card">
            <div class="panel-head compact-head">
              <h3>回答解析</h3>
              <el-tag :type="latestAgentReply ? 'success' : 'info'">{{ latestAgentReply ? '已返回' : '等待测试' }}</el-tag>
            </div>
            <div v-if="latestAgentReply" class="agent-detail-scroll">
              <div class="agent-detail-block">
                <span>数字人 voice_text</span>
                <p>{{ latestAgentReply.digitalHuman.voiceText || '未返回专用数字人文本，将使用 answer。' }}</p>
              </div>
              <div class="agent-detail-block">
                <span>路线规划</span>
                <template v-if="latestAgentRoute">
                  <p>{{ latestAgentRoute.summary || '已生成路线规划。' }}</p>
                  <div class="agent-route-meta">
                    <em>起点：{{ latestAgentRoute.origin || '未知' }}</em>
                    <em>终点：{{ latestAgentRoute.destination || '未知' }}</em>
                    <em>当前位置：{{ latestAgentRoute.location || '未知' }}</em>
                    <em>模式：{{ latestAgentRoute.mode || 'unknown' }}</em>
                    <em>距离：{{ latestAgentRoute.distance }}</em>
                    <em>时长：{{ latestAgentRoute.duration }}</em>
                  </div>
                  <a v-if="latestAgentRoute.deepLinkAppUrl" :href="latestAgentRoute.deepLinkAppUrl" target="_blank" rel="noreferrer">打开路线链接</a>
                  <div class="agent-route-candidate-list">
                    <div v-for="candidate in latestAgentRoute.candidates" :key="`${candidate.index}-${candidate.name}`" class="agent-route-candidate">
                      <div class="agent-route-candidate-head">
                        <strong>{{ candidate.name }}</strong>
                        <el-tag size="small" :type="candidate.index === latestAgentRoute.selectedCandidateIndex ? 'success' : 'info'">{{ candidate.index === latestAgentRoute.selectedCandidateIndex ? '选中' : '备选' }}</el-tag>
                      </div>
                      <div class="agent-route-meta compact">
                        <em>地址：{{ candidate.address || '未知' }}</em>
                        <em>距离：{{ candidate.distance }}</em>
                        <em>方案：{{ candidate.optionsCount }}</em>
                        <em>默认：{{ candidate.selectedOptionLabel || '未知' }}</em>
                      </div>
                    </div>
                  </div>
                  <div class="agent-route-option-list">
                    <div v-for="option in latestAgentRoute.options" :key="`${option.index}-${option.label}`" class="agent-route-option">
                      <div class="agent-route-option-head"><strong>{{ option.label }}</strong><el-tag size="small" :type="option.liveText === '实时' ? 'success' : 'info'">{{ option.liveText }}</el-tag></div>
                      <div class="agent-route-meta compact"><em>方式：{{ option.mode || 'unknown' }}</em><em>距离：{{ option.distance }}</em><em>时长：{{ option.duration }}</em><em>点位：{{ option.polylineCount }}</em></div>
                      <p v-if="option.summary">{{ option.summary }}</p>
                      <ul v-if="option.steps.length"><li v-for="(step, index) in option.steps" :key="index">{{ step }}</li></ul>
                      <a v-if="option.deepLinkAppUrl" :href="option.deepLinkAppUrl" target="_blank" rel="noreferrer">查看该方案</a>
                    </div>
                  </div>
                </template>
                <p v-else class="muted-text">暂无路线规划。</p>
              </div>
              <div class="agent-detail-block">
                <span>设施推荐</span>
                <template v-if="latestAgentFacility">
                  <p>{{ latestAgentFacility.summary || latestAgentFacility.displayLabel || '已返回设施推荐。' }}</p>
                  <div class="agent-route-meta">
                    <em>类型：{{ latestAgentFacility.searchType || 'unknown' }}</em>
                    <em>锚点：{{ latestAgentFacility.searchAnchor || '无' }}</em>
                    <em>选中项：{{ latestAgentFacility.selectedIndex }}</em>
                  </div>
                  <div class="agent-facility-list">
                    <div v-for="item in latestAgentFacility.candidates" :key="`${item.index}-${item.name}`" class="agent-facility-item">
                      <strong>{{ item.name }}</strong>
                      <span>{{ item.address || item.summary || '暂无详情' }}</span>
                      <small>距离：{{ item.distance }}<template v-if="item.source"> · 来源：{{ item.source }}</template></small>
                      <a v-if="item.deepLinkAppUrl" :href="item.deepLinkAppUrl" target="_blank" rel="noreferrer">打开设施链接</a>
                    </div>
                  </div>
                </template>
                <p v-else class="muted-text">暂无设施推荐。</p>
              </div>
              <div class="agent-detail-block">
                <span>来源</span>
                <p v-if="!latestAgentReply.sources.length">暂无来源</p>
                <ul v-else>
                  <li v-for="(source, index) in latestAgentReply.sources" :key="index">{{ source.source || source.attraction_name || JSON.stringify(source) }}</li>
                </ul>
              </div>
              <div class="agent-detail-block">
                <span>工具调用</span>
                <p v-if="!latestAgentReply.toolResults.length">暂无工具调用</p>
                <ul v-else>
                  <li v-for="tool in latestAgentReply.toolResults" :key="tool.tool"><strong>{{ tool.tool }}</strong> · {{ tool.ok ? '成功' : '失败' }} · {{ tool.message || '无消息' }}</li>
                </ul>
              </div>
              <div class="agent-detail-block">
                <span>建议追问</span>
                <p>{{ latestAgentReply.suggestions.join('、') || '暂无建议' }}</p>
              </div>
            </div>
            <div v-else class="empty-hint">测试一次游客问题后，这里会展示 Agent 结构化返回。</div>
          </section>
        </article>        <article v-show="activePanel === 'dashboard'" class="screen screen-dashboard"><section class="data-wall"><div class="wall-title"><div><p>DATA WALL</p><h2>SightSage 景区服务数据大屏</h2></div><span>{{ overview?.metrics[0]?.value ?? 0 }} 今日服务</span></div><div class="wall-grid"><div v-for="metric in dashboardMetrics" :key="metric.label" class="wall-card metric-wall"><span>{{ metric.label }}</span><strong>{{ metric.value }}</strong><p>{{ metric.delta }}</p></div><div v-if="dashboardMetrics.length === 0" class="wall-card metric-wall empty-wall"><span>核心指标</span><strong>暂无数据</strong><p>等待真实服务数据写入后显示。</p></div><div class="wall-card chart-wall"><span>服务与满意度趋势</span><div class="chart-body dark-chart"><div ref="dashboardChartRef" class="dashboard-chart"></div><div v-if="!dashboardChartHasData" class="chart-empty">暂无真实趋势数据</div></div></div><div class="wall-card hot-wall"><span>热门问答</span><div v-if="dashboardHotQuestions.length" class="hot-list"><div v-for="item in dashboardHotQuestions" :key="item.question"><strong>{{ item.question }}</strong><em>{{ item.count }}</em></div></div><div v-else class="wall-empty">暂无真实问答数据</div></div><div class="wall-card summary-wall"><span>本周摘要</span><p v-for="item in dashboardSummaries" :key="item">{{ item }}</p><div v-if="dashboardSummaries.length === 0" class="wall-empty">暂无足够真实数据形成摘要</div></div></div></section></article>
        <article v-show="activePanel === 'settings'" class="screen screen-settings">
          <section class="settings-layout">
            <div class="settings-left-stack">
              <div class="panel-card settings-card">
                <div class="panel-head compact-head"><h3>密码安全</h3><el-icon><Lock /></el-icon></div>
                <el-form label-position="top" class="settings-form">
                  <el-form-item label="当前密码"><el-input v-model="passwordForm.current" type="password" show-password /></el-form-item>
                  <el-form-item label="新密码"><el-input v-model="passwordForm.next" type="password" show-password /></el-form-item>
                  <el-form-item label="确认新密码"><el-input v-model="passwordForm.confirm" type="password" show-password /></el-form-item>
                  <el-button type="primary" @click="submitPasswordChange">校验密码</el-button>
                </el-form>
              </div>
              <div class="panel-card settings-card">
                <div class="panel-head compact-head"><h3>界面偏好</h3><el-icon><Connection /></el-icon></div>
                <el-form label-position="top" class="settings-form">
                  <el-form-item label="主题皮肤"><el-segmented v-model="settingsForm.themeSkin" :options="[{ label: '翠绿', value: 'emerald' }, { label: '科技', value: 'technology' }, { label: '人文', value: 'heritage' }]" /></el-form-item>
                  <el-form-item label="显示模式"><el-segmented v-model="settingsForm.appearanceMode" :options="[{ label: '系统', value: 'system' }, { label: '浅色', value: 'light' }, { label: '深色', value: 'dark' }]" /></el-form-item>
                  <el-form-item label="粒子背景"><el-switch v-model="settingsForm.particleEnabled" active-text="开启" inactive-text="关闭" /></el-form-item>
                  <el-form-item label="粒子平均数"><el-slider v-model="settingsForm.particleStarAverage" :min="4" :max="48" show-input /></el-form-item>
                  <el-form-item label="紧凑布局"><el-switch v-model="settingsForm.compactMode" active-text="开启" inactive-text="关闭" /></el-form-item>
                </el-form>
              </div>
            </div>
            <div class="panel-card settings-card parameter-card">
              <div class="panel-head compact-head">
                <div>
                  <h3>运行时配置</h3>
                  <p>字段对齐 Android/local.properties 中可共享的 API/ID 配置；保存后写入后端数据库，不直接修改本机文件。</p>
                </div>
                <el-icon><Setting /></el-icon>
              </div>
              <div class="settings-scroll scroll-region">
                <el-form label-position="top" class="settings-form settings-columns">
                  <el-form-item label="API BASE URL（后端地址）"><el-input v-model="settingsForm.runtimeConfig.apiBaseUrl" placeholder="http://..." /></el-form-item>
                  <el-form-item label="BAIDU MAP AK（地图密钥）"><el-input v-model="settingsForm.runtimeConfig.baiduMapAk" show-password /></el-form-item>
                  <el-form-item label="BAIDU MAP STYLE ID（地图样式）"><el-input v-model="settingsForm.runtimeConfig.baiduMapStyleId" /></el-form-item>
                  <el-form-item label="BAIDU AI MAP BASE URL（AI地图地址）"><el-input v-model="settingsForm.runtimeConfig.baiduAiMapBaseUrl" placeholder="https://api.map.baidu.com" /></el-form-item>
                  <el-form-item label="BAIDU AI MAP AUTH TOKEN（AI地图令牌）"><el-input v-model="settingsForm.runtimeConfig.baiduAiMapAuthToken" show-password /></el-form-item>
                  <el-form-item label="AGENT LLM BASE URL（大模型地址）"><el-input v-model="settingsForm.runtimeConfig.agentLlmBaseUrl" placeholder="https://api.deepseek.com" /></el-form-item>
                  <el-form-item label="AGENT LLM API KEY（大模型密钥）"><el-input v-model="settingsForm.runtimeConfig.agentLlmApiKey" show-password /></el-form-item>
                  <el-form-item label="AGENT LLM MODEL（模型名称）"><el-input v-model="settingsForm.runtimeConfig.agentLlmModel" /></el-form-item>
                  <el-form-item label="AGENT LLM WIRE API（接口类型）"><el-input v-model="settingsForm.runtimeConfig.agentLlmWireApi" /></el-form-item>
                  <el-form-item label="AGENT LLM REASONING EFFORT（推理强度）"><el-input v-model="settingsForm.runtimeConfig.agentLlmReasoningEffort" placeholder="可选" /></el-form-item>
                  <el-form-item label="DUIX MODEL NAME（数字人模型）">
                    <el-select v-model="settingsForm.runtimeConfig.duixModelName" @change="(value: string) => switchAvatarModel(value)">
                      <el-option v-for="model in avatar?.models" :key="model.name" :label="model.name" :value="model.name" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="图表刷新间隔（秒）"><el-slider v-model="settingsForm.chartRefreshSeconds" :min="5" :max="300" show-input /></el-form-item>
                  <el-form-item label="API 超时时间（秒）"><el-slider v-model="settingsForm.apiTimeoutSeconds" :min="5" :max="120" show-input /></el-form-item>
                  <el-form-item label="评论采集刷新间隔（分钟）"><el-slider v-model="settingsForm.crawlerRefreshMinutes" :min="10" :max="1440" show-input /></el-form-item>
                  <el-form-item label="自动刷新评论"><el-switch v-model="settingsForm.crawlerAutoRefresh" active-text="开启" inactive-text="关闭" /></el-form-item>
                  <el-form-item label="问答检索模式"><el-select v-model="settingsForm.qaSearchMode"><el-option label="自动：知识库 + 地图" value="auto" /><el-option label="只用知识库" value="knowledge" /><el-option label="只用地图工具" value="map" /></el-select></el-form-item>
                  <el-form-item label="数字人测试文本"><el-input v-model="avatarTestText" /></el-form-item>
                  <el-form-item label="采集 Cookie"><el-input v-model="settingsForm.crawlerAuth.cookie" type="textarea" :rows="2" show-password /></el-form-item>
                  <el-form-item label="采集 User-Agent"><el-input v-model="settingsForm.crawlerAuth.userAgent" /></el-form-item>
                  <el-form-item label="采集代理"><el-input v-model="settingsForm.crawlerAuth.proxy" placeholder="可选" /></el-form-item>
                  <el-form-item label="仅采集公开来源"><el-switch v-model="settingsForm.crawlerAuth.publicOnly" active-text="是" inactive-text="否" /></el-form-item>
                  <el-form-item label="密码最短长度"><el-input-number v-model="settingsForm.passwordPolicy.minLength" :min="6" :max="32" /></el-form-item>
                  <el-form-item label="最大尝试次数"><el-input-number v-model="settingsForm.passwordPolicy.maxAttempts" :min="3" :max="10" /></el-form-item>
                  <el-form-item label="锁定分钟数"><el-input-number v-model="settingsForm.passwordPolicy.lockMinutes" :min="1" :max="60" /></el-form-item>
                </el-form>
              </div>
              <div class="form-actions align-right">
                <el-button @click="fillSettingsForm">重置设置</el-button>
                <el-button type="primary" :loading="saving" @click="saveSettings">保存设置</el-button>
              </div>
            </div>
          </section>
        </article>
      </section>
    </main>
    <el-dialog v-model="documentDialogVisible" :title="editingDocumentId ? '编辑知识文档' : '新建知识文档'" width="880px" class="knowledge-dialog">
      <div class="knowledge-dialog-grid"><el-form label-position="top" class="editor-form" @submit.prevent="saveDocument"><div class="form-two"><el-form-item label="标题"><el-input v-model="knowledgeForm.title" /></el-form-item><el-form-item label="类型"><el-select v-model="knowledgeForm.category" allow-create filterable><el-option label="讲解词" value="讲解词" /><el-option label="文史资料" value="文史资料" /><el-option label="常见问题" value="常见问题" /><el-option label="景点资料" value="景点资料" /></el-select></el-form-item></div><div class="form-two"><el-form-item label="景点名称"><el-input v-model="knowledgeForm.attractionName" /></el-form-item><el-form-item label="景点类型"><el-input v-model="knowledgeForm.attractionType" /></el-form-item></div><div class="form-two"><el-form-item label="城市"><el-input v-model="knowledgeForm.city" /></el-form-item><el-form-item label="区域"><el-input v-model="knowledgeForm.district" /></el-form-item></div><el-form-item label="来源"><el-input v-model="knowledgeForm.source" /></el-form-item><el-form-item label="摘要"><el-input v-model="knowledgeForm.summary" type="textarea" :rows="3" /></el-form-item><el-form-item label="正文"><el-input v-model="knowledgeForm.content" type="textarea" :rows="7" /></el-form-item></el-form><div class="json-import-box"><h4>读取 JSON</h4><p>支持 scenic_index、documents 数组或普通文档对象。</p><el-input v-model="knowledgeImportText" type="textarea" :rows="14" placeholder='{"title":"...","content":"..."}' /><div class="form-actions"><el-button @click="applyKnowledgeImportToForm">填入表单</el-button><el-button @click="importKnowledgeJson">批量导入</el-button></div></div></div>
      <template #footer><el-button @click="documentDialogVisible = false">取消</el-button><el-button @click="resetKnowledgeForm">重置</el-button><el-button type="primary" :loading="saving" @click="saveDocument">保存文档</el-button></template>
    </el-dialog>
    <el-dialog v-model="commentDialogVisible" title="评论详情" width="620px" class="comment-dialog"><div v-if="selectedComment" class="comment-detail"><div class="detail-row"><span>景点</span><strong>{{ selectedComment.attractionName || '未知景点' }}</strong></div><div class="detail-row"><span>情感结果</span><el-tag :type="sentimentType(selectedComment.sentiment)">{{ sentimentText(selectedComment.sentiment) }} · {{ selectedComment.score.toFixed(2) }}</el-tag></div><div class="detail-row"><span>平台 / 作者</span><strong>{{ selectedComment.platform }} / {{ selectedComment.author || '游客' }}</strong></div><div class="detail-row"><span>发布时间</span><strong>{{ formatDateTime(selectedComment.publishedAt) }}</strong></div><div class="detail-row"><span>采集时间</span><strong>{{ formatDateTime(selectedComment.collectedAt) }}</strong></div><p class="comment-fulltext">{{ selectedComment.content }}</p><a v-if="selectedComment.sourceUrl" :href="selectedComment.sourceUrl" target="_blank" rel="noreferrer">打开评论来源链接</a><span v-else class="muted-text">暂无来源链接</span></div></el-dialog>
  </div>
</template>



















