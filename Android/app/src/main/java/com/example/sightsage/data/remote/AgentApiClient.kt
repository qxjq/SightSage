package com.example.sightsage.data.remote

import com.example.sightsage.BuildConfig
import com.example.sightsage.domain.model.AgentChatReply
import com.example.sightsage.domain.model.AgentDecision
import com.example.sightsage.domain.model.AgentDigitalHumanInfo
import com.example.sightsage.domain.model.AgentFacilityCandidate
import com.example.sightsage.domain.model.AgentFacilityInfo
import com.example.sightsage.domain.model.AgentLocationStatus
import com.example.sightsage.domain.model.AgentQueryAnalysis
import com.example.sightsage.domain.model.AgentRouteInfo
import com.example.sightsage.domain.model.AgentRouteOption
import com.example.sightsage.domain.model.AgentRoutePoint
import com.example.sightsage.domain.model.AgentRouteSegment
import com.example.sightsage.domain.model.AgentRouteStep
import com.example.sightsage.domain.model.AgentSource
import com.example.sightsage.domain.model.AgentToolResult
import com.example.sightsage.domain.model.AgentWeatherInfo
import com.example.sightsage.domain.model.AppLocationInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL

class AgentApiClient(
    private val baseUrl: String = BuildConfig.API_BASE_URL,
    private val tokenProvider: () -> String? = { null }
) {
    suspend fun sendMessage(
        sessionId: String,
        text: String,
        touristId: String?,
        location: AppLocationInfo?,
        searchMode: String
    ): ApiResult<AgentChatReply> = withContext(Dispatchers.IO) {
        runCatching {
            val payload = JSONObject().apply {
                put("session_id", sessionId)
                put("text", text)
                put("tourist_id", touristId ?: JSONObject.NULL)
                put("search_mode", searchMode)
                put("location_name", location?.displayName?.takeIf { it.isNotBlank() } ?: JSONObject.NULL)
                put("latitude", location?.latitude ?: JSONObject.NULL)
                put("longitude", location?.longitude ?: JSONObject.NULL)
                put(
                    "location",
                    location?.let {
                        JSONObject().apply {
                            put("province", it.province.ifBlank { JSONObject.NULL })
                            put("city", it.city.ifBlank { JSONObject.NULL })
                            put("district", it.district.ifBlank { JSONObject.NULL })
                            put("street", it.street.ifBlank { JSONObject.NULL })
                            put("poi", it.poi.ifBlank { JSONObject.NULL })
                            put("campus", it.poi.ifBlank { JSONObject.NULL })
                            put("full_address", it.fullAddress.ifBlank { JSONObject.NULL })
                            put("name", it.displayName.ifBlank { JSONObject.NULL })
                            put("lat", it.latitude ?: JSONObject.NULL)
                            put("lng", it.longitude ?: JSONObject.NULL)
                            put("coord_type", it.coordType.ifBlank { JSONObject.NULL })
                            put("source", it.source.ifBlank { JSONObject.NULL })
                            put("accuracy_m", it.accuracyM?.toDouble() ?: JSONObject.NULL)
                            put("timestamp", it.timestamp.ifBlank { JSONObject.NULL })
                        }
                    } ?: JSONObject.NULL
                )
            }

            val connection = (URL(baseUrl.trimEnd('/') + "/api/v1/agent/chat").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 10_000
                readTimeout = 18_000
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                tokenProvider()?.takeIf { it.isNotBlank() }?.let { setRequestProperty("Authorization", "Bearer $it") }
                outputStream.use { stream -> stream.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            }

            val statusCode = connection.responseCode
            val stream = if (statusCode in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.use { input -> BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText() }.orEmpty()

            if (statusCode in 200..299) ApiResult.Success(parseReply(JSONObject(body)))
            else ApiResult.Error(parseErrorMessage(body).ifBlank { "Request failed: $statusCode" })
        }.getOrElse { error ->
            ApiResult.Error(mapTransportError(error))
        }
    }

    private fun mapTransportError(error: Throwable): String {
        val message = error.message.orEmpty()
        if (error is SocketTimeoutException || message.contains("timeout", ignoreCase = true)) {
            return "地图请求超时了，请稍后重试，或者把起点和终点说得更具体一些。"
        }
        if (message.contains("failed to connect", ignoreCase = true) || message.contains("connection", ignoreCase = true)) {
            return "当前无法连接到智能体服务，请检查网络后再试。"
        }
        return message.ifBlank { "当前请求失败，请稍后重试。" }
    }

    private fun parseReply(json: JSONObject): AgentChatReply {
        return AgentChatReply(
            sessionId = json.optString("session_id"),
            answer = json.optString("answer"),
            sources = parseSources(json.optJSONArray("sources")),
            locationStatus = parseLocationStatus(json.optJSONObject("location_status")),
            facilityInfo = parseFacility(json.optJSONObject("facility_plan")),
            routeInfo = parseRoute(json.optJSONObject("route_plan")),
            weatherInfo = parseWeather(json.optJSONObject("weather")),
            digitalHuman = parseDigitalHuman(json.optJSONObject("digital_human")),
            decision = parseDecision(json.optJSONObject("decision")),
            queryAnalysis = parseQueryAnalysis(json.optJSONObject("query_analysis")),
            toolResults = parseToolResults(json.optJSONArray("tool_results")),
            assistantMode = json.optString("assistant_mode"),
            suggestions = parseStringList(json.optJSONArray("suggestions"))
        )
    }

    private fun parseSources(items: JSONArray?): List<AgentSource> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val item = items.optJSONObject(index) ?: continue
                add(
                    AgentSource(
                        source = item.optString("source"),
                        attractionName = item.optString("attraction_name"),
                        attractionType = item.optString("attraction_type"),
                        score = item.optDoubleOrNull("score"),
                        type = item.optString("type")
                    )
                )
            }
        }
    }

    private fun parseLocationStatus(item: JSONObject?): AgentLocationStatus {
        if (item == null) return AgentLocationStatus()
        return AgentLocationStatus(
            usable = item.optBoolean("usable"),
            quality = item.optString("quality"),
            message = item.optString("message"),
            lat = item.optDoubleOrNull("lat"),
            lng = item.optDoubleOrNull("lng"),
            displayName = item.optString("display_name"),
            searchAnchor = item.optString("search_anchor"),
            province = item.optString("province"),
            city = item.optString("city"),
            district = item.optString("district")
        )
    }

    private fun parseFacility(item: JSONObject?): AgentFacilityInfo? {
        if (item == null) return null
        val candidates = parseFacilityCandidates(
            item.optJSONArray("top_candidates") ?: item.optJSONArray("results")
        )
        val summary = item.optString("summary")
        if (summary.isBlank() && candidates.isEmpty()) return null
        val selectedIndex = item.optIntOrNull("selected_index")
            ?: item.optJSONObject("selected")?.optIntOrNull("index")
            ?: candidates.firstOrNull()?.index
            ?: 0
        return AgentFacilityInfo(
            summary = summary,
            searchType = item.optString("search_type"),
            displayLabel = item.optString("display_label"),
            searchAnchor = item.optString("search_anchor"),
            candidates = candidates,
            selectedIndex = selectedIndex
        )
    }

    private fun parseFacilityCandidates(items: JSONArray?): List<AgentFacilityCandidate> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val item = items.optJSONObject(index) ?: continue
                add(
                    AgentFacilityCandidate(
                        index = item.optIntOrNull("index") ?: index,
                        name = item.optString("name"),
                        address = item.optString("address"),
                        summary = item.optString("summary"),
                        distanceMeters = item.optIntOrNull("distance_meters"),
                        latitude = item.optDoubleOrNull("lat"),
                        longitude = item.optDoubleOrNull("lng"),
                        deepLinkAppUrl = item.optString("deeplink_app_url"),
                        source = item.optString("source")
                    )
                )
            }
        }
    }

    private fun parseRoute(item: JSONObject?): AgentRouteInfo? {
        if (item == null) return null
        val route = item.optJSONObject("route")
        val realRouteOptions = parseRouteOptions(route?.optJSONArray("real_route_options"))
        val routeOptions = realRouteOptions.ifEmpty { parseRouteOptions(route?.optJSONArray("route_options")) }
        val selectedOption = (
            route?.optJSONObject("selected_real_route")
                ?: route?.optJSONObject("selected_option")
            )?.let(::parseRouteOption)
        val selectedOptionIndex = selectedOption?.index
            ?: route?.optIntOrNull("selected_option_index")
            ?: routeOptions.firstOrNull()?.index
            ?: 0
        val steps = parseRouteSteps(route?.optJSONArray("steps"))
        val summary = listOf(
            item.optString("summary"),
            route?.optString("tts_tips").orEmpty(),
            selectedOption?.summary.orEmpty()
        ).firstOrNull { it.isNotBlank() }.orEmpty()
        if (summary.isBlank() && steps.isEmpty() && routeOptions.isEmpty() && route == null) return null

        val selectedRoute = selectedOption
            ?: routeOptions.firstOrNull { it.index == selectedOptionIndex }
            ?: routeOptions.firstOrNull()

        return AgentRouteInfo(
            summary = summary,
            origin = item.optString("location"),
            destination = item.optString("destination"),
            mode = route?.optString("selected_mode").orEmpty().ifBlank { route?.optString("mode").orEmpty() },
            distanceMeters = selectedRoute?.distanceMeters ?: route?.optIntOrNull("distance_meters"),
            durationSeconds = selectedRoute?.durationSeconds ?: route?.optIntOrNull("duration_seconds"),
            steps = selectedRoute?.steps?.takeIf { it.isNotEmpty() } ?: steps,
            deepLinkAppUrl = selectedRoute?.deepLinkAppUrl.orEmpty().ifBlank { route?.optString("deeplink_app_url").orEmpty() },
            options = routeOptions.ifEmpty { listOfNotNull(selectedOption) },
            selectedOptionIndex = selectedRoute?.index ?: selectedOptionIndex,
            alreadyArrived = route?.optBoolean("already_arrived") == true || item.optBoolean("already_arrived")
        )
    }

    private fun parseRouteOptions(items: JSONArray?): List<AgentRouteOption> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val option = items.optJSONObject(index)?.let(::parseRouteOption) ?: continue
                add(option)
            }
        }
    }

    private fun parseRouteOption(item: JSONObject): AgentRouteOption {
        return AgentRouteOption(
            index = item.optIntOrNull("index") ?: 0,
            mode = item.optString("mode"),
            displayLabel = item.optString("display_label"),
            summary = item.optString("summary"),
            distanceMeters = item.optIntOrNull("distance_meters"),
            durationSeconds = item.optIntOrNull("duration_seconds"),
            steps = parseRouteSteps(item.optJSONArray("steps")),
            deepLinkAppUrl = item.optString("deeplink_app_url"),
            price = item.opt("price")?.takeUnless { it == JSONObject.NULL }?.toString(),
            toll = item.opt("toll")?.takeUnless { it == JSONObject.NULL }?.toString(),
            source = item.optString("source"),
            isLive = item.optBoolean("is_live"),
            realRouteIndex = item.optIntOrNull("real_route_index"),
            realRouteScore = item.optDoubleOrNull("real_route_score"),
            realRouteReasons = parseStringList(item.optJSONArray("real_route_reasons")),
            walkDistanceMeters = item.optIntOrNull("walk_distance_meters"),
            transferCount = item.optIntOrNull("transfer_count"),
            polylinePoints = parseRoutePoints(item.optJSONArray("polyline_points")),
            routeSegments = parseRouteSegments(item.optJSONArray("route_segments"))
        )
    }

    private fun parseRouteSegments(items: JSONArray?): List<AgentRouteSegment> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val item = items.optJSONObject(index) ?: continue
                add(
                    AgentRouteSegment(
                        index = item.optIntOrNull("index") ?: index,
                        type = item.optString("type"),
                        mode = item.optString("mode"),
                        title = item.optString("title"),
                        instruction = item.optString("instruction"),
                        distanceMeters = item.optIntOrNull("distance_meters"),
                        durationSeconds = item.optIntOrNull("duration_seconds"),
                        busLine = item.optString("bus_line"),
                        startStation = item.optString("start_station"),
                        endStation = item.optString("end_station"),
                        stopCount = item.optIntOrNull("stop_count"),
                        polylinePoints = parseRoutePoints(item.optJSONArray("polyline_points"))
                    )
                )
            }
        }
    }

    private fun parseRoutePoints(items: JSONArray?): List<AgentRoutePoint> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val raw = items.opt(index)
                when (raw) {
                    is JSONArray -> {
                        val lat = raw.optDoubleOrNull(0)
                        val lng = raw.optDoubleOrNull(1)
                        if (lat != null && lng != null) add(AgentRoutePoint(lat, lng))
                    }
                    is JSONObject -> {
                        val lat = raw.optDoubleOrNull("lat") ?: raw.optDoubleOrNull("latitude")
                        val lng = raw.optDoubleOrNull("lng") ?: raw.optDoubleOrNull("longitude")
                        if (lat != null && lng != null) add(AgentRoutePoint(lat, lng))
                    }
                }
            }
        }
    }

    private fun parseRouteSteps(items: JSONArray?): List<AgentRouteStep> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val step = items.optJSONObject(index) ?: continue
                add(
                    AgentRouteStep(
                        roadName = step.optString("road_name").ifBlank { "路线段" },
                        distance = step.optInt("distance")
                    )
                )
            }
        }
    }

    private fun parseWeather(item: JSONObject?): AgentWeatherInfo? {
        if (item == null) return null
        val summary = item.optString("summary")
        val weatherText = item.optString("weather_text")
        val advice = item.optString("advice")
        if (summary.isBlank() && weatherText.isBlank() && advice.isBlank()) return null
        return AgentWeatherInfo(
            summary = summary,
            displayName = item.optString("display_name"),
            weatherText = weatherText,
            temperatureC = item.optDoubleOrNull("temperature_c"),
            windSpeedKmh = item.optDoubleOrNull("wind_speed_kmh"),
            advice = advice
        )
    }

    private fun parseDigitalHuman(item: JSONObject?): AgentDigitalHumanInfo {
        if (item == null) return AgentDigitalHumanInfo()
        return AgentDigitalHumanInfo(
            enabled = item.optBoolean("enabled"),
            status = item.optString("status", "reserved"),
            voiceText = item.optString("voice_text"),
            expression = item.optString("expression", "friendly"),
            gesture = item.optString("gesture", "guide"),
            voiceStyle = item.optString("voice_style", "warm")
        )
    }

    private fun parseDecision(item: JSONObject?): AgentDecision {
        if (item == null) return AgentDecision()
        return AgentDecision(
            intent = item.optString("intent"),
            tools = parseStringList(item.optJSONArray("tools")),
            fallbackTools = parseStringList(item.optJSONArray("fallback_tools")),
            searchMode = item.optString("search_mode", "auto")
        )
    }

    private fun parseQueryAnalysis(item: JSONObject?): AgentQueryAnalysis? {
        if (item == null) return null
        return AgentQueryAnalysis(
            originalQuestion = item.optString("original_question"),
            normalizedQuestion = item.optString("normalized_question"),
            effectiveQuestion = item.optString("effective_question"),
            searchQueries = parseStringList(item.optJSONArray("search_queries")),
            intentHint = item.optString("intent_hint"),
            model = item.optString("model"),
            strategy = item.optString("strategy")
        )
    }

    private fun parseToolResults(items: JSONArray?): List<AgentToolResult> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val item = items.optJSONObject(index) ?: continue
                add(
                    AgentToolResult(
                        tool = item.optString("tool"),
                        ok = item.optBoolean("ok"),
                        message = item.optString("message"),
                        dataSummary = item.optJSONObject("data")?.toString().orEmpty()
                    )
                )
            }
        }
    }

    private fun parseStringList(items: JSONArray?): List<String> {
        if (items == null) return emptyList()
        return buildList {
            for (index in 0 until items.length()) {
                val value = items.optString(index)
                if (value.isNotBlank()) add(value)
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

private fun JSONObject.optDoubleOrNull(key: String): Double? {
    if (isNull(key) || !has(key)) return null
    return optDouble(key)
}

private fun JSONObject.optIntOrNull(key: String): Int? {
    if (isNull(key) || !has(key)) return null
    return optInt(key)
}

private fun JSONArray.optDoubleOrNull(index: Int): Double? {
    if (isNull(index)) return null
    return optDouble(index)
}
