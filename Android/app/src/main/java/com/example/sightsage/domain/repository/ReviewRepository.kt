package com.example.sightsage.domain.repository

import com.example.sightsage.domain.model.ReviewDraftMedia
import com.example.sightsage.domain.model.Review

interface ReviewRepository {
    suspend fun listReviews(scope: String, query: String, period: String, phone: String): ReviewResult
    suspend fun addReview(
        phone: String,
        title: String,
        content: String,
        rating: Int,
        media: List<ReviewDraftMedia>
    ): ReviewMutationResult
    suspend fun likeReview(reviewId: Int, phone: String): ReviewMutationResult
    suspend fun deleteReview(reviewId: Int, phone: String): ReviewResult
}

sealed interface ReviewResult {
    data class Success(val reviews: List<Review>) : ReviewResult
    data class Error(val message: String) : ReviewResult
}

sealed interface ReviewMutationResult {
    data class Success(val review: Review) : ReviewMutationResult
    data class Error(val message: String) : ReviewMutationResult
}
