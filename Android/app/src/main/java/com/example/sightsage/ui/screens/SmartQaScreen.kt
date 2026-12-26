@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.screens

import android.content.Intent
import android.net.Uri
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.sightsage.domain.model.AgentChatMessage
import com.example.sightsage.domain.model.AgentFacilityCandidate
import com.example.sightsage.domain.model.AgentFacilityInfo
import com.example.sightsage.domain.model.AgentRouteInfo
import com.example.sightsage.domain.model.AgentRouteOption
import com.example.sightsage.presentation.state.AppUiState
import com.example.sightsage.presentation.strings.AppStrings
import com.example.sightsage.ui.components.AppIconButton
import com.example.sightsage.ui.components.PageScaffold
import com.example.sightsage.ui.components.ScreenBackground

@Composable
fun SmartQaScreen(
    onMenuClick: () -> Unit,
    strings: AppStrings,
    uiState: AppUiState,
    onInputChange: (String) -> Unit,
    onSend: () -> Unit,
    onSuggestionClick: (String) -> Unit,
    onOpenRoutePlan: (AgentRouteInfo, Int?) -> Unit,
    onOpenFacilityRoute: (AgentFacilityInfo, AgentFacilityCandidate) -> Unit,
    onToggleSearchMode: () -> Unit,
    onClearError: () -> Unit,
    bottomBar: @Composable () -> Unit
) {
    var isVoiceMode by rememberSaveable { mutableStateOf(false) }
    PageScaffold(
        title = strings.qaTab,
        onMenuClick = onMenuClick,
        bottomBar = {
            Column(modifier = Modifier.fillMaxWidth()) {
                if (isVoiceMode) {
                    Surface(
                        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.95f),
                        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
                        shadowElevation = 24.dp,
                        modifier = Modifier
                            .fillMaxWidth()
                            .border(
                                1.dp,
                                MaterialTheme.colorScheme.outline.copy(alpha = 0.1f),
                                RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
                            )
                    ) {
                        Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 14.dp)) {
                            VoiceInteractionUI(
                                strings = strings,
                                onModeSwitch = { isVoiceMode = false }
                            )
                        }
                    }
                } else {
                    BottomInputBar(
                        value = uiState.qaInput,
                        onValueChange = {
                            onInputChange(it)
                            if (uiState.qaErrorMessage != null) {
                                onClearError()
                            }
                        },
                        placeholder = strings.inputPlaceholder,
                        isSending = uiState.qaLoading,
                        searchMode = uiState.qaSearchMode,
                        onSend = onSend,
                        onVoiceClick = { isVoiceMode = true },
                        onToggleSearchMode = onToggleSearchMode
                    )
                }

                bottomBar()
            }
        }
    ) { padding ->
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(top = padding.calculateTopPadding())
            ) {
                ImmersiveHeroSection(
                    strings = strings,
                    isThinking = uiState.qaLoading,
                    isVoiceActive = isVoiceMode,
                    searchMode = uiState.qaSearchMode,
                    currentLocationName = uiState.currentLocationName,
                    locationStatusMessage = if (uiState.currentLocationName.isNotBlank()) {
                        "定位来源：高德地图"
                    } else {
                        ""
                    }
                )

                if (!uiState.qaErrorMessage.isNullOrBlank()) {
                    ErrorCard(
                        message = uiState.qaErrorMessage,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp)
                    )
                }

                Spacer(modifier = Modifier.height(8.dp))

                if (uiState.qaMessages.isEmpty()) {
                    EmptyConversationState(
                        onSuggestionClick = onSuggestionClick,
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxWidth()
                    )
                } else {
                    LazyColumn(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxWidth(),
                        contentPadding = PaddingValues(
                            top = 6.dp,
                            bottom = padding.calculateBottomPadding() + 20.dp
                        ),
                        reverseLayout = true,
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        items(
                            items = uiState.qaMessages.asReversed(),
                            key = { it.id }
                        ) { item ->
                            ChatBubble(
                                item = item,
                                onSuggestionClick = onSuggestionClick,
                                onOpenRoutePlan = onOpenRoutePlan,
                                onOpenFacilityRoute = onOpenFacilityRoute
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun BottomInputBar(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    isSending: Boolean,
    searchMode: String,
    onSend: () -> Unit,
    onVoiceClick: () -> Unit,
    onToggleSearchMode: () -> Unit
) {
    val containerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.96f)
    val contentColor = MaterialTheme.colorScheme.onSurface
    val webSearchEnabled = searchMode == "web_search"

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 8.dp)
            .background(containerColor, RoundedCornerShape(24.dp))
            .border(1.5.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.45f), RoundedCornerShape(24.dp))
            .padding(horizontal = 10.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Surface(
            modifier = Modifier
                .size(40.dp)
                .clip(CircleShape)
                .clickable(
                    onClick = onVoiceClick,
                    interactionSource = remember { MutableInteractionSource() },
                    indication = ripple(bounded = false, radius = 22.dp)
                ),
            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
            shape = CircleShape,
            tonalElevation = 0.dp
        ) {
            Box(contentAlignment = Alignment.Center) {
                Text(text = "\uD83C\uDFA4", fontSize = 18.sp, color = contentColor)
            }
        }

        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier
                .weight(1f)
                .height(52.dp),
            placeholder = { Text(placeholder, style = MaterialTheme.typography.bodyMedium) },
            textStyle = MaterialTheme.typography.bodyMedium,
            singleLine = true,
            shape = RoundedCornerShape(22.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = Color.Transparent,
                unfocusedBorderColor = Color.Transparent,
                focusedContainerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                unfocusedContainerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                focusedTextColor = contentColor,
                unfocusedTextColor = contentColor,
                focusedPlaceholderColor = MaterialTheme.colorScheme.onSurfaceVariant,
                unfocusedPlaceholderColor = MaterialTheme.colorScheme.onSurfaceVariant
            )
        )

        Surface(
            modifier = Modifier
                .clip(RoundedCornerShape(18.dp))
                .clickable(
                    onClick = onToggleSearchMode,
                    interactionSource = remember { MutableInteractionSource() },
                    indication = ripple(bounded = true)
                ),
            color = if (webSearchEnabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
            shape = RoundedCornerShape(18.dp),
            tonalElevation = 0.dp
        ) {
            Text(
                text = "联网搜索",
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 9.dp),
                style = MaterialTheme.typography.labelMedium,
                color = if (webSearchEnabled) MaterialTheme.colorScheme.onPrimary else contentColor,
                fontWeight = FontWeight.SemiBold
            )
        }

        val canSend = value.isNotBlank() && !isSending
        Surface(
            modifier = Modifier
                .size(40.dp)
                .clip(CircleShape)
                .clickable(
                    enabled = canSend,
                    onClick = onSend,
                    interactionSource = remember { MutableInteractionSource() },
                    indication = ripple(bounded = false, radius = 22.dp)
                ),
            color = if (canSend) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
            shape = CircleShape,
            tonalElevation = 0.dp
        ) {
            Box(contentAlignment = Alignment.Center) {
                Text(
                    text = if (isSending) "..." else "\u27A4",
                    fontSize = 18.sp,
                    color = if (canSend) MaterialTheme.colorScheme.onPrimary else contentColor.copy(alpha = 0.45f),
                    fontWeight = FontWeight.Black
                )
            }
        }
    }
}

@Composable
private fun ImmersiveHeroSection(
    strings: AppStrings,
    isThinking: Boolean,
    isVoiceActive: Boolean,
    searchMode: String,
    currentLocationName: String,
    locationStatusMessage: String
) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    val summaryTitle = currentLocationName.ifBlank { "等待高德地图定位后可按当前位置回答" }
    val modeText = if (isVoiceActive) "语音提问" else "键入提问"
    val statusText = if (isThinking) "Agent 正在规划回答" else "随时可以提问"
    val statusItems = buildList {
        add("当前模式" to modeText)
        add("回答状态" to statusText)
        add("检索模式" to if (searchMode == "web_search") "联网搜索" else "自动")
        if (locationStatusMessage.isNotBlank()) {
            add("定位来源" to locationStatusMessage.removePrefix("定位来源："))
        }
    }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 8.dp)
            .animateContentSize(),
        shape = RoundedCornerShape(24.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.90f),
        tonalElevation = 2.dp,
        shadowElevation = 3.dp
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.verticalGradient(
                        colors = listOf(
                            MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.34f),
                            MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.08f)
                        )
                    )
                )
                .padding(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.Top
            ) {
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(
                        text = strings.qaTab,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    Text(
                        text = summaryTitle,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = if (expanded) 3 else 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                Surface(
                    modifier = Modifier
                        .clip(CircleShape)
                        .clickable { expanded = !expanded },
                    shape = CircleShape,
                    color = MaterialTheme.colorScheme.surface.copy(alpha = 0.82f),
                    tonalElevation = 0.dp
                ) {
                    Text(
                        text = if (expanded) "收起" else "展开",
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }

            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                statusItems.chunked(2).forEach { rowItems ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        rowItems.forEach { (label, value) ->
                            CompactStatusChip(
                                label = label,
                                value = value,
                                emphasized = label == "回答状态" && isThinking || label == "定位来源",
                                modifier = Modifier.weight(1f)
                            )
                        }
                        if (rowItems.size == 1) {
                            Spacer(modifier = Modifier.weight(1f))
                        }
                    }
                }
            }

            if (expanded) {
                Surface(
                    shape = RoundedCornerShape(18.dp),
                    color = MaterialTheme.colorScheme.surface.copy(alpha = 0.84f),
                    tonalElevation = 1.dp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.10f), RoundedCornerShape(18.dp))
                ) {
                    Column(
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        if (currentLocationName.isNotBlank()) {
                            Text(
                                text = "当前位置：$currentLocationName",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                        }
                        Text(
                            text = "已接入位置感知 Agent，会结合本地知识、高德地图能力与联网结果综合回答。",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Surface(
                            shape = RoundedCornerShape(14.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)
                        ) {
                            Text(
                                text = "建议：可直接说出想去的地方、时间、同行人和预算偏好，也可以问附近楼栋、景点、餐饮和路线。",
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CompactStatusChip(
    label: String,
    value: String,
    emphasized: Boolean = false,
    modifier: Modifier = Modifier
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(999.dp),
        color = if (emphasized) {
            MaterialTheme.colorScheme.primary.copy(alpha = 0.10f)
        } else {
            MaterialTheme.colorScheme.surface.copy(alpha = 0.76f)
        },
        tonalElevation = 0.dp
    ) {
        Text(
            text = "$label：$value",
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
            style = MaterialTheme.typography.labelMedium,
            color = if (emphasized) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
private fun VoiceInteractionUI(
    strings: AppStrings,
    onModeSwitch: () -> Unit
) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(16.dp),
        modifier = Modifier.fillMaxWidth()
    ) {
        Text(
            text = strings.voicePrompt,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.primary
        )

        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center,
            modifier = Modifier.fillMaxWidth()
        ) {
            AppIconButton(text = "\u21B6", onClick = onModeSwitch)
            Spacer(modifier = Modifier.width(32.dp))
            Surface(
                modifier = Modifier
                    .size(72.dp)
                    .clip(CircleShape)
                    .clickable { },
                color = MaterialTheme.colorScheme.primary,
                shadowElevation = 12.dp
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(text = "\uD83C\uDFA4", fontSize = 28.sp, color = MaterialTheme.colorScheme.onPrimary)
                }
            }
            Spacer(modifier = Modifier.width(32.dp))
            AppIconButton(text = "\uD83D\uDDD1", onClick = {})
        }

        Row(
            modifier = Modifier
                .height(24.dp)
                .fillMaxWidth(),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically
        ) {
            repeat(8) { index ->
                Box(
                    modifier = Modifier
                        .padding(horizontal = 2.dp)
                        .width(4.dp)
                        .height(if (index % 2 == 0) 20.dp else 12.dp)
                        .clip(CircleShape)
                        .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.3f))
                )
            }
        }
    }
}

@Composable
private fun EmptyConversationState(
    onSuggestionClick: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val suggestions = listOf(
        "附近有什么适合拍照的景点？",
        "从我这里去最近的游客中心怎么走？",
        "今天天气适合游玩吗？"
    )
    Box(
        modifier = modifier.padding(horizontal = 16.dp),
        contentAlignment = Alignment.Center
    ) {
        Surface(
            shape = RoundedCornerShape(24.dp),
            color = MaterialTheme.colorScheme.surface.copy(alpha = 0.92f),
            tonalElevation = 2.dp,
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 18.dp, vertical = 18.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(
                    text = "Agent 已就绪",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = "你可以直接提问景点介绍、游玩路线、拍照点位、天气建议，也可以让它按你的偏好推荐行程。",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                suggestions.forEach { suggestion ->
                    SuggestionCard(text = suggestion, onClick = { onSuggestionClick(suggestion) })
                }
            }
        }
    }
}

@Composable
private fun ErrorCard(
    message: String,
    modifier: Modifier = Modifier
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.errorContainer.copy(alpha = 0.92f),
        shape = RoundedCornerShape(18.dp)
    ) {
        Text(
            text = message,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onErrorContainer
        )
    }
}

@Composable
private fun ChatBubble(
    item: AgentChatMessage,
    onSuggestionClick: (String) -> Unit,
    onOpenRoutePlan: (AgentRouteInfo, Int?) -> Unit,
    onOpenFacilityRoute: (AgentFacilityInfo, AgentFacilityCandidate) -> Unit
) {
    val shape = RoundedCornerShape(18.dp)
    val bg = if (item.fromUser) {
        MaterialTheme.colorScheme.primary.copy(alpha = 0.10f)
    } else {
        MaterialTheme.colorScheme.surface.copy(alpha = 0.95f)
    }
    val border = if (item.fromUser) {
        MaterialTheme.colorScheme.primary.copy(alpha = 0.20f)
    } else {
        MaterialTheme.colorScheme.outline.copy(alpha = 0.75f)
    }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        horizontalArrangement = if (item.fromUser) Arrangement.End else Arrangement.Start
    ) {
        Surface(
            modifier = Modifier
                .clip(shape)
                .border(1.dp, border, shape),
            shape = shape,
            color = bg,
            tonalElevation = 0.dp,
            shadowElevation = if (item.fromUser) 0.dp else 2.dp
        ) {
            Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                RichAnswerText(text = item.text)
                if (!item.fromUser) {
                    val detailItems = buildList {
                        item.assistantMode?.takeIf { it.isNotBlank() }?.let { add("处理模式" to it) }
                        item.queryRewrite?.takeIf { it.isNotBlank() }?.let { add("问题纠偏" to it) }
                        item.toolTrace?.takeIf { it.isNotBlank() }?.let { add("工具链路" to it) }
                        item.routeSummary?.takeIf { it.isNotBlank() }?.let { add("路线结果" to it) }
                        item.weatherSummary?.takeIf { it.isNotBlank() }?.let { add("天气建议" to it) }
                        item.sourceSummary?.takeIf { it.isNotBlank() }?.let { add("参考来源" to it) }
                    }
                    if (detailItems.isNotEmpty()) {
                        BubbleDetailsSection(messageId = item.id, items = detailItems)
                    }
                    item.routeInfo?.let { routeInfo ->
                        RoutePlanSection(
                            routeInfo = routeInfo,
                            onOpenRoutePlan = onOpenRoutePlan
                        )
                    }
                    item.facilityInfo?.let { facilityInfo ->
                        FacilityPlanSection(
                            facilityInfo = facilityInfo,
                            onOpenFacilityRoute = onOpenFacilityRoute
                        )
                    }
                    if (item.suggestions.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(8.dp))
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            item.suggestions.forEach { suggestion ->
                                SuggestionCard(text = suggestion, onClick = { onSuggestionClick(suggestion) })
                            }
                        }
                    }
                }
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = item.timestamp,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun RichAnswerText(text: String) {
    val markdownBold = Regex("\\*\\*(.+?)\\*\\*")
    val formatted = remember(text) {
        buildAnnotatedString {
            var cursor = 0
            markdownBold.findAll(text).forEach { match ->
                if (match.range.first > cursor) {
                    append(text.substring(cursor, match.range.first))
                }
                withStyle(SpanStyle(fontWeight = FontWeight.Bold)) {
                    append(match.groupValues.getOrNull(1).orEmpty())
                }
                cursor = match.range.last + 1
            }
            if (cursor < text.length) {
                append(text.substring(cursor).replace("**", ""))
            }
        }
    }
    Text(text = formatted, style = MaterialTheme.typography.bodyMedium)
}

@Composable
private fun BubbleDetailsSection(
    messageId: String,
    items: List<Pair<String, String>>
) {
    var expanded by rememberSaveable(messageId) { mutableStateOf(false) }

    Spacer(modifier = Modifier.height(8.dp))
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.38f),
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .clickable { expanded = !expanded }
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "处理详情",
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = if (expanded) "收起" else "展开",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            if (expanded) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items.forEach { (title, content) ->
                        BubbleSupportCard(title = title, content = content)
                    }
                }
            }
        }
    }
}

@Composable
private fun BubbleSupportCard(
    title: String,
    content: String
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.86f)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold
            )
            Text(
                text = content,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun RoutePlanSection(
    routeInfo: AgentRouteInfo,
    onOpenRoutePlan: (AgentRouteInfo, Int?) -> Unit
) {
    val options = routeInfo.options.ifEmpty { listOfNotNull(routeInfo.selectedOption) }
    if (options.isEmpty()) return

    Spacer(modifier = Modifier.height(8.dp))
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.07f),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                text = if (routeInfo.alreadyArrived) "到达状态" else "可选路线",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold
            )
            if (routeInfo.origin.isNotBlank() || routeInfo.destination.isNotBlank()) {
                Text(
                    text = buildString {
                        if (routeInfo.origin.isNotBlank()) {
                            append(routeInfo.origin)
                        }
                        if (routeInfo.destination.isNotBlank()) {
                            if (isNotEmpty()) append(" -> ")
                            append(routeInfo.destination)
                        }
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            options.forEach { option ->
                RouteOptionCard(
                    option = option,
                    selected = option.index == routeInfo.selectedOptionIndex,
                    onClick = { onOpenRoutePlan(routeInfo, option.index) }
                )
            }
            SuggestionCard(
                text = if (routeInfo.alreadyArrived) "查看路线地图" else "切到路线地图查看导航",
                onClick = { onOpenRoutePlan(routeInfo, routeInfo.selectedOption?.index) }
            )
        }
    }
}

@Composable
private fun FacilityPlanSection(
    facilityInfo: AgentFacilityInfo,
    onOpenFacilityRoute: (AgentFacilityInfo, AgentFacilityCandidate) -> Unit
) {
    val candidates = facilityInfo.candidates.take(3)
    if (candidates.isEmpty()) return

    Spacer(modifier = Modifier.height(8.dp))
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.07f),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                text = "附近${facilityLabel(facilityInfo)}候选",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold
            )
            facilityInfo.searchAnchor.takeIf { it.isNotBlank() }?.let { anchor ->
                Text(
                    text = anchor,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            candidates.forEach { candidate ->
                FacilityCandidateCard(
                    candidate = candidate,
                    selected = candidate.index == facilityInfo.selectedIndex,
                    onClick = { onOpenFacilityRoute(facilityInfo, candidate) }
                )
            }
        }
    }
}

@Composable
private fun FacilityCandidateCard(
    candidate: AgentFacilityCandidate,
    selected: Boolean,
    onClick: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = if (selected) {
            MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)
        } else {
            MaterialTheme.colorScheme.surface.copy(alpha = 0.92f)
        },
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .clickable(
                enabled = candidate.deepLinkAppUrl.isNotBlank() || (candidate.latitude != null && candidate.longitude != null),
                onClick = onClick
            )
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 9.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = candidate.name.ifBlank { "设施候选" },
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = formatDistance(candidate.distanceMeters).ifBlank { "点击导航" },
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary
                )
            }
            Text(
                text = candidate.address.ifBlank { candidate.summary.ifBlank { "已生成导航入口" } },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis
            )
        }
    }
}

@Composable
private fun RouteOptionCard(
    option: AgentRouteOption,
    selected: Boolean,
    onClick: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = if (selected) {
            MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)
        } else {
            MaterialTheme.colorScheme.surface.copy(alpha = 0.92f)
        },
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 9.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = routeModeLabel(option.mode, option.displayLabel),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = buildRouteMetric(option.distanceMeters, option.durationSeconds),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary
                )
            }
            Text(
                text = option.summary.ifBlank { "已生成路线入口" },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis
            )
            if (option.realRouteReasons.isNotEmpty() || option.walkDistanceMeters != null || option.transferCount != null) {
                Text(
                    text = buildRealRouteDetail(option),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.primary
                )
            }
        }
    }
}

private fun buildRealRouteDetail(option: AgentRouteOption): String {
    val parts = buildList {
        if (option.realRouteIndex != null) add("真实路线 #${option.realRouteIndex + 1}")
        addAll(option.realRouteReasons.take(2))
        option.walkDistanceMeters?.let { add("步行 ${formatDistance(it)}") }
        option.transferCount?.let { add("换乘 ${it} 次") }
    }
    return parts.joinToString(" · ")
}

private fun buildRouteMetric(distanceMeters: Int?, durationSeconds: Int?): String {
    val parts = listOf(
        formatDistance(distanceMeters),
        formatDuration(durationSeconds)
    ).filter { it.isNotBlank() }
    return parts.joinToString(" / ").ifBlank { "点击查看" }
}

private fun routeModeLabel(mode: String, displayLabel: String = ""): String {
    if (displayLabel.isNotBlank()) return displayLabel
    return when (mode.trim().lowercase()) {
        "walking" -> "步行"
        "transit" -> "公交"
        "driving" -> "驾车"
        "riding" -> "骑行"
        else -> mode.ifBlank { "路线" }
    }
}

private fun facilityLabel(info: AgentFacilityInfo): String {
    if (info.displayLabel.isNotBlank()) return info.displayLabel
    return when (info.searchType.trim().lowercase()) {
        "toilet" -> "厕所/洗手间"
        "visitor_center" -> "游客中心"
        "parking" -> "停车场"
        "exit" -> "出口"
        "medical" -> "医务点"
        "rest_area" -> "休息点"
        "mother_baby" -> "母婴室"
        "charging" -> "充电点"
        "water" -> "饮水点"
        "restaurant" -> "餐饮点"
        else -> "设施"
    }
}

private fun formatDistance(distanceMeters: Int?): String {
    if (distanceMeters == null) return ""
    return if (distanceMeters >= 1000) {
        String.format("%.1f km", distanceMeters / 1000.0)
    } else {
        "${distanceMeters} m"
    }
}

private fun formatDuration(durationSeconds: Int?): String {
    if (durationSeconds == null) return ""
    val minutes = durationSeconds / 60
    if (minutes < 60) return "${minutes} 分钟"
    val hours = minutes / 60
    val remainMinutes = minutes % 60
    return if (remainMinutes == 0) {
        "${hours} 小时"
    } else {
        "${hours} 小时 ${remainMinutes} 分钟"
    }
}

@Composable
private fun SuggestionCard(
    text: String,
    onClick: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.08f),
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.primary,
            fontWeight = FontWeight.Medium
        )
    }
}

private fun openExternalNavigation(context: android.content.Context, url: String) {
    val target = url.trim()
    if (target.isBlank()) return
    runCatching {
        context.startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(target)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
        )
    }
}
