package com.example.sightsage.presentation.state

import com.example.sightsage.domain.model.AgentChatMessage
import com.example.sightsage.domain.model.AgentLocationStatus
import com.example.sightsage.domain.model.AgentRouteInfo
import com.example.sightsage.domain.model.AppLocationInfo
import com.example.sightsage.domain.model.AuthSession
import com.example.sightsage.domain.model.Review
import com.example.sightsage.utils.Constants
import com.example.sightsage.utils.PasswordHasher

data class AppUiState(
    val language: String = Constants.DefaultLanguage,
    val themeMode: String = Constants.DefaultThemeMode,
    val accountName: String = "",
    val accountPhone: String = "",
    val accountId: String = Constants.DefaultAccountId,
    val authSession: AuthSession? = null,
    val authRestoring: Boolean = true,
    val currentLocation: AppLocationInfo = AppLocationInfo(),
    val isLoggedIn: Boolean = false,
    val authInFlight: Boolean = false,
    val authErrorMessage: String? = null,
    val passwordSaltB64: String = "",
    val passwordHashB64: String = "",
    val passwordIterations: Int = PasswordHasher.DefaultIterations,
    val passwordAlgorithm: String = "",
    val passwordFailedAttempts: Int = 0,
    val passwordLockedUntilMillis: Long = 0L,
    val selectedTabIndex: Int = 0,
    val reviews: List<Review> = emptyList(),
    val reviewsLoading: Boolean = false,
    val reviewsErrorMessage: String? = null,
    val reviewScope: String = "hot",
    val reviewQuery: String = "",
    val reviewPeriod: String = "all",
    val qaMessages: List<AgentChatMessage> = emptyList(),
    val qaInput: String = "",
    val qaLoading: Boolean = false,
    val qaErrorMessage: String? = null,
    val qaSessionId: String = "",
    val qaSearchMode: String = "auto",
    val qaLastLocationStatus: AgentLocationStatus = AgentLocationStatus(),
    val activeQaRoute: AgentRouteInfo? = null
) {
    val isRegistered: Boolean
        get() = accountName.isNotBlank() && accountPhone.isNotBlank()

    val currentLocationName: String
        get() = if (
            currentLocation.source in setOf("permission_denied", "bootstrap_failed", "bootstrap_fallback")
        ) {
            ""
        } else {
            currentLocation.displayName
            .ifBlank { currentLocation.poi }
            .ifBlank { currentLocation.fullAddress }
            .ifBlank {
                listOf(currentLocation.city, currentLocation.district)
                    .filter { it.isNotBlank() }
                    .joinToString(" ")
            }
        }
}
