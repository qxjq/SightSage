package com.example.sightsage.data.remote

import android.content.Context
import android.net.Uri
import com.example.sightsage.BuildConfig
import com.example.sightsage.domain.model.Review
import com.example.sightsage.domain.model.ReviewDraftMedia
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.DataOutputStream
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URLEncoder
import java.net.URL
import java.util.Locale

class ReviewApiClient(
    private val context: Context,
    private val baseUrl: String = BuildConfig.API_BASE_URL,
    private val tokenProvider: () -> String? = { null }
) {
    suspend fun listReviews(scope: String, query: String, period: String, phone: String): ApiResult<List<Review>> {
        val params = listOf(
            "scope" to scope,
            "q" to query,
            "period" to period,
            "phone" to phone
        ).joinToString("&") { (k, v) -> "$k=${URLEncoder.encode(v, "UTF-8")}" }
        return get("/api/v1/reviews?$params")
    }

    suspend fun addReview(
        phone: String,
        title: String,
        content: String,
        rating: Int,
        media: List<ReviewDraftMedia>
    ): ApiResult<Review> {
        val formFields = linkedMapOf(
            "phone" to phone,
            "title" to title,
            "content" to content,
            "rating" to rating.toString()
        )
        return postMultipartObject("/api/v1/reviews", formFields, media)
    }

    suspend fun likeReview(reviewId: Int, phone: String): ApiResult<Review> {
        val payload = JSONObject().put("phone", phone)
        return postObject("/api/v1/reviews/$reviewId/like", payload)
    }

    suspend fun deleteReview(reviewId: Int, phone: String): ApiResult<List<Review>> {
        val payload = JSONObject().put("phone", phone)
        return deleteList("/api/v1/reviews/$reviewId", payload)
    }

    private suspend fun get(path: String): ApiResult<List<Review>> = withContext(Dispatchers.IO) {
        request("GET", path, null) { body ->
            val items = JSONObject(body).getJSONArray("items")
            ApiResult.Success(parseReviewList(items))
        }
    }

    private suspend fun postObject(path: String, payload: JSONObject): ApiResult<Review> = withContext(Dispatchers.IO) {
        request("POST", path, payload) { body ->
            ApiResult.Success(parseReview(JSONObject(body)))
        }
    }

    private suspend fun postMultipartObject(
        path: String,
        formFields: Map<String, String>,
        media: List<ReviewDraftMedia>
    ): ApiResult<Review> = withContext(Dispatchers.IO) {
        requestMultipart("POST", path, formFields, media) { body ->
            ApiResult.Success(parseReview(JSONObject(body)))
        }
    }

    private suspend fun deleteList(path: String, payload: JSONObject): ApiResult<List<Review>> = withContext(Dispatchers.IO) {
        request("DELETE", path, payload) { body ->
            val items = JSONObject(body).getJSONArray("items")
            ApiResult.Success(parseReviewList(items))
        }
    }

    private fun <T> request(
        method: String,
        path: String,
        payload: JSONObject?,
        onSuccess: (String) -> ApiResult<T>
    ): ApiResult<T> {
        return runCatching {
            val connection = (URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 10_000
                readTimeout = 10_000
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                tokenProvider()?.takeIf { it.isNotBlank() }?.let { setRequestProperty("Authorization", "Bearer $it") }
                if (payload != null) {
                    doOutput = true
                    outputStream.use { stream ->
                        stream.write(payload.toString().toByteArray(Charsets.UTF_8))
                    }
                }
            }
            val statusCode = connection.responseCode
            val stream = if (statusCode in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.use { input ->
                BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText()
            }.orEmpty()
            if (statusCode in 200..299) {
                onSuccess(body)
            } else {
                ApiResult.Error(parseErrorMessage(body).ifBlank { "Request failed: $statusCode" })
            }
        }.getOrElse { error ->
            ApiResult.Error(error.message ?: "Failed to connect to review service")
        }
    }

    private fun <T> requestMultipart(
        method: String,
        path: String,
        formFields: Map<String, String>,
        media: List<ReviewDraftMedia>,
        onSuccess: (String) -> ApiResult<T>
    ): ApiResult<T> {
        return runCatching {
            val boundary = "----SightSageBoundary${System.currentTimeMillis()}"
            val connection = (URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 10_000
                readTimeout = 10_000
                doOutput = true
                setChunkedStreamingMode(0)
                setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                tokenProvider()?.takeIf { it.isNotBlank() }?.let { setRequestProperty("Authorization", "Bearer $it") }
            }

            DataOutputStream(connection.outputStream).use { output ->
                formFields.forEach { (name, value) ->
                    writeFormField(output, boundary, name, value)
                }
                media.forEachIndexed { index, item ->
                    writeFileField(output, boundary, "media_files", index, item)
                }
                output.writeBytes("--$boundary--\r\n")
                output.flush()
            }

            val statusCode = connection.responseCode
            val stream = if (statusCode in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.use { input ->
                BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText()
            }.orEmpty()
            if (statusCode in 200..299) {
                onSuccess(body)
            } else {
                ApiResult.Error(parseErrorMessage(body).ifBlank { "Request failed: $statusCode" })
            }
        }.getOrElse { error ->
            ApiResult.Error(error.message ?: "Failed to connect to review service")
        }
    }

    private fun parseReviewList(items: JSONArray): List<Review> {
        return buildList {
            for (index in 0 until items.length()) {
                add(parseReview(items.getJSONObject(index)))
            }
        }
    }

    private fun parseReview(item: JSONObject): Review {
        return Review(
            id = item.getInt("id"),
            userName = item.getString("user_name"),
            userPhone = item.getString("user_phone"),
            title = item.getString("title"),
            content = item.getString("content"),
            rating = item.getInt("rating"),
            likes = item.getInt("likes_count"),
            createdAt = item.getString("created_at"),
            imageUrls = parseStringList(item.optJSONArray("image_urls")),
            videoUrls = parseStringList(item.optJSONArray("video_urls"))
        )
    }

    private fun writeFormField(output: DataOutputStream, boundary: String, name: String, value: String) {
        output.writeBytes("--$boundary\r\n")
        output.writeBytes("Content-Disposition: form-data; name=\"$name\"\r\n")
        output.writeBytes("Content-Type: text/plain; charset=utf-8\r\n")
        output.writeBytes("\r\n")
        output.write(value.toByteArray(Charsets.UTF_8))
        output.writeBytes("\r\n")
    }

    private fun writeFileField(
        output: DataOutputStream,
        boundary: String,
        fieldName: String,
        index: Int,
        media: ReviewDraftMedia
    ) {
        val uri = Uri.parse(media.uri)
        val mimeType = media.mimeType.ifBlank { context.contentResolver.getType(uri).orEmpty() }
            .ifBlank { "application/octet-stream" }
        val extension = guessExtension(media.displayName, mimeType)
        val safeName = "media_${index + 1}$extension"

        output.writeBytes("--$boundary\r\n")
        output.writeBytes("Content-Disposition: form-data; name=\"$fieldName\"; filename=\"$safeName\"\r\n")
        output.writeBytes("Content-Type: $mimeType\r\n")
        output.writeBytes("\r\n")
        context.contentResolver.openInputStream(uri)?.use { input ->
            input.copyTo(output)
        } ?: error("Unable to read attachment: ${media.displayName}")
        output.writeBytes("\r\n")
    }

    private fun guessExtension(displayName: String, mimeType: String): String {
        val explicit = displayName.substringAfterLast('.', "").trim().lowercase(Locale.US)
        if (explicit.isNotEmpty()) {
            return ".$explicit"
        }
        return when (mimeType.lowercase(Locale.US)) {
            "image/jpeg", "image/jpg" -> ".jpg"
            "image/png" -> ".png"
            "image/webp" -> ".webp"
            "image/gif" -> ".gif"
            "video/mp4" -> ".mp4"
            "video/quicktime" -> ".mov"
            "video/x-matroska" -> ".mkv"
            "video/webm" -> ".webm"
            else -> ""
        }
    }

    private fun parseStringList(items: JSONArray?): List<String> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val value = items.optString(index)
                if (value.isNotBlank()) {
                    add(value)
                }
            }
        }
    }

    private fun parseErrorMessage(body: String): String {
        if (body.isBlank()) return ""
        return runCatching {
            val json = JSONObject(body)
            when (val detail = json.opt("detail")) {
                is String -> detail
                else -> json.optString("message")
            }
        }.getOrDefault(body)
    }
}
