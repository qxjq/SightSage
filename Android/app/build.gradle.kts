import java.io.FileInputStream
import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

fun quoteGradleString(value: String): String {
    return "\"" + value
        .replace("\\", "\\\\")
        .replace("\"", "\\\"") + "\""
}

val localProperties = Properties().apply {
    val file = rootProject.file("local.properties")
    if (file.exists()) {
        FileInputStream(file).use { load(it) }
    }
}

val apiBaseUrl = ((findProperty("API_BASE_URL") as String?) ?: localProperties.getProperty("API_BASE_URL") ?: "http://10.0.2.2:8000").trim()
val amapAndroidKey = ((findProperty("AMAP_ANDROID_KEY") as String?) ?: localProperties.getProperty("AMAP_ANDROID_KEY") ?: "").trim()
val duixModelName = ((findProperty("duixModelName") as String?) ?: localProperties.getProperty("duixModelName") ?: "Lily").trim()
val xfyunAvatarAppId = ((findProperty("XFYUN_AVATAR_APP_ID") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_APP_ID") ?: "").trim()
val xfyunAvatarApiKey = ((findProperty("XFYUN_AVATAR_API_KEY") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_API_KEY") ?: "").trim()
val xfyunAvatarApiSecret = ((findProperty("XFYUN_AVATAR_API_SECRET") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_API_SECRET") ?: "").trim()
val xfyunAvatarSceneId = ((findProperty("XFYUN_AVATAR_SCENE_ID") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_SCENE_ID") ?: "").trim()
val xfyunAvatarId = ((findProperty("XFYUN_AVATAR_ID") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_ID") ?: "").trim()
val xfyunAvatarServerUrl = ((findProperty("XFYUN_AVATAR_SERVER_URL") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_SERVER_URL") ?: "wss://avatar.cn-huadong-1.xf-yun.com/v1/interact").trim()
val xfyunAvatarTtsVcn = ((findProperty("XFYUN_AVATAR_TTS_VCN") as String?) ?: localProperties.getProperty("XFYUN_AVATAR_TTS_VCN") ?: "x4_lingxiaoying_assist").trim()

android {
    namespace = "com.example.sightsage"
    compileSdk {
        version = release(36) {
            minorApiLevel = 1
        }
    }

    defaultConfig {
        applicationId = "com.example.sightsage"
        minSdk = 24
        targetSdk = 36
        versionCode = 3
        versionName = "1.0-local-duix-ipfix"
        manifestPlaceholders["AMAP_ANDROID_KEY"] = amapAndroidKey

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        buildConfigField("String", "API_BASE_URL", quoteGradleString(apiBaseUrl))
        buildConfigField("String", "DUIX_MODEL_NAME", quoteGradleString(duixModelName.ifBlank { "Lily" }))
        buildConfigField("String", "XFYUN_AVATAR_APP_ID", quoteGradleString(xfyunAvatarAppId))
        buildConfigField("String", "XFYUN_AVATAR_API_KEY", quoteGradleString(xfyunAvatarApiKey))
        buildConfigField("String", "XFYUN_AVATAR_API_SECRET", quoteGradleString(xfyunAvatarApiSecret))
        buildConfigField("String", "XFYUN_AVATAR_SCENE_ID", quoteGradleString(xfyunAvatarSceneId))
        buildConfigField("String", "XFYUN_AVATAR_ID", quoteGradleString(xfyunAvatarId))
        buildConfigField("String", "XFYUN_AVATAR_SERVER_URL", quoteGradleString(xfyunAvatarServerUrl))
        buildConfigField("String", "XFYUN_AVATAR_TTS_VCN", quoteGradleString(xfyunAvatarTtsVcn))

    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
        jniLibs {
            keepDebugSymbols += setOf(
                "**/libc++_shared.so",
                "**/libtiny_magic.so"
            )
        }
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation("androidx.webkit:webkit:1.12.1")
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation(libs.androidx.lifecycle.viewmodel.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.datastore.preferences)
    implementation("androidx.compose.material:material-icons-extended")
    implementation("com.airbnb.android:lottie-compose:6.4.0")
    implementation("com.airbnb.android:lottie:6.4.0")
    implementation(files("libs/avatar_android_sdk_v3.2.7_1127/avatar-core-v3.2.7.aar"))
    implementation(files("libs/avatar_android_sdk_v3.2.7_1127/xrtc/xrtcsdk-5.2024.3.0_00_hotfix1.aar"))
    testImplementation(libs.junit)
    androidTestImplementation(libs.androidx.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    debugImplementation(libs.androidx.compose.ui.tooling)
    debugImplementation(libs.androidx.compose.ui.test.manifest)

    implementation(
        fileTree(
            mapOf(
                "dir" to "libs",
                "include" to listOf("*.jar", "*.aar")
            )
        )
    )

    implementation("org.eclipse.paho:org.eclipse.paho.client.mqttv3:1.2.5")
    implementation("androidx.localbroadcastmanager:localbroadcastmanager:1.0.0")
    implementation("com.amap.api:3dmap:10.0.600")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.auth0:java-jwt:3.18.1")
}

