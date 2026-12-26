package com.example.sightsage.avatar

import com.example.sightsage.BuildConfig

data class XunfeiAvatarConfig(
    val appId: String,
    val apiKey: String,
    val apiSecret: String,
    val serverUrl: String,
    val sceneId: String,
    val avatarId: String,
    val ttsVcn: String
) {
    val isConfigured: Boolean
        get() = appId.isNotBlank() &&
            apiKey.isNotBlank() &&
            apiSecret.isNotBlank() &&
            sceneId.isNotBlank() &&
            avatarId.isNotBlank()

    companion object {
        fun fromBuildConfig(): XunfeiAvatarConfig {
            return XunfeiAvatarConfig(
                appId = BuildConfig.XFYUN_AVATAR_APP_ID.trim(),
                apiKey = BuildConfig.XFYUN_AVATAR_API_KEY.trim(),
                apiSecret = BuildConfig.XFYUN_AVATAR_API_SECRET.trim(),
                serverUrl = BuildConfig.XFYUN_AVATAR_SERVER_URL.trim()
                    .ifBlank { "wss://avatar.cn-huadong-1.xf-yun.com/v1/interact" },
                sceneId = BuildConfig.XFYUN_AVATAR_SCENE_ID.trim(),
                avatarId = BuildConfig.XFYUN_AVATAR_ID.trim(),
                ttsVcn = BuildConfig.XFYUN_AVATAR_TTS_VCN.trim()
                    .ifBlank { "x4_lingxiaoying_assist" }
            )
        }
    }
}