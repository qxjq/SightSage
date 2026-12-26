package com.example.sightsage.domain.repository

import com.example.sightsage.domain.model.AuthSession
import com.example.sightsage.domain.model.AuthUser

interface AuthRepository {
    suspend fun register(name: String, phone: String, password: String): AuthResult

    suspend fun login(phone: String, password: String): AuthResult

    suspend fun changePassword(phone: String, currentPassword: String, newPassword: String): AuthResult

    suspend fun restoreSession(): AuthResult

    suspend fun logout()
}

sealed interface AuthResult {
    data class Success(val user: AuthUser, val session: AuthSession? = null) : AuthResult
    data class Error(val message: String) : AuthResult
}
