package com.example.sightsage.domain.model

data class AuthUser(
    val id: Int,
    val name: String,
    val phone: String
)

data class AuthSession(
    val token: String,
    val expiresAt: String
)

data class StoredAuthSession(
    val user: AuthUser,
    val session: AuthSession
)
