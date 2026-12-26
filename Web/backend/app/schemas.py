from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PanelKey = Literal['overview', 'knowledge', 'avatar', 'report', 'dashboard', 'settings']
DocumentStatus = Literal['published', 'reviewing', 'draft', 'needs_update']
PriorityLevel = Literal['high', 'medium', 'low']
AvatarStatus = Literal['active', 'draft']
Tone = Literal['success', 'warning', 'info', 'danger']
ChartKind = Literal['line', 'bar']
CrawlerStatus = Literal['queued', 'running', 'completed', 'partial', 'auth_required', 'failed']
SentimentLabel = Literal['positive', 'neutral', 'negative']


class MetricCard(BaseModel):
    label: str
    value: str
    delta: str
    tone: Tone
    description: str


class ChartPoint(BaseModel):
    label: str
    value: float


class ChartSeries(BaseModel):
    key: str
    label: str
    description: str
    unit: str
    preferredChart: ChartKind
    points: list[ChartPoint]


class ServiceSuggestion(BaseModel):
    id: str
    title: str
    priority: PriorityLevel
    description: str


class OverviewAccountItem(BaseModel):
    label: str
    value: str
    hint: str


class OverviewStats(BaseModel):
    metrics: list[MetricCard]
    chartSeries: list[ChartSeries] = Field(default_factory=list)
    serviceTrend: list[ChartPoint]
    accountTrend: list[ChartPoint]
    userSegments: list[ChartPoint]
    serviceChannels: list[ChartPoint]
    accountSummary: list[OverviewAccountItem]
    notices: list[ServiceSuggestion]


class KnowledgeDocument(BaseModel):
    id: str
    title: str
    category: str
    version: str
    status: DocumentStatus
    source: str
    attractionName: str
    attractionType: str
    city: str
    district: str
    summary: str
    content: str
    updatedAt: str


class KnowledgeDocumentPayload(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1, max_length=180)
    attractionName: str = Field(default='', max_length=120)
    attractionType: str = Field(default='', max_length=120)
    city: str = Field(default='', max_length=80)
    district: str = Field(default='', max_length=80)
    summary: str = Field(min_length=1, max_length=800)
    content: str = Field(min_length=1, max_length=20000)


class KnowledgeSummary(BaseModel):
    totalChunks: int
    attractions: int
    dataSources: int
    lastUpdated: str
    categories: list[ChartPoint]
    topAttractions: list[ChartPoint]


class DigitalHumanAsset(BaseModel):
    name: str
    modelPath: str
    resourcePath: str
    previewFrame: str
    frameCount: int
    modelSizeMb: float
    statusText: str


class DigitalHumanModel(BaseModel):
    name: str
    frameCount: int
    modelSizeMb: float
    active: bool


class AvatarParameter(BaseModel):
    key: str
    label: str
    value: str
    hint: str


class AvatarProfile(BaseModel):
    id: str
    name: str
    modelName: str = ''
    appearance: str
    costume: str
    voice: str
    speakingSpeed: str
    cultureTags: list[str]
    ttsApiUrl: str = ''
    ttsApiKeyConfigured: bool = False
    status: AvatarStatus
    updatedAt: str
    asset: DigitalHumanAsset
    parameters: list[AvatarParameter]
    models: list[DigitalHumanModel] = Field(default_factory=list)


class AvatarProfilePayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    modelName: str = Field(default='', max_length=120)
    appearance: str = Field(min_length=1, max_length=120)
    costume: str = Field(min_length=1, max_length=120)
    voice: str = Field(min_length=1, max_length=120)
    speakingSpeed: str = Field(min_length=1, max_length=120)
    cultureTags: list[str] = Field(default_factory=list)
    ttsApiUrl: str = Field(default='', max_length=1000)
    ttsApiKey: str = Field(default='', max_length=2000)


class SentimentPoint(BaseModel):
    label: str
    value: float


class CrawlerJob(BaseModel):
    id: str
    platform: str
    keyword: str
    status: CrawlerStatus
    commentCount: int
    sourceUrl: str = ''
    createdAt: str
    updatedAt: str
    note: str


class CrawlerJobPayload(BaseModel):
    platform: str = Field(default='all', min_length=1, max_length=40)
    keyword: str = Field(default='', max_length=120)
    sourceUrl: str = Field(default='', max_length=1000)
    sourceMode: Literal['web', 'direct', 'local'] = 'web'


class CrawlerComment(BaseModel):
    id: str
    jobId: str = ''
    platform: str
    attractionName: str
    canonicalAttractionName: str = ''
    author: str
    content: str
    sentiment: SentimentLabel
    score: float
    publishedAt: str
    sourceUrl: str
    collectedAt: str = ''


class CrawlerImportPayload(BaseModel):
    platform: str = Field(default='all', min_length=1, max_length=40)
    attractionName: str = Field(default='', max_length=120)
    comments: list[dict] = Field(default_factory=list)


class CrawlerPreviewPayload(BaseModel):
    platform: str = Field(default='all', min_length=1, max_length=40)
    keyword: str = Field(default='', max_length=120)
    sourceUrl: str = Field(default='', max_length=1000)
    sourceMode: Literal['web', 'direct', 'local'] = 'web'


class CrawlerPreviewResponse(BaseModel):
    status: CrawlerStatus
    note: str
    comments: list[CrawlerComment] = Field(default_factory=list)


class AttractionOption(BaseModel):
    label: str
    value: str
    count: int
    aliases: list[str] = Field(default_factory=list)


class VisitorReport(BaseModel):
    period: str
    positivePercent: int
    neutralPercent: int
    negativePercent: int
    sentimentTrend: list[SentimentPoint]
    focusTopics: list[SentimentPoint]
    suggestions: list[ServiceSuggestion]
    crawlerKeywords: list[str] = Field(default_factory=list)
    crawlerJobs: list[CrawlerJob] = Field(default_factory=list)
    crawlerComments: list[CrawlerComment] = Field(default_factory=list)
    attractionOptions: list[AttractionOption] = Field(default_factory=list)


class HotQuestion(BaseModel):
    question: str
    count: int
    category: str
    suggestion: str


class DashboardSummary(BaseModel):
    serviceTrend: list[SentimentPoint]
    hotQuestions: list[HotQuestion]
    satisfactionTrend: list[SentimentPoint]
    weeklySummary: list[str]


class PasswordPolicySettings(BaseModel):
    minLength: int = Field(ge=6, le=32)
    maxAttempts: int = Field(ge=3, le=10)
    lockMinutes: int = Field(ge=1, le=60)
    iterations: int = Field(ge=10000, le=300000)


class CrawlerAuthSettings(BaseModel):
    cookie: str = Field(default='', max_length=4000)
    userAgent: str = Field(default='', max_length=1000)
    proxy: str = Field(default='', max_length=1000)
    publicOnly: bool = True


class RuntimeConfigSettings(BaseModel):
    apiBaseUrl: str = Field(default='', max_length=1000)
    baiduMapAk: str = Field(default='', max_length=200)
    baiduMapStyleId: str = Field(default='', max_length=200)
    baiduAiMapBaseUrl: str = Field(default='', max_length=1000)
    baiduAiMapAuthToken: str = Field(default='', max_length=2000)
    agentLlmApiKey: str = Field(default='', max_length=2000)
    agentLlmBaseUrl: str = Field(default='', max_length=1000)
    agentLlmModel: str = Field(default='', max_length=120)
    agentLlmWireApi: str = Field(default='', max_length=120)
    agentLlmReasoningEffort: str = Field(default='', max_length=80)
    duixModelName: str = Field(default='Lily', max_length=120)


class AdminSettings(BaseModel):
    themeSkin: Literal['emerald', 'technology', 'heritage']
    appearanceMode: Literal['light', 'dark', 'system']
    particleEnabled: bool
    particleStarAverage: int = Field(default=18, ge=4, le=48)
    compactMode: bool
    chartRefreshSeconds: int = Field(ge=5, le=300)
    apiTimeoutSeconds: int = Field(ge=5, le=120)
    crawlerRefreshMinutes: int = Field(default=60, ge=10, le=1440)
    crawlerAutoRefresh: bool = False
    avatarTestText: str = Field(default='欢迎来到 SightSage 智慧景区，我是您的导览助手。', max_length=240)
    qaSearchMode: Literal['auto', 'knowledge', 'map']
    passwordPolicy: PasswordPolicySettings
    runtimeConfig: RuntimeConfigSettings = Field(default_factory=RuntimeConfigSettings)
    crawlerAuth: CrawlerAuthSettings = Field(default_factory=CrawlerAuthSettings)


class AdminDataResponse(BaseModel):
    overview: OverviewStats
    knowledge: list[KnowledgeDocument]
    knowledgeSummary: KnowledgeSummary
    avatar: AvatarProfile
    report: VisitorReport
    dashboard: DashboardSummary
    settings: AdminSettings
