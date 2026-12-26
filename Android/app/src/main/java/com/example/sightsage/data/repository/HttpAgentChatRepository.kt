package com.example.sightsage.data.repository

import com.example.sightsage.data.remote.AgentApiClient
import com.example.sightsage.data.remote.ApiResult
import com.example.sightsage.domain.model.AppLocationInfo
import com.example.sightsage.domain.repository.AgentChatRepository
import com.example.sightsage.domain.repository.AgentChatResult

class HttpAgentChatRepository(
    private val apiClient: AgentApiClient
) : AgentChatRepository {
    override suspend fun sendMessage(
        sessionId: String,
        text: String,
        touristId: String?,
        location: AppLocationInfo?,
        searchMode: String
    ): AgentChatResult {
        return when (
            val result = apiClient.sendMessage(
                sessionId = sessionId,
                text = text,
                touristId = touristId,
                location = location,
                searchMode = searchMode
            )
        ) {
            is ApiResult.Success -> AgentChatResult.Success(result.data)
            is ApiResult.Error -> AgentChatResult.Error(result.message)
        }
    }
}
