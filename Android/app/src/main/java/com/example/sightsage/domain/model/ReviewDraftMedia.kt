package com.example.sightsage.domain.model

import androidx.compose.runtime.Immutable

@Immutable
data class ReviewDraftMedia(
    val uri: String,
    val mimeType: String,
    val displayName: String,
    val mediaType: String
) {
    val isImage: Boolean
        get() = mediaType == IMAGE

    val isVideo: Boolean
        get() = mediaType == VIDEO

    companion object {
        const val IMAGE = "image"
        const val VIDEO = "video"
    }
}
