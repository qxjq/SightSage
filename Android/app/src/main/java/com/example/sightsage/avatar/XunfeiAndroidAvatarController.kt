package com.example.sightsage.avatar

import android.content.Context
import android.widget.FrameLayout
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.iflytek.avalibrary.AvatarPlatform
import com.iflytek.avalibrary.AvatarPlatformConfig
import com.iflytek.avalibrary.AvatarPlayController
import com.iflytek.avalibrary.IAvatarListener
import com.iflytek.avalibrary.constant.enums.AlphaRenderMode
import com.iflytek.avalibrary.params.AvatarParams
import com.iflytek.avalibrary.videoplayer.params.StreamPlayerParams
import com.iflytek.avalibrary.videoplayer.rt.StreamPlayerFactory
import com.iflytek.avalibrary.videoplayer.rt.interfaces.IStreamPlayer
import com.iflytek.ys.core.log.LogLevel

class XunfeiAndroidAvatarController(
    private val context: Context,
    private val config: XunfeiAvatarConfig,
    private val onStatus: (String) -> Unit,
) {
    private var controller: AvatarPlayController? = null
    private var player: IStreamPlayer? = null
    private var ready = false
    private var pendingText: String? = null

    fun attach(container: FrameLayout) {
        if (!AvatarPlatform.isInitSuccess()) {
            val platformConfig = AvatarPlatformConfig.Builder()
                .setAppId(config.appId)
                .setApikey(config.apiKey)
                .setApiSecret(config.apiSecret)
                .setServerUrl(config.serverUrl)
                .setUid("sightsage-user")
                .setUseInnerUI(false)
                .setParseAvaData(true)
                .setLogLevel(LogLevel.DEBUG)
                .build()
            AvatarPlatform.initialize(context, platformConfig) { code, message ->
                android.util.Log.d("XunfeiSdk", "init code=$code message=$message")
                if (code == "0" || code == "200") {
                    startController(container)
                } else {
                    onStatus("数字人初始化失败：$message")
                }
            }
        } else {
            startController(container)
        }
    }

    private fun startController(container: FrameLayout) {
        val playController = AvatarPlatform.getController()
        val streamPlayer = StreamPlayerFactory.createPlayer(context, "xrtc")
        val playerParams = StreamPlayerParams().apply {
            setVideoWidth(720)
            setVideoHeight(1280)
            setCenterInParent(false)
            setBgAlpha(true)
            setAlphaRenderMode(AlphaRenderMode.V2)
        }
        streamPlayer.setPlayerParams(playerParams)
        streamPlayer.setRenderArea(container)
        playController.addAvatarListener(object : IAvatarListener {
            override fun onResult(result: String?, data: ByteArray?, extra: String?) = Unit
            override fun onEvent(event: String?, extra: String?) = Unit
            override fun onError(error: String?, code: String?, message: String?) {
                android.util.Log.e("XunfeiSdk", "onError error=$error code=$code message=$message")
                onStatus("数字人错误：${message ?: error ?: code ?: "未知"}")
            }
        })

        val avatar = AvatarParams.Avatar().apply {
            setAvatarId(config.avatarId)
            setWidth(720)
            setHeight(1280)
            setBgType("transparent")
            setStream(AvatarParams.Stream().apply {
                setProtocol("xrtc")
                setFps(25)
                setBitrate(2000)
                setAlpha(1)
            })
        }
        val params = AvatarParams().apply {
            setAvatar(avatar)
            setTTS(AvatarParams.TTS().apply { setVcn(config.ttsVcn) })
            setScene(AvatarParams.Scene().apply { setSceneId(config.sceneId) })
            setDispatch(AvatarParams.Dispatch().apply { setInteractiveMode(0) })
        }
        playController.setGlobalParams(params)
        playController.setStreamPlayer(streamPlayer)
        controller = playController
        player = streamPlayer
        ready = true
        pendingText?.let { text ->
            pendingText = null
            playController.writeText(text)
        }
        playController.start()
    }

    fun speak(text: String) {
        val clean = text.trim()
        if (clean.isBlank()) return
        val playController = controller
        if (ready && playController != null) {
            playController.writeText(clean)
        } else {
            pendingText = clean
        }
    }

    fun release() {
        ready = false
        controller?.stop()
        controller = null
        player?.stopPlay(true)
        player = null
    }
}

@Composable
fun XunfeiAndroidAvatarPreview(
    config: XunfeiAvatarConfig,
    modifier: Modifier = Modifier,
    onControllerReady: (XunfeiAndroidAvatarController?) -> Unit = {},
) {
    var status by remember { mutableStateOf("") }
    val latestOnControllerReady by rememberUpdatedState(onControllerReady)
    var controllerRef by remember { mutableStateOf<XunfeiAndroidAvatarController?>(null) }

    Box(modifier = modifier) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                FrameLayout(ctx).apply {
                    setBackgroundColor(android.graphics.Color.TRANSPARENT)
                    val controller = XunfeiAndroidAvatarController(ctx, config) { status = it }
                    controllerRef = controller
                    post { controller.attach(this) }
                    latestOnControllerReady(controller)
                }
            },
        )
        if (status.isNotBlank()) {
            Text(
                status,
                modifier = Modifier.align(Alignment.BottomCenter).padding(10.dp),
                color = Color.White,
                style = MaterialTheme.typography.labelSmall,
            )
        }
    }

    DisposableEffect(Unit) {
        onDispose {
            controllerRef?.release()
            controllerRef = null
            latestOnControllerReady(null)
        }
    }
}
