package com.example.sightsage.domain.repository

import com.example.sightsage.domain.model.AppLocationInfo
import com.example.sightsage.domain.model.AgentChatReply

interface AgentChatRepository {
    suspend fun sendMessage(
        sessionId: String,
        text: String,
        touristId: String?,
        location: AppLocationInfo?,
        searchMode: String
    ): AgentChatResult
}

sealed interface AgentChatResult {
    data class Success(val reply: AgentChatReply) : AgentChatResult
    data class Error(val message: String) : AgentChatResult
}
