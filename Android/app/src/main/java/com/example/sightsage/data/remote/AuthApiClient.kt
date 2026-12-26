package com.example.sightsage.data.remote

import com.example.sightsage.BuildConfig
import com.example.sightsage.domain.model.AuthSession
import com.example.sightsage.domain.model.AuthUser
import com.example.sightsage.domain.model.StoredAuthSession
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

class AuthApiClient(
    private val baseUrl: String = BuildConfig.API_BASE_URL,
    private val tokenProvider: () -> String? = { null }
) {
    suspend fun register(name: String, phone: String, password: String): ApiResult<StoredAuthSession> {
        val payload = JSONObject().put("name", name).put("phone", phone).put("password", password)
        return post("/api/v1/auth/register", payload)
    }

    suspend fun login(phone: String, password: String): ApiResult<StoredAuthSession> {
        val payload = JSONObject().put("phone", phone).put("password", password)
        return post("/api/v1/auth/login", payload)
    }

    suspend fun changePassword(phone: String, currentPassword: String, newPassword: String): ApiResult<AuthUser> {
        val payload = JSONObject().put("phone", phone).put("current_password", currentPassword).put("new_password", newPassword)
        return postUser("/api/v1/auth/change-password", payload, authorized = true)
    }

    suspend fun me(): ApiResult<StoredAuthSession> = withContext(Dispatchers.IO) {
        request("GET", "/api/v1/auth/me", null, authorized = true) { body ->
            ApiResult.Success(parseSessionResponse(JSONObject(body)))
        }
    }

    suspend fun logout(): ApiResult<AuthUser> = withContext(Dispatchers.IO) {
        request("POST", "/api/v1/auth/logout", JSONObject(), authorized = true) { body ->
            ApiResult.Success(parseUserResponse(JSONObject(body)))
        }
    }

    private suspend fun post(path: String, payload: JSONObject): ApiResult<StoredAuthSession> = withContext(Dispatchers.IO) {
        request("POST", path, payload, authorized = false) { body ->
            ApiResult.Success(parseSessionResponse(JSONObject(body)))
        }
    }

    private suspend fun postUser(path: String, payload: JSONObject, authorized: Boolean): ApiResult<AuthUser> = withContext(Dispatchers.IO) {
        request("POST", path, payload, authorized = authorized) { body ->
            ApiResult.Success(parseUserResponse(JSONObject(body)))
        }
    }

    private fun <T> request(
        method: String,
        path: String,
        payload: JSONObject?,
        authorized: Boolean,
        onSuccess: (String) -> ApiResult<T>
    ): ApiResult<T> {
        return runCatching {
            val connection = (URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 10_000
                readTimeout = 10_000
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                if (authorized) {
                    val token = tokenProvider().orEmpty()
                    if (token.isNotBlank()) {
                        setRequestProperty("Authorization", "Bearer $token")
                    }
                }
                if (payload != null && method != "GET") {
                    doOutput = true
                    outputStream.use { stream -> stream.write(payload.toString().toByteArray(Charsets.UTF_8)) }
                }
            }

            val statusCode = connection.responseCode
            val stream = if (statusCode in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.use { input -> BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText() }.orEmpty()

            if (statusCode in 200..299) onSuccess(body) else ApiResult.Error(parseErrorMessage(body).ifBlank { "请求失败: $statusCode" })
        }.getOrElse { error ->
            ApiResult.Error(error.message ?: "无法连接后端服务")
        }
    }

    private fun parseSessionResponse(json: JSONObject): StoredAuthSession {
        val user = parseUser(json.getJSONObject("user"))
        val sessionJson = json.optJSONObject("session") ?: throw IllegalStateException("Missing session payload")
        val session = AuthSession(
            token = sessionJson.getString("token"),
            expiresAt = sessionJson.getString("expires_at")
        )
        return StoredAuthSession(user = user, session = session)
    }

    private fun parseUserResponse(json: JSONObject): AuthUser = parseUser(json.getJSONObject("user"))

    private fun parseUser(user: JSONObject): AuthUser {
        return AuthUser(
            id = user.getInt("id"),
            name = user.getString("name"),
            phone = user.getString("phone")
        )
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

sealed interface ApiResult<out T> {
    data class Success<T>(val data: T) : ApiResult<T>
    data class Error(val message: String) : ApiResult<Nothing>
}
