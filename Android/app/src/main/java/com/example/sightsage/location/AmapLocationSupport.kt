package com.example.sightsage.location

import com.amap.api.location.AMapLocation
import com.amap.api.location.AMapLocationClientOption
import com.example.sightsage.domain.model.AppLocationInfo
import java.time.Instant
import kotlin.math.abs

fun buildAmapLocationOption(singleShot: Boolean): AMapLocationClientOption {
    return AMapLocationClientOption().apply {
        setLocationMode(AMapLocationClientOption.AMapLocationMode.Hight_Accuracy)
        setNeedAddress(true)
        setMockEnable(false)
        setHttpTimeOut(15_000L)
        setLocationCacheEnable(true)
        setGpsFirst(false)
        if (singleShot) {
            setOnceLocation(true)
            setOnceLocationLatest(false)
        } else {
            setOnceLocation(false)
            setInterval(3_000L)
        }
    }
}

fun isReliableLocation(location: AMapLocation): Boolean {
    if (location.errorCode != 0) return false
    return isPlausibleCoordinate(location) &&
        isInsideChinaBounds(location) &&
        location.accuracy in 0f..500f
}

fun isFallbackLocation(location: AMapLocation): Boolean {
    if (location.errorCode != 0) return false
    return isPlausibleCoordinate(location) &&
        isInsideChinaBounds(location) &&
        location.accuracy in 0f..1500f
}

fun locationRank(location: AMapLocation): Int {
    return when (location.locationType) {
        AMapLocation.LOCATION_TYPE_GPS -> 4
        AMapLocation.LOCATION_TYPE_CELL, AMapLocation.LOCATION_TYPE_WIFI -> 3
        AMapLocation.LOCATION_TYPE_LAST_LOCATION_CACHE,
        AMapLocation.LOCATION_TYPE_FIX_CACHE,
        AMapLocation.LOCATION_TYPE_OFFLINE -> 2
        else -> 1
    }
}

fun resolveLocationTitle(location: AMapLocation): String {
    val streetLevel = listOfNotNull(
        location.district?.takeIf { it.isNotBlank() },
        location.street?.takeIf { it.isNotBlank() },
        location.streetNum?.takeIf { it.isNotBlank() }
    ).joinToString(" ")

    return streetLevel.takeIf { it.isNotBlank() }
        ?: location.poiName?.takeIf { it.isNotBlank() }
        ?: listOfNotNull(location.city, location.district).joinToString(" ").takeIf { it.isNotBlank() }
        ?: location.address?.takeIf { it.isNotBlank() }
        ?: ""
}

fun resolveLocationInfo(location: AMapLocation): AppLocationInfo {
    val province = location.province.orEmpty().trim()
    val city = location.city.orEmpty().trim()
    val district = location.district.orEmpty().trim()
    val street = listOfNotNull(
        location.street?.takeIf { it.isNotBlank() },
        location.streetNum?.takeIf { it.isNotBlank() }
    ).joinToString(" ").trim()
    val poi = location.poiName.orEmpty().trim()
    val fullAddress = location.address.orEmpty().trim().ifBlank {
        listOf(province, city, district, street, poi)
            .filter { it.isNotBlank() }
            .joinToString(" ")
    }
    val displayName = listOf(poi, district, street)
        .filter { it.isNotBlank() }
        .joinToString(" ")
        .ifBlank { resolveLocationTitle(location) }
        .ifBlank { fullAddress }
        .ifBlank { listOf(city, district).filter { it.isNotBlank() }.joinToString(" ") }

    return AppLocationInfo(
        province = province,
        city = city,
        district = district,
        street = street,
        poi = poi,
        fullAddress = fullAddress,
        latitude = location.latitude.takeIf { !it.isNaN() },
        longitude = location.longitude.takeIf { !it.isNaN() },
        coordType = "gcj02",
        source = "amap_sdk",
        accuracyM = location.accuracy.takeIf { it > 0f },
        timestamp = Instant.now().toString(),
        displayName = displayName
    )
}

fun locationSourceLabel(locationType: Int): String {
    return when (locationType) {
        AMapLocation.LOCATION_TYPE_GPS -> "GPS"
        AMapLocation.LOCATION_TYPE_WIFI -> "WiFi 定位"
        AMapLocation.LOCATION_TYPE_CELL -> "基站定位"
        AMapLocation.LOCATION_TYPE_OFFLINE -> "离线定位"
        AMapLocation.LOCATION_TYPE_FIX_CACHE -> "缓存定位"
        AMapLocation.LOCATION_TYPE_LAST_LOCATION_CACHE -> "前次定位"
        else -> "基础定位"
    }
}

private fun isPlausibleCoordinate(location: AMapLocation): Boolean {
    val latitude = location.latitude
    val longitude = location.longitude
    return latitude in -90.0..90.0 &&
        longitude in -180.0..180.0 &&
        !(abs(latitude) < 0.0001 && abs(longitude) < 0.0001)
}

private fun isInsideChinaBounds(location: AMapLocation): Boolean {
    val latitude = location.latitude
    val longitude = location.longitude
    return latitude in 3.0..54.5 && longitude in 73.0..136.0
}