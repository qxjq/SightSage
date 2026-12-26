package com.example.sightsage.ui.model

import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.vector.ImageVector

@Immutable
data class AppTab(
    val key: String,
    val label: String,
    val icon: ImageVector
)
