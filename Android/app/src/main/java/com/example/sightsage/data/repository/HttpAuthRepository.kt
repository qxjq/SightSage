package com.example.sightsage.data.repository

import com.example.sightsage.data.remote.ApiResult
import com.example.sightsage.data.remote.AuthApiClient
import com.example.sightsage.data.session.AuthSessionStore
import com.example.sightsage.domain.repository.AuthRepository
import com.example.sightsage.domain.repository.AuthResult

class HttpAuthRepository(
    private val apiClient: AuthApiClient,
    private val sessionStore: AuthSessionStore
) : AuthRepository {
    override suspend fun register(name: String, phone: String, password: String): AuthResult {
        return when (val result = apiClient.register(name, phone, password)) {
            is ApiResult.Success -> {
                sessionStore.save(result.data)
                AuthResult.Success(result.data.user, result.data.session)
            }
            is ApiResult.Error -> AuthResult.Error(result.message)
        }
    }

    override suspend fun login(phone: String, password: String): AuthResult {
        return when (val result = apiClient.login(phone, password)) {
            is ApiResult.Success -> {
                sessionStore.save(result.data)
                AuthResult.Success(result.data.user, result.data.session)
            }
            is ApiResult.Error -> AuthResult.Error(result.message)
        }
    }

    override suspend fun changePassword(phone: String, currentPassword: String, newPassword: String): AuthResult {
        return when (val result = apiClient.changePassword(phone, currentPassword, newPassword)) {
            is ApiResult.Success -> {
                sessionStore.clear()
                AuthResult.Success(result.data)
            }
            is ApiResult.Error -> AuthResult.Error(result.message)
        }
    }

    override suspend fun restoreSession(): AuthResult {
        sessionStore.read() ?: return AuthResult.Error("No stored session")
        return when (val result = apiClient.me()) {
            is ApiResult.Success -> {
                sessionStore.save(result.data)
                AuthResult.Success(result.data.user, result.data.session)
            }
            is ApiResult.Error -> {
                sessionStore.clear()
                AuthResult.Error(result.message)
            }
        }
    }

    override suspend fun logout() {
        runCatching { apiClient.logout() }
        sessionStore.clear()
    }
}
