package com.example.sightsage.domain.model

data class AgentChatMessage(
    val id: String,
    val fromUser: Boolean,
    val text: String,
    val timestamp: String,
    val facilityInfo: AgentFacilityInfo? = null,
    val routeInfo: AgentRouteInfo? = null,
    val routeSummary: String? = null,
    val weatherSummary: String? = null,
    val sourceSummary: String? = null,
    val assistantMode: String? = null,
    val queryRewrite: String? = null,
    val toolTrace: String? = null,
    val suggestions: List<String> = emptyList()
)

data class AgentSource(
    val source: String,
    val attractionName: String = "",
    val attractionType: String = "",
    val score: Double? = null,
    val type: String = ""
)

data class AgentLocationStatus(
    val usable: Boolean = false,
    val quality: String = "",
    val message: String = "",
    val lat: Double? = null,
    val lng: Double? = null,
    val displayName: String = "",
    val searchAnchor: String = "",
    val province: String = "",
    val city: String = "",
    val district: String = ""
)

data class AgentRouteStep(
    val roadName: String,
    val distance: Int
)

data class AgentRoutePoint(
    val latitude: Double,
    val longitude: Double
)

data class AgentRouteSegment(
    val index: Int = 0,
    val type: String = "",
    val mode: String = "",
    val title: String = "",
    val instruction: String = "",
    val distanceMeters: Int? = null,
    val durationSeconds: Int? = null,
    val busLine: String = "",
    val startStation: String = "",
    val endStation: String = "",
    val stopCount: Int? = null,
    val polylinePoints: List<AgentRoutePoint> = emptyList()
)

data class AgentRouteOption(
    val index: Int = 0,
    val mode: String = "",
    val displayLabel: String = "",
    val summary: String = "",
    val distanceMeters: Int? = null,
    val durationSeconds: Int? = null,
    val steps: List<AgentRouteStep> = emptyList(),
    val deepLinkAppUrl: String = "",
    val price: String? = null,
    val toll: String? = null,
    val source: String = "",
    val isLive: Boolean = false,
    val realRouteIndex: Int? = null,
    val realRouteScore: Double? = null,
    val realRouteReasons: List<String> = emptyList(),
    val walkDistanceMeters: Int? = null,
    val transferCount: Int? = null,
    val polylinePoints: List<AgentRoutePoint> = emptyList(),
    val routeSegments: List<AgentRouteSegment> = emptyList()
)

data class AgentFacilityCandidate(
    val index: Int = 0,
    val name: String = "",
    val address: String = "",
    val summary: String = "",
    val distanceMeters: Int? = null,
    val latitude: Double? = null,
    val longitude: Double? = null,
    val deepLinkAppUrl: String = "",
    val source: String = ""
)

data class AgentFacilityInfo(
    val summary: String = "",
    val searchType: String = "",
    val displayLabel: String = "",
    val searchAnchor: String = "",
    val candidates: List<AgentFacilityCandidate> = emptyList(),
    val selectedIndex: Int = 0
) {
    val selectedCandidate: AgentFacilityCandidate?
        get() = candidates.firstOrNull { it.index == selectedIndex } ?: candidates.firstOrNull()
}

data class AgentRouteInfo(
    val summary: String = "",
    val origin: String = "",
    val destination: String = "",
    val mode: String = "",
    val distanceMeters: Int? = null,
    val durationSeconds: Int? = null,
    val steps: List<AgentRouteStep> = emptyList(),
    val deepLinkAppUrl: String = "",
    val options: List<AgentRouteOption> = emptyList(),
    val selectedOptionIndex: Int = 0,
    val alreadyArrived: Boolean = false
) {
    val selectedOption: AgentRouteOption?
        get() = options.firstOrNull { it.index == selectedOptionIndex } ?: options.firstOrNull()

    val effectiveSummary: String
        get() = selectedOption?.summary?.takeIf { it.isNotBlank() } ?: summary

    val effectiveDistanceMeters: Int?
        get() = selectedOption?.distanceMeters ?: distanceMeters

    val effectiveDurationSeconds: Int?
        get() = selectedOption?.durationSeconds ?: durationSeconds

    val effectiveSteps: List<AgentRouteStep>
        get() = selectedOption?.steps?.takeIf { it.isNotEmpty() } ?: steps

    val effectiveSegments: List<AgentRouteSegment>
        get() = selectedOption?.routeSegments.orEmpty()

    val effectiveDeepLinkAppUrl: String
        get() = selectedOption?.deepLinkAppUrl?.takeIf { it.isNotBlank() } ?: deepLinkAppUrl

    val effectiveMode: String
        get() = selectedOption?.mode?.takeIf { it.isNotBlank() } ?: mode

    fun withSelectedOption(index: Int): AgentRouteInfo {
        val matched = options.firstOrNull { it.index == index } ?: return this
        return copy(
            selectedOptionIndex = matched.index,
            mode = matched.mode.ifBlank { mode },
            distanceMeters = matched.distanceMeters ?: distanceMeters,
            durationSeconds = matched.durationSeconds ?: durationSeconds,
            steps = matched.steps.ifEmpty { steps },
            deepLinkAppUrl = matched.deepLinkAppUrl.ifBlank { deepLinkAppUrl },
        )
    }
}

data class AgentWeatherInfo(
    val summary: String = "",
    val displayName: String = "",
    val weatherText: String = "",
    val temperatureC: Double? = null,
    val windSpeedKmh: Double? = null,
    val advice: String = ""
)

data class AgentDigitalHumanInfo(
    val enabled: Boolean = false,
    val status: String = "reserved",
    val voiceText: String = "",
    val expression: String = "friendly",
    val gesture: String = "guide",
    val voiceStyle: String = "warm"
)

data class AgentDecision(
    val intent: String = "",
    val tools: List<String> = emptyList(),
    val fallbackTools: List<String> = emptyList(),
    val searchMode: String = "auto"
)

data class AgentQueryAnalysis(
    val originalQuestion: String = "",
    val normalizedQuestion: String = "",
    val effectiveQuestion: String = "",
    val searchQueries: List<String> = emptyList(),
    val intentHint: String = "",
    val model: String = "",
    val strategy: String = ""
)

data class AgentToolResult(
    val tool: String = "",
    val ok: Boolean = false,
    val message: String = "",
    val dataSummary: String = ""
)

data class AgentChatReply(
    val sessionId: String,
    val answer: String,
    val sources: List<AgentSource> = emptyList(),
    val locationStatus: AgentLocationStatus = AgentLocationStatus(),
    val facilityInfo: AgentFacilityInfo? = null,
    val routeInfo: AgentRouteInfo? = null,
    val weatherInfo: AgentWeatherInfo? = null,
    val digitalHuman: AgentDigitalHumanInfo = AgentDigitalHumanInfo(),
    val decision: AgentDecision = AgentDecision(),
    val queryAnalysis: AgentQueryAnalysis? = null,
    val toolResults: List<AgentToolResult> = emptyList(),
    val assistantMode: String = "",
    val suggestions: List<String> = emptyList()
)
