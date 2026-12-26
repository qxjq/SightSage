export type PanelKey = 'overview' | 'knowledge' | 'avatar' | 'report' | 'agent' | 'dashboard' | 'settings';
export type Tone = 'success' | 'warning' | 'info' | 'danger';
export type DocumentStatus = 'published' | 'reviewing' | 'draft' | 'needs_update';
export type ChartKind = 'line' | 'bar';
export type SentimentLabel = 'positive' | 'neutral' | 'negative';

export interface MetricCard {
  label: string;
  value: string;
  delta: string;
  tone: Tone;
  description: string;
}

export interface ChartPoint {
  label: string;
  value: number;
}

export interface ChartSeries {
  key: string;
  label: string;
  description: string;
  unit: string;
  preferredChart: ChartKind;
  points: ChartPoint[];
}

export interface OverviewStats {
  metrics: MetricCard[];
  chartSeries: ChartSeries[];
  serviceTrend: ChartPoint[];
  accountTrend: ChartPoint[];
  userSegments: ChartPoint[];
  serviceChannels: ChartPoint[];
  accountSummary: Array<{ label: string; value: string; hint: string }>;
  notices: ServiceSuggestion[];
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  category: string;
  version: string;
  status: DocumentStatus;
  source: string;
  attractionName: string;
  attractionType: string;
  city: string;
  district: string;
  updatedAt: string;
  summary: string;
  content: string;
}

export interface KnowledgeDocumentPayload {
  title: string;
  category: string;
  source: string;
  attractionName: string;
  attractionType: string;
  city: string;
  district: string;
  summary: string;
  content: string;
}

export interface KnowledgeSummary {
  totalChunks: number;
  attractions: number;
  dataSources: number;
  lastUpdated: string;
  categories: ChartPoint[];
  topAttractions: ChartPoint[];
}

export interface DigitalHumanAsset {
  name: string;
  modelPath: string;
  resourcePath: string;
  previewFrame: string;
  frameCount: number;
  modelSizeMb: number;
  statusText: string;
}

export interface DigitalHumanModel {
  name: string;
  frameCount: number;
  modelSizeMb: number;
  active: boolean;
}

export interface AvatarProfile {
  id: string;
  name: string;
  modelName: string;
  appearance: string;
  costume: string;
  voice: string;
  speakingSpeed: string;
  cultureTags: string[];
  ttsApiUrl: string;
  ttsApiKeyConfigured: boolean;
  status: 'active' | 'draft';
  updatedAt: string;
  asset: DigitalHumanAsset;
  parameters: Array<{ key: string; label: string; value: string; hint: string }>;
  models: DigitalHumanModel[];
}

export interface AvatarProfilePayload {
  name: string;
  modelName: string;
  appearance: string;
  costume: string;
  voice: string;
  speakingSpeed: string;
  cultureTags: string[];
  ttsApiUrl: string;
  ttsApiKey: string;
}

export interface SentimentPoint {
  label: string;
  value: number;
}

export interface HotQuestion {
  question: string;
  count: number;
  category: string;
  suggestion: string;
}

export interface ServiceSuggestion {
  id: string;
  title: string;
  priority: 'high' | 'medium' | 'low';
  description: string;
}

export interface CrawlerJob {
  id: string;
  platform: string;
  keyword: string;
  status: 'queued' | 'running' | 'completed' | 'partial' | 'auth_required' | 'failed';
  commentCount: number;
  sourceUrl: string;
  createdAt: string;
  updatedAt: string;
  note: string;
}

export interface CrawlerJobPayload {
  platform: string;
  keyword: string;
  sourceUrl?: string;
  sourceMode?: 'web' | 'direct' | 'local';
}

export interface CrawlerComment {
  id: string;
  jobId: string;
  platform: string;
  attractionName: string;
  canonicalAttractionName: string;
  author: string;
  content: string;
  sentiment: SentimentLabel;
  score: number;
  publishedAt: string;
  sourceUrl: string;
  collectedAt: string;
}

export interface CrawlerImportPayload {
  platform: string;
  attractionName: string;
  comments: Array<Record<string, unknown>>;
}

export interface CrawlerPreviewResponse {
  status: CrawlerJob['status'];
  note: string;
  comments: CrawlerComment[];
}

export interface AttractionOption {
  label: string;
  value: string;
  count: number;
  aliases: string[];
}

export interface VisitorReport {
  period: string;
  positivePercent: number;
  neutralPercent: number;
  negativePercent: number;
  sentimentTrend: SentimentPoint[];
  focusTopics: SentimentPoint[];
  suggestions: ServiceSuggestion[];
  crawlerKeywords: string[];
  crawlerJobs: CrawlerJob[];
  crawlerComments: CrawlerComment[];
  attractionOptions: AttractionOption[];
}

export interface DashboardSummary {
  serviceTrend: SentimentPoint[];
  hotQuestions: HotQuestion[];
  satisfactionTrend: SentimentPoint[];
  weeklySummary: string[];
}

export interface AgentChatRequestPayload {
  session_id: string;
  text: string;
  tourist_id?: string;
  voice_transcript?: string;
  image_urls?: string[];
  user_emotion?: string;
  search_mode: 'auto' | 'web_search' | 'web_first';
  location_name?: string;
  latitude?: number;
  longitude?: number;
  location?: Record<string, unknown>;
}

export interface AgentDigitalHuman {
  enabled: boolean;
  status: string;
  voiceText: string;
  expression: string;
  gesture: string;
  voiceStyle: string;
  lipSyncPayload?: Record<string, unknown> | null;
  avatarActionPayload?: Record<string, unknown> | null;
}

export interface AgentDecision {
  intent: string;
  tools: string[];
  resolvedTools: string[];
  fallbackTools: string[];
  searchMode: string;
  decisionSource: string;
  notes: string;
}

export interface AgentToolResult {
  tool: string;
  ok: boolean;
  message: string;
  data: Record<string, unknown>;
  sources: Array<Record<string, unknown>>;
}

export interface AgentChatResponse {
  status: string;
  sessionId: string;
  answer: string;
  sources: Array<Record<string, unknown>>;
  locationStatus: Record<string, unknown>;
  facilityPlan?: Record<string, unknown> | null;
  routePlan?: Record<string, unknown> | null;
  weather?: Record<string, unknown> | null;
  decision: AgentDecision;
  queryAnalysis?: Record<string, unknown> | null;
  toolResults: AgentToolResult[];
  assistantMode: string;
  suggestions: string[];
  digitalHuman: AgentDigitalHuman;
}

export interface AgentStatusResponse {
  llmStatus: string;
  llmModel: string;
  answerLlmStatus: string;
  answerLlmModel: string;
  brainStatus: string;
  brainModel: string;
  baiduMcpStatus: string;
  baiduAiMapStatus: string;
  baiduPlaceStatus: string;
  llm: Record<string, unknown>;
  decisionBrain: Record<string, unknown>;
  baiduMcp: Record<string, unknown>;
  baiduAiMap: Record<string, unknown>;
  baiduPlace: Record<string, unknown>;
  availableTools: Array<Record<string, unknown>>;
  coreModules: Record<string, unknown>;
  answerLlm: Record<string, unknown>;
}
export interface AdminSettings {
  themeSkin: 'emerald' | 'technology' | 'heritage';
  appearanceMode: 'light' | 'dark' | 'system';
  particleEnabled: boolean;
  particleStarAverage: number;
  compactMode: boolean;
  chartRefreshSeconds: number;
  apiTimeoutSeconds: number;
  crawlerRefreshMinutes: number;
  crawlerAutoRefresh: boolean;
  avatarTestText: string;
  qaSearchMode: 'auto' | 'knowledge' | 'map';
  passwordPolicy: {
    minLength: number;
    maxAttempts: number;
    lockMinutes: number;
    iterations: number;
  };
  runtimeConfig: {
    apiBaseUrl: string;
    baiduMapAk: string;
    baiduMapStyleId: string;
    baiduAiMapBaseUrl: string;
    baiduAiMapAuthToken: string;
    agentLlmApiKey: string;
    agentLlmBaseUrl: string;
    agentLlmModel: string;
    agentLlmWireApi: string;
    agentLlmReasoningEffort: string;
    duixModelName: string;
  };
  crawlerAuth: {
    cookie: string;
    userAgent: string;
    proxy: string;
    publicOnly: boolean;
  };
}

export interface AdminData {
  overview: OverviewStats;
  knowledge: KnowledgeDocument[];
  knowledgeSummary: KnowledgeSummary;
  avatar: AvatarProfile;
  report: VisitorReport;
  dashboard: DashboardSummary;
  settings: AdminSettings;
}


