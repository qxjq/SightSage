from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=8, max_length=64)


class LoginRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=1, max_length=64)


class ChangePasswordRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=20)
    current_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=64)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    tourist_profile_id: str | None = None


class AuthSessionResponse(BaseModel):
    token: str
    expires_at: str


class AuthResponse(BaseModel):
    message: str
    user: UserResponse
    session: AuthSessionResponse | None = None


class ReviewCreateRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=20)
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=1000)
    rating: int = Field(ge=1, le=5)


class ReviewDeleteRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=20)


class ReviewLikeRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=20)


class ReviewResponse(BaseModel):
    id: int
    user_name: str
    user_phone: str
    title: str
    content: str
    rating: int
    likes_count: int
    created_at: str
    image_urls: list[str] = []
    video_urls: list[str] = []


class ReviewListResponse(BaseModel):
    items: list[ReviewResponse]


class AgentChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=2000)
    tourist_id: str | None = Field(default=None, max_length=128)
    voice_transcript: str | None = Field(default=None, max_length=4000)
    image_urls: list[str] = Field(default_factory=list)
    user_emotion: str | None = Field(default=None, max_length=64)
    search_mode: str = Field(default="auto", pattern="^(auto|web_search|web_first)$")
    location_name: str | None = Field(default=None, max_length=255)
    latitude: float | None = None
    longitude: float | None = None
    location: dict | None = None


class AgentRouteStepResponse(BaseModel):
    road_name: str = ""
    distance: int = 0


class AgentRoutePayloadResponse(BaseModel):
    request: str | None = None
    location: str | None = None
    route: dict = Field(default_factory=dict)
    location_status: dict = Field(default_factory=dict)
    summary: str | None = None
    results: list[dict] = Field(default_factory=list)


class AgentWeatherPayloadResponse(BaseModel):
    summary: str | None = None
    display_name: str | None = None
    weather_text: str | None = None
    temperature_c: float | None = None
    wind_speed_kmh: float | None = None
    advice: str | None = None
    location: str | None = None


class AgentSourceResponse(BaseModel):
    source: str | None = None
    attraction_name: str | None = None
    attraction_type: str | None = None
    chunk_id: str | None = None
    score: float | None = None
    type: str | None = None


class AgentDigitalHumanResponse(BaseModel):
    enabled: bool = False
    status: str = "reserved"
    voice_text: str = ""
    expression: str = "friendly"
    gesture: str = "guide"
    voice_style: str = "warm"
    lip_sync_payload: dict | None = None
    avatar_action_payload: dict | None = None


class AgentDecisionResponse(BaseModel):
    intent: str = ""
    tools: list[str] = Field(default_factory=list)
    resolved_tools: list[str] = Field(default_factory=list)
    fallback_tools: list[str] = Field(default_factory=list)
    search_mode: str = "auto"
    decision_source: str = ""
    notes: str = ""


class AgentQueryAnalysisResponse(BaseModel):
    original_question: str = ""
    normalized_question: str = ""
    effective_question: str = ""
    search_queries: list[str] = Field(default_factory=list)
    intent_hint: str = ""
    model: str = ""
    strategy: str = ""


class AgentToolResultResponse(BaseModel):
    tool: str = ""
    ok: bool = False
    message: str = ""
    data: dict = Field(default_factory=dict)
    sources: list[dict] = Field(default_factory=list)


class AgentChatResponse(BaseModel):
    status: str
    session_id: str
    answer: str
    sources: list[dict] = Field(default_factory=list)
    location_status: dict = Field(default_factory=dict)
    facility_plan: dict | None = None
    route_plan: dict | None = None
    weather: dict | None = None
    decision: AgentDecisionResponse = Field(default_factory=AgentDecisionResponse)
    query_analysis: AgentQueryAnalysisResponse | None = None
    tool_results: list[AgentToolResultResponse] = Field(default_factory=list)
    assistant_mode: str = ""
    suggestions: list[str] = Field(default_factory=list)
    digital_human: AgentDigitalHumanResponse


class AgentStatusResponse(BaseModel):
    llm_status: str = ""
    llm_model: str = ""
    answer_llm_status: str = ""
    answer_llm_model: str = ""
    brain_status: str = ""
    brain_model: str = ""
    amap_mcp_status: str = ""
    amap_ai_map_status: str = ""
    amap_place_status: str = ""
    llm: dict = Field(default_factory=dict)
    decision_brain: dict = Field(default_factory=dict)
    amap_mcp: dict = Field(default_factory=dict)
    amap_ai_map: dict = Field(default_factory=dict)
    amap_place: dict = Field(default_factory=dict)
    available_tools: list[dict] = Field(default_factory=list)
    core_modules: dict = Field(default_factory=dict)
    answer_llm: dict = Field(default_factory=dict)
