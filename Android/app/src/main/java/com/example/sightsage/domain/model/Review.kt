package com.example.sightsage.domain.model

import androidx.compose.runtime.Immutable

@Immutable
data class Review(
    val id: Int,
    val userName: String,
    val userPhone: String,
    val title: String,
    val content: String,
    val rating: Int,
    val likes: Int,
    val createdAt: String,
    val imageUrls: List<String> = emptyList(),
    val videoUrls: List<String> = emptyList()
)
