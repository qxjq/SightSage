package com.example.sightsage.domain.model

data class AppLocationInfo(
    val province: String = "",
    val city: String = "",
    val district: String = "",
    val street: String = "",
    val poi: String = "",
    val fullAddress: String = "",
    val latitude: Double? = null,
    val longitude: Double? = null,
    val coordType: String = "",
    val source: String = "",
    val accuracyM: Float? = null,
    val timestamp: String = "",
    val displayName: String = ""
)
