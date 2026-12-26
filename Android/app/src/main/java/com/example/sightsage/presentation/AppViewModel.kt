package com.example.sightsage.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.sightsage.di.AppContainer
import com.example.sightsage.domain.model.AgentChatReply
import com.example.sightsage.domain.model.AgentChatMessage
import com.example.sightsage.domain.model.AgentFacilityCandidate
import com.example.sightsage.domain.model.AgentFacilityInfo
import com.example.sightsage.domain.model.AgentLocationStatus
import com.example.sightsage.domain.model.AgentRouteInfo
import com.example.sightsage.domain.model.AgentRouteOption
import com.example.sightsage.domain.model.AgentRoutePoint
import com.example.sightsage.domain.model.AppLocationInfo
import com.example.sightsage.domain.model.ReviewDraftMedia
import com.example.sightsage.domain.repository.AgentChatResult
import com.example.sightsage.domain.repository.AuthResult
import com.example.sightsage.domain.repository.ReviewMutationResult
import com.example.sightsage.domain.repository.ReviewResult
import com.example.sightsage.presentation.state.AppUiState
import com.example.sightsage.presentation.strings.AppStringBundles
import com.example.sightsage.presentation.strings.AppStrings
import com.example.sightsage.utils.BruteForceGuard
import com.example.sightsage.utils.BruteForceProtection
import com.example.sightsage.utils.PasswordHashRecord
import com.example.sightsage.utils.PasswordHasher
import com.example.sightsage.utils.PasswordPolicy
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.UUID

class AppViewModel(
    private val container: AppContainer
) : ViewModel() {
    private val authRepository = container.authRepository
    private val reviewRepository = container.reviewRepository
    private val agentChatRepository = container.agentChatRepository

    private val _uiState = MutableStateFlow(AppUiState())
    val uiState: StateFlow<AppUiState> = _uiState

    private val timeFormatter = DateTimeFormatter.ofPattern("HH:mm")

    init {
        restoreSession()
    }

    fun stringsFor(language: String): AppStrings {
        return if (language == "zh") AppStringBundles.zh else AppStringBundles.en
    }

    fun registerRemote(name: String, phone: String, password: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(authInFlight = true, authErrorMessage = null) }
            when (val result = authRepository.register(name, phone, password)) {
                is AuthResult.Success -> {
                    val record = PasswordHasher.hash(password.toCharArray())
                    applyAuthenticatedUser(
                        result = result,
                        passwordRecord = record,
                        authRestoring = false
                    )
                    refreshReviews()
                }

                is AuthResult.Error -> {
                    _uiState.update {
                        it.copy(
                            authInFlight = false,
                            authRestoring = false,
                            authErrorMessage = result.message
                        )
                    }
                }
            }
        }
    }

    fun loginRemote(phone: String, password: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(authInFlight = true, authErrorMessage = null) }
            when (val result = authRepository.login(phone, password)) {
                is AuthResult.Success -> {
                    val record = PasswordHasher.hash(password.toCharArray())
                    applyAuthenticatedUser(
                        result = result,
                        passwordRecord = record,
                        authRestoring = false
                    )
                    refreshReviews()
                }

                is AuthResult.Error -> {
                    _uiState.update {
                        it.copy(
                            authInFlight = false,
                            authRestoring = false,
                            authErrorMessage = result.message
                        )
                    }
                }
            }
        }
    }

    fun changePasswordRemote(
        currentPassword: String,
        newPassword: String,
        confirmPassword: String,
        nowMillis: Long = System.currentTimeMillis()
    ) {
        val state = _uiState.value
        val guard = BruteForceGuard(
            failedAttempts = state.passwordFailedAttempts,
            lockedUntilMillis = state.passwordLockedUntilMillis
        )

        if (guard.isLocked(nowMillis)) {
            val seconds = (guard.remainingMillis(nowMillis) / 1000L).coerceAtLeast(1)
            _uiState.update { it.copy(authErrorMessage = "Too many attempts. Retry in ${seconds}s") }
            return
        }

        if (state.passwordSaltB64.isNotBlank() && state.passwordHashB64.isNotBlank() && state.passwordAlgorithm.isNotBlank()) {
            val record = PasswordHashRecord(
                saltB64 = state.passwordSaltB64,
                hashB64 = state.passwordHashB64,
                iterations = state.passwordIterations,
                algorithm = state.passwordAlgorithm
            )
            val currentOk = PasswordHasher.verify(currentPassword.toCharArray(), record)
            if (!currentOk) {
                val next = BruteForceProtection.onFailure(nowMillis, guard)
                _uiState.update {
                    it.copy(
                        authErrorMessage = "Current password is incorrect",
                        passwordFailedAttempts = next.failedAttempts,
                        passwordLockedUntilMillis = next.lockedUntilMillis
                    )
                }
                return
            }
        }

        val validation = PasswordPolicy.validateNewPassword(
            currentPassword = currentPassword,
            newPassword = newPassword,
            confirmPassword = confirmPassword
        )
        if (validation.isNotEmpty()) {
            _uiState.update { it.copy(authErrorMessage = validation.first()) }
            return
        }

        viewModelScope.launch {
            _uiState.update { it.copy(authInFlight = true, authErrorMessage = null) }
            when (val result = authRepository.changePassword(state.accountPhone, currentPassword, newPassword)) {
                is AuthResult.Success -> {
                    _uiState.update {
                        it.copy(
                            authSession = null,
                            authInFlight = false,
                            authRestoring = false,
                            isLoggedIn = false,
                            authErrorMessage = "Password changed successfully. Please log in again.",
                            passwordFailedAttempts = 0,
                            passwordLockedUntilMillis = 0L,
                            passwordSaltB64 = "",
                            passwordHashB64 = "",
                            passwordAlgorithm = "",
                            passwordIterations = PasswordHasher.DefaultIterations,
                            selectedTabIndex = 0,
                            reviews = emptyList(),
                            reviewsErrorMessage = null,
                            qaMessages = emptyList(),
                            qaInput = "",
                            qaLoading = false,
                            qaErrorMessage = null,
                            qaSessionId = "",
                            qaSearchMode = "auto",
                            qaLastLocationStatus = AgentLocationStatus(),
                            activeQaRoute = null
                        )
                    }
                }

                is AuthResult.Error -> {
                    _uiState.update { it.copy(authInFlight = false, authErrorMessage = result.message) }
                }
            }
        }
    }

    fun refreshReviews() {
        val state = _uiState.value
        if (state.accountPhone.isBlank()) return
        viewModelScope.launch {
            _uiState.update { it.copy(reviewsLoading = true, reviewsErrorMessage = null) }
            when (
                val result = reviewRepository.listReviews(
                    scope = state.reviewScope,
                    query = state.reviewQuery,
                    period = state.reviewPeriod,
                    phone = state.accountPhone
                )
            ) {
                is ReviewResult.Success -> {
                    _uiState.update {
                        it.copy(
                            reviews = result.reviews,
                            reviewsLoading = false,
                            reviewsErrorMessage = null
                        )
                    }
                }

                is ReviewResult.Error -> {
                    _uiState.update {
                        it.copy(
                            reviewsLoading = false,
                            reviewsErrorMessage = result.message
                        )
                    }
                }
            }
        }
    }

    fun setReviewScope(scope: String) {
        _uiState.update { it.copy(reviewScope = scope) }
    }

    fun setReviewQuery(query: String) {
        _uiState.update { it.copy(reviewQuery = query) }
    }

    fun setReviewPeriod(period: String) {
        _uiState.update { it.copy(reviewPeriod = period) }
    }

    fun addReviewRemote(title: String, content: String, rating: Int, media: List<ReviewDraftMedia>) {
        val phone = _uiState.value.accountPhone
        if (phone.isBlank()) return
        viewModelScope.launch {
            _uiState.update { it.copy(reviewsLoading = true, reviewsErrorMessage = null) }
            when (val result = reviewRepository.addReview(phone, title, content, rating, media)) {
                is ReviewMutationResult.Success -> {
                    _uiState.update {
                        it.copy(
                            reviewScope = "mine",
                            reviewsLoading = false,
                            reviewsErrorMessage = null
                        )
                    }
                    refreshReviews()
                }

                is ReviewMutationResult.Error -> {
                    _uiState.update {
                        it.copy(
                            reviewsLoading = false,
                            reviewsErrorMessage = result.message
                        )
                    }
                }
            }
        }
    }

    fun likeReviewRemote(reviewId: Int) {
        val phone = _uiState.value.accountPhone
        if (phone.isBlank()) return
        viewModelScope.launch {
            when (val result = reviewRepository.likeReview(reviewId, phone)) {
                is ReviewMutationResult.Success -> {
                    _uiState.update { state ->
                        state.copy(
                            reviews = state.reviews.map { item ->
                                if (item.id == reviewId) result.review else item
                            }
                        )
                    }
                }

                is ReviewMutationResult.Error -> {
                    _uiState.update { it.copy(reviewsErrorMessage = result.message) }
                }
            }
        }
    }

    fun deleteReviewRemote(reviewId: Int) {
        val phone = _uiState.value.accountPhone
        if (phone.isBlank()) return
        viewModelScope.launch {
            when (val result = reviewRepository.deleteReview(reviewId, phone)) {
                is ReviewResult.Success -> {
                    _uiState.update { it.copy(reviews = result.reviews, reviewsErrorMessage = null) }
                }

                is ReviewResult.Error -> {
                    _uiState.update { it.copy(reviewsErrorMessage = result.message) }
                }
            }
        }
    }

    fun clearAuthError() {
        _uiState.update { it.copy(authErrorMessage = null) }
    }

    fun clearReviewError() {
        _uiState.update { it.copy(reviewsErrorMessage = null) }
    }

    fun setQaInput(value: String) {
        _uiState.update { it.copy(qaInput = value) }
    }

    fun clearQaError() {
        _uiState.update { it.copy(qaErrorMessage = null) }
    }

    fun toggleQaSearchMode() {
        _uiState.update {
            val nextMode = if (it.qaSearchMode == "web_search") "auto" else "web_search"
            it.copy(qaSearchMode = nextMode)
        }
    }

    fun sendQaMessage(text: String = _uiState.value.qaInput) {
        val content = text.trim()
        val state = _uiState.value
        if (content.isBlank() || state.qaLoading) return

        val sessionId = state.qaSessionId.ifBlank { buildQaSessionId(state.accountPhone) }
        val assistantMessageId = UUID.randomUUID().toString()
        val userMessage = AgentChatMessage(
            id = UUID.randomUUID().toString(),
            fromUser = true,
            text = content,
            timestamp = currentTimeLabel()
        )

        _uiState.update {
            it.copy(
                qaMessages = it.qaMessages + userMessage + AgentChatMessage(
                    id = assistantMessageId,
                    fromUser = false,
                    text = "...",
                    timestamp = currentTimeLabel()
                ),
                qaInput = "",
                qaLoading = true,
                qaErrorMessage = null,
                qaSessionId = sessionId
            )
        }

        viewModelScope.launch {
            when (
                val result = agentChatRepository.sendMessage(
                    sessionId = sessionId,
                    text = content,
                    touristId = state.accountPhone.takeIf { it.isNotBlank() },
                    location = state.currentLocation.takeIf {
                        it.displayName.isNotBlank() ||
                            it.fullAddress.isNotBlank() ||
                            it.latitude != null ||
                            it.longitude != null
                    },
                    searchMode = state.qaSearchMode
                )
            ) {
                is AgentChatResult.Success -> {
                    val reply = result.reply
                    _uiState.update {
                        it.copy(
                            qaMessages = it.qaMessages.map { message ->
                                if (message.id == assistantMessageId) {
                                    message.copy(text = "", timestamp = currentTimeLabel())
                                } else {
                                    message
                                }
                            },
                            qaLastLocationStatus = reply.locationStatus
                        )
                    }

                    val finalWeatherSummary = listOf(
                        reply.weatherInfo?.summary.orEmpty(),
                        reply.weatherInfo?.advice.orEmpty()
                    ).filter { it.isNotBlank() }.joinToString("\n").takeIf { it.isNotBlank() }
                    val shouldShowRouteSummary = reply.decision.intent == "route"
                    val shouldShowWeatherSummary = reply.decision.intent == "weather"
                    val shouldShowSourceSummary = reply.sources.isNotEmpty() && !shouldShowRouteSummary
                    val finalSourceSummary = reply.sources.take(3)
                        .mapNotNull { source ->
                            source.attractionName.ifBlank { source.source }.takeIf { it.isNotBlank() }
                        }
                        .distinct()
                        .joinToString(" / ")
                        .takeIf { it.isNotBlank() }

                    val answer = reply.answer
                    answer.forEachIndexed { index, _ ->
                        val partial = answer.substring(0, index + 1)
                        _uiState.update { current ->
                            current.copy(
                                qaMessages = current.qaMessages.map { message ->
                                    if (message.id == assistantMessageId) {
                                        message.copy(text = partial)
                                    } else {
                                        message
                                    }
                                }
                            )
                        }
                        if (index < answer.lastIndex) {
                            delay(12)
                        }
                    }

                    _uiState.update { current ->
                        current.copy(
                            qaMessages = current.qaMessages.map { message ->
                                if (message.id == assistantMessageId) {
                                    message.copy(
                                        text = answer,
                                        facilityInfo = reply.facilityInfo,
                                        routeInfo = reply.routeInfo,
                                        routeSummary = if (shouldShowRouteSummary) {
                                            reply.routeInfo?.effectiveSummary?.takeIf { it.isNotBlank() }
                                        } else {
                                            null
                                        },
                                        weatherSummary = if (shouldShowWeatherSummary) finalWeatherSummary else null,
                                        sourceSummary = if (shouldShowSourceSummary) finalSourceSummary else null,
                                        assistantMode = buildAssistantModeLabel(reply).takeIf { it.isNotBlank() },
                                        queryRewrite = buildQueryRewrite(reply),
                                        toolTrace = buildToolTrace(reply),
                                        suggestions = reply.suggestions
                                    )
                                } else {
                                    message
                                }
                            },
                            qaLoading = false,
                            qaErrorMessage = null,
                            activeQaRoute = if (reply.decision.intent == "route") reply.routeInfo else current.activeQaRoute
                        )
                    }
                }

                is AgentChatResult.Error -> {
                    _uiState.update {
                        it.copy(
                            qaMessages = it.qaMessages.filterNot { message -> message.id == assistantMessageId },
                            qaLoading = false,
                            qaErrorMessage = result.message
                        )
                    }
                }
            }
        }
    }

    fun logout() {
        viewModelScope.launch {
            runCatching { authRepository.logout() }
            _uiState.update {
                it.copy(
                    accountName = "",
                    accountPhone = "",
                    accountId = "Guest",
                    authSession = null,
                    isLoggedIn = false,
                    authInFlight = false,
                    authRestoring = false,
                    authErrorMessage = null,
                    selectedTabIndex = 0,
                    passwordFailedAttempts = 0,
                    passwordLockedUntilMillis = 0L,
                    passwordSaltB64 = "",
                    passwordHashB64 = "",
                    passwordAlgorithm = "",
                    passwordIterations = PasswordHasher.DefaultIterations,
                    reviews = emptyList(),
                    reviewsLoading = false,
                    reviewsErrorMessage = null,
                    reviewScope = "hot",
                    reviewQuery = "",
                    reviewPeriod = "all",
                    qaMessages = emptyList(),
                    qaInput = "",
                    qaLoading = false,
                    qaErrorMessage = null,
                    qaSessionId = "",
                    qaSearchMode = "auto",
                    qaLastLocationStatus = AgentLocationStatus(),
                    activeQaRoute = null
                )
            }
        }
    }

    fun setLanguage(language: String) {
        _uiState.update { it.copy(language = language) }
    }

    fun setThemeMode(themeMode: String) {
        _uiState.update { it.copy(themeMode = themeMode) }
    }

    fun setCurrentLocation(location: AppLocationInfo) {
        _uiState.update { it.copy(currentLocation = location) }
    }

    fun selectTab(index: Int) {
        _uiState.update { it.copy(selectedTabIndex = index) }
    }

    fun openQaRoute(routeInfo: AgentRouteInfo, optionIndex: Int? = null) {
        val selectedRoute = optionIndex?.let(routeInfo::withSelectedOption) ?: routeInfo
        _uiState.update {
            it.copy(
                activeQaRoute = selectedRoute,
                selectedTabIndex = 1
            )
        }
    }

    fun openFacilityRoute(facilityInfo: AgentFacilityInfo, candidate: AgentFacilityCandidate) {
        val current = _uiState.value.currentLocation
        val originLat = current.latitude
        val originLng = current.longitude
        val destinationLat = candidate.latitude
        val destinationLng = candidate.longitude
        val points = if (originLat != null && originLng != null && destinationLat != null && destinationLng != null) {
            listOf(
                AgentRoutePoint(originLat, originLng),
                AgentRoutePoint(destinationLat, destinationLng)
            )
        } else {
            emptyList()
        }
        val destinationName = candidate.name.ifBlank { facilityInfo.displayLabel.ifBlank { "目标设施" } }
        val summary = buildString {
            append("从当前位置前往")
            append(destinationName)
            candidate.distanceMeters?.let { append("，约").append(it).append("米") }
            append("。")
        }
        val option = AgentRouteOption(
            index = 0,
            mode = "walking",
            displayLabel = "步行",
            summary = summary,
            distanceMeters = candidate.distanceMeters,
            deepLinkAppUrl = candidate.deepLinkAppUrl,
            source = candidate.source,
            isLive = points.size >= 2,
            polylinePoints = points
        )
        _uiState.update {
            it.copy(
                activeQaRoute = AgentRouteInfo(
                    summary = summary,
                    origin = current.displayName.ifBlank { current.poi.ifBlank { current.fullAddress.ifBlank { "当前位置" } } },
                    destination = destinationName,
                    mode = "walking",
                    distanceMeters = candidate.distanceMeters,
                    deepLinkAppUrl = candidate.deepLinkAppUrl,
                    options = listOf(option),
                    selectedOptionIndex = option.index
                ),
                selectedTabIndex = 1
            )
        }
    }

    fun selectActiveQaRouteOption(index: Int) {
        _uiState.update { current ->
            current.copy(activeQaRoute = current.activeQaRoute?.withSelectedOption(index))
        }
    }

    fun clearActiveQaRoute() {
        _uiState.update { it.copy(activeQaRoute = null) }
    }

    private fun buildQueryRewrite(reply: AgentChatReply): String? {
        val analysis = reply.queryAnalysis ?: return null
        val normalized = analysis.normalizedQuestion.trim()
        return normalized.takeIf { it.isNotBlank() && it != analysis.originalQuestion.trim() }
    }

    private fun buildToolTrace(reply: AgentChatReply): String? {
        if (reply.toolResults.isEmpty()) return null
        val labels = mapOf(
            "greeting_tool" to "寒暄响应",
            "profile_tool" to "用户偏好",
            "scenic_qa_tool" to "本地知识库",
            "recommend_tool" to "本地推荐",
            "nearby_search_tool" to "地图附近搜索",
            "open_web_search_tool" to "联网搜索",
            "route_tool" to "路线规划",
            "traffic_tool" to "路况查询",
            "weather_tool" to "天气查询",
            "emergency_tool" to "应急指引"
        )
        val visibleResults = reply.toolResults.filter { it.ok }.ifEmpty { reply.toolResults.take(3) }
        return visibleResults.joinToString(" -> ") { result ->
            val label = labels[result.tool] ?: result.tool
            if (result.ok) label else "$label（未命中）"
        }
    }

    private fun buildAssistantModeLabel(reply: AgentChatReply): String {
        val raw = reply.assistantMode.ifBlank { reply.decision.intent }.trim()
        return when (raw) {
            "greeting" -> "寒暄响应"
            "rag" -> "本地知识库"
            "hybrid" -> "混合问答"
            "qa" -> "景点问答"
            "nearby" -> "附近搜索"
            "route" -> "路线规划"
            "weather" -> "天气问答"
            "recommend" -> "行程推荐"
            "profile" -> "用户偏好"
            "emergency" -> "应急帮助"
            else -> raw
        }
    }

    private fun restoreSession() {
        viewModelScope.launch {
            _uiState.update { it.copy(authRestoring = true, authErrorMessage = null) }
            when (val result = authRepository.restoreSession()) {
                is AuthResult.Success -> {
                    applyAuthenticatedUser(
                        result = result,
                        passwordRecord = null,
                        authRestoring = false
                    )
                    refreshReviews()
                }

                is AuthResult.Error -> {
                    _uiState.update {
                        it.copy(
                            authSession = null,
                            authRestoring = false,
                            authInFlight = false,
                            isLoggedIn = false
                        )
                    }
                }
            }
        }
    }

    private fun applyAuthenticatedUser(
        result: AuthResult.Success,
        passwordRecord: PasswordHashRecord?,
        authRestoring: Boolean
    ) {
        _uiState.update {
            it.copy(
                accountName = result.user.name,
                accountPhone = result.user.phone,
                accountId = "SS-${result.user.id}",
                authSession = result.session,
                isLoggedIn = true,
                authInFlight = false,
                authRestoring = authRestoring,
                authErrorMessage = null,
                passwordSaltB64 = passwordRecord?.saltB64 ?: "",
                passwordHashB64 = passwordRecord?.hashB64 ?: "",
                passwordIterations = passwordRecord?.iterations ?: PasswordHasher.DefaultIterations,
                passwordAlgorithm = passwordRecord?.algorithm ?: "",
                passwordFailedAttempts = 0,
                passwordLockedUntilMillis = 0L,
                qaSessionId = buildQaSessionId(result.user.phone)
            )
        }
    }

    private fun buildQaSessionId(phone: String): String {
        return phone.ifBlank { "guest" }.let { "ss_$it" }
    }

    private fun currentTimeLabel(): String {
        return LocalTime.now().format(timeFormatter)
    }
}

class AppViewModelFactory(
    private val container: AppContainer
) : ViewModelProvider.Factory {
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
        if (modelClass.isAssignableFrom(AppViewModel::class.java)) {
            @Suppress("UNCHECKED_CAST")
            return AppViewModel(container) as T
        }
        throw IllegalArgumentException("Unknown ViewModel class: ${modelClass.name}")
    }
}