package com.example.sightsage.data.repository

import com.example.sightsage.data.remote.ApiResult
import com.example.sightsage.data.remote.ReviewApiClient
import com.example.sightsage.domain.model.ReviewDraftMedia
import com.example.sightsage.domain.repository.ReviewMutationResult
import com.example.sightsage.domain.repository.ReviewRepository
import com.example.sightsage.domain.repository.ReviewResult

class HttpReviewRepository(
    private val apiClient: ReviewApiClient
) : ReviewRepository {
    override suspend fun listReviews(scope: String, query: String, period: String, phone: String): ReviewResult {
        return when (val result = apiClient.listReviews(scope, query, period, phone)) {
            is ApiResult.Success -> ReviewResult.Success(result.data)
            is ApiResult.Error -> ReviewResult.Error(result.message)
        }
    }

    override suspend fun addReview(
        phone: String,
        title: String,
        content: String,
        rating: Int,
        media: List<ReviewDraftMedia>
    ): ReviewMutationResult {
        return when (val result = apiClient.addReview(phone, title, content, rating, media)) {
            is ApiResult.Success -> ReviewMutationResult.Success(result.data)
            is ApiResult.Error -> ReviewMutationResult.Error(result.message)
        }
    }

    override suspend fun likeReview(reviewId: Int, phone: String): ReviewMutationResult {
        return when (val result = apiClient.likeReview(reviewId, phone)) {
            is ApiResult.Success -> ReviewMutationResult.Success(result.data)
            is ApiResult.Error -> ReviewMutationResult.Error(result.message)
        }
    }

    override suspend fun deleteReview(reviewId: Int, phone: String): ReviewResult {
        return when (val result = apiClient.deleteReview(reviewId, phone)) {
            is ApiResult.Success -> ReviewResult.Success(result.data)
            is ApiResult.Error -> ReviewResult.Error(result.message)
        }
    }
}
