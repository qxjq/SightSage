@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Send
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.example.sightsage.avatar.XunfeiAndroidAvatarController
import com.example.sightsage.avatar.XunfeiAndroidAvatarPreview
import com.example.sightsage.avatar.XunfeiAvatarConfig
import com.example.sightsage.domain.model.AgentChatMessage
import kotlin.math.roundToInt

@Composable
fun FloatingGuideBubble(
    onClick: () -> Unit,
    offsetX: Float,
    offsetY: Float,
    onOffsetChange: (Float, Float) -> Unit,
    modifier: Modifier = Modifier
) {
    val density = LocalDensity.current
    val configuration = LocalConfiguration.current
    val screenWidthPx = with(density) { configuration.screenWidthDp.dp.toPx() }
    val screenHeightPx = with(density) { configuration.screenHeightDp.dp.toPx() }
    val bubbleSizePx = with(density) { 66.dp.toPx() }
    val latestOffsetX by rememberUpdatedState(offsetX)
    val latestOffsetY by rememberUpdatedState(offsetY)
    val latestOnOffsetChange by rememberUpdatedState(onOffsetChange)

    Box(
        modifier = modifier
            .offset { IntOffset(offsetX.roundToInt(), offsetY.roundToInt()) }
            .pointerInput(screenWidthPx, screenHeightPx) {
                var dragStartX = 0f
                var dragStartY = 0f
                var dragDeltaX = 0f
                var dragDeltaY = 0f
                detectDragGesturesAfterLongPress(
                    onDragStart = { _ ->
                        dragStartX = latestOffsetX
                        dragStartY = latestOffsetY
                        dragDeltaX = 0f
                        dragDeltaY = 0f
                    },
                    onDrag = { change, dragAmount ->
                        change.consume()
                        dragDeltaX += dragAmount.x
                        dragDeltaY += dragAmount.y
                        latestOnOffsetChange(dragStartX + dragDeltaX, dragStartY + dragDeltaY)
                    },
                    onDragEnd = {
                        val leftEdge = -(screenWidthPx - bubbleSizePx)
                        val finalX = dragStartX + dragDeltaX
                        val finalY = dragStartY + dragDeltaY
                        val snappedX = if (finalX < leftEdge / 2f) leftEdge else 0f
                        val snappedY = finalY.coerceIn(-screenHeightPx * 0.72f, 0f)
                        latestOnOffsetChange(snappedX, snappedY)
                    }
                )
            }
    ) {
        Surface(
            modifier = Modifier
                .size(66.dp)
                .clip(CircleShape)
                .border(2.dp, MaterialTheme.colorScheme.surface, CircleShape)
                .clickable(onClick = onClick),
            shape = CircleShape,
            color = Color(0xFFF4E7D0),
            shadowElevation = 12.dp
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(
                        Brush.linearGradient(
                            listOf(Color(0xFFE8D1AC), Color(0xFFD8B777))
                        )
                    ),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    "灵",
                    color = Color(0xFF4A3521),
                    fontFamily = FontFamily.Serif,
                    fontWeight = FontWeight.Bold,
                    fontSize = 28.sp
                )
            }
        }
        Box(
            modifier = Modifier
                .size(15.dp)
                .align(Alignment.BottomEnd)
                .background(Color(0xFF3C9A63), CircleShape)
                .border(2.dp, MaterialTheme.colorScheme.surface, CircleShape)
        )
        Surface(
            modifier = Modifier
                .align(Alignment.TopStart)
                .padding(top = 42.dp),
            color = MaterialTheme.colorScheme.surface.copy(alpha = 0.95f),
            shape = RoundedCornerShape(999.dp),
            shadowElevation = 2.dp
        ) {
            Text(
                "小灵",
                modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.primary
            )
        }
    }
}

@Composable
fun GuideAvatarSheet(
    config: XunfeiAvatarConfig,
    qaMessages: List<AgentChatMessage>,
    qaInput: String,
    qaLoading: Boolean,
    onInputChange: (String) -> Unit,
    onSend: () -> Unit,
    onSuggestionClick: (String) -> Unit,
    onDismiss: () -> Unit,
    onOpenFull: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var avatarController by remember { mutableStateOf<XunfeiAndroidAvatarController?>(null) }
    var lastSpokenId by remember { mutableStateOf(qaMessages.lastOrNull { !it.fromUser }?.id) }
    var controllerReadyToken by remember { mutableIntStateOf(0) }
    val lastAssistant = remember(qaMessages) {
        qaMessages.lastOrNull { !it.fromUser }
    }
    LaunchedEffect(qaLoading, lastAssistant?.id, lastAssistant?.text, controllerReadyToken) {
        if (!qaLoading) {
            val message = lastAssistant
            if (message != null &&
                message.text.isNotBlank() &&
                message.text != "..." &&
                message.id != lastSpokenId
            ) {
                lastSpokenId = message.id
                avatarController?.speak(message.text)
            }
        }
    }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheetState) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .fillMaxHeight(0.92f)
                .padding(horizontal = 16.dp)
                .padding(bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("小灵 · 数字人导游", style = MaterialTheme.typography.titleLarge)
                    Text(
                        if (config.isConfigured) "随时问我景点、路线和吃喝玩乐" else "数字人凭证尚未配置",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Surface(color = Color(0xFFE7F3EB), shape = RoundedCornerShape(999.dp)) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Box(Modifier.size(7.dp).background(Color(0xFF3C9A63), CircleShape))
                        Text("在线", style = MaterialTheme.typography.labelSmall, color = Color(0xFF2F6B52))
                    }
                }
            }

            if (config.isConfigured) {
                XunfeiAndroidAvatarPreview(
                    config = config,
                    onControllerReady = { controller ->
                        avatarController = controller
                        if (controller != null) controllerReadyToken += 1
                    },
                    modifier = Modifier
                        .width(230.dp)
                        .height(408.dp)
                        .align(Alignment.CenterHorizontally)
                        .clip(RoundedCornerShape(24.dp))
                )
            } else {
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(200.dp),
                    shape = RoundedCornerShape(24.dp),
                    color = Color(0xFF0B1220)
                ) {
                    Column(
                        modifier = Modifier.fillMaxSize().padding(24.dp),
                        verticalArrangement = Arrangement.Center,
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Icon(Icons.Filled.AutoAwesome, contentDescription = null, tint = Color(0xFFD8B777), modifier = Modifier.size(40.dp))
                        Spacer(Modifier.height(12.dp))
                        Text(
                            "填写 local.properties 的 XFYUN_AVATAR_* 后，小灵会在这里出现。",
                            color = Color.White,
                            style = MaterialTheme.typography.bodyMedium
                        )
                    }
                }
            }

            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(listOf("象鼻山怎么玩", "给我介绍一下七星景区", "桂林今天天气怎么样")) { question ->
                    Surface(
                        modifier = Modifier.clickable { onSuggestionClick(question) },
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                        shape = RoundedCornerShape(999.dp)
                    ) {
                        Text(
                            question,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }

            LazyColumn(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                if (qaMessages.isEmpty()) {
                    item {
                        Text(
                            "你好，我是小灵。想去哪儿玩、怎么走、吃什么，都可以问我。",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
                items(qaMessages.takeLast(30), key = { it.id }) { message ->
                    AvatarChatBubble(message)
                }
                if (qaLoading) {
                    item {
                        Text(
                            "小灵正在思考…",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Surface(
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(999.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.28f))
                ) {
                    BasicTextField(
                        value = qaInput,
                        onValueChange = onInputChange,
                        singleLine = true,
                        textStyle = MaterialTheme.typography.bodyMedium.copy(color = MaterialTheme.colorScheme.onSurface),
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 13.dp),
                        decorationBox = { innerTextField ->
                            if (qaInput.isEmpty()) {
                                Text(
                                    "问小灵景点、路线、美食…",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                            innerTextField()
                        }
                    )
                }
                Surface(
                    modifier = Modifier
                        .size(46.dp)
                        .clip(CircleShape)
                        .clickable(enabled = qaInput.isNotBlank() && !qaLoading, onClick = onSend),
                    color = MaterialTheme.colorScheme.primary,
                    shape = CircleShape
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Send, contentDescription = "发送", tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                TextButton(onClick = onDismiss) { Text("稍后再聊") }
                TextButton(onClick = onOpenFull) { Text("完整对话") }
            }
        }
    }
}

@Composable
private fun AvatarChatBubble(message: AgentChatMessage) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (message.fromUser) Arrangement.End else Arrangement.Start
    ) {
        Surface(
            modifier = Modifier.widthIn(max = 280.dp),
            color = if (message.fromUser) {
                MaterialTheme.colorScheme.primary
            } else {
                MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f)
            },
            shape = RoundedCornerShape(
                topStart = 16.dp,
                topEnd = 16.dp,
                bottomStart = if (message.fromUser) 16.dp else 4.dp,
                bottomEnd = if (message.fromUser) 4.dp else 16.dp
            )
        ) {
            Text(
                text = message.text,
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                style = MaterialTheme.typography.bodySmall,
                color = if (message.fromUser) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface
            )
        }
    }
}