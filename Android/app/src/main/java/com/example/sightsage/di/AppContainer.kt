package com.example.sightsage.di

import android.content.Context
import com.example.sightsage.data.remote.AgentApiClient
import com.example.sightsage.data.remote.AuthApiClient
import com.example.sightsage.data.remote.ReviewApiClient
import com.example.sightsage.data.repository.HttpAgentChatRepository
import com.example.sightsage.data.repository.HttpAuthRepository
import com.example.sightsage.data.repository.HttpReviewRepository
import com.example.sightsage.data.session.AuthSessionStore
import com.example.sightsage.domain.repository.AgentChatRepository
import com.example.sightsage.domain.repository.AuthRepository
import com.example.sightsage.domain.repository.ReviewRepository

class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    val authSessionStore = AuthSessionStore(appContext)

    private val authApiClient = AuthApiClient(
        tokenProvider = { authSessionStore.currentToken() }
    )
    private val reviewApiClient = ReviewApiClient(
        context = appContext,
        tokenProvider = { authSessionStore.currentToken() }
    )
    private val agentApiClient = AgentApiClient(
        tokenProvider = { authSessionStore.currentToken() }
    )

    val authRepository: AuthRepository = HttpAuthRepository(
        apiClient = authApiClient,
        sessionStore = authSessionStore
    )
    val reviewRepository: ReviewRepository = HttpReviewRepository(reviewApiClient)
    val agentChatRepository: AgentChatRepository = HttpAgentChatRepository(agentApiClient)
}
