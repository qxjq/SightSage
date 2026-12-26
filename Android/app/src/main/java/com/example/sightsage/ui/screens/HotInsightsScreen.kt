@file:OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)

package com.example.sightsage.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.sightsage.ui.components.CategoryChips
import com.example.sightsage.ui.components.CloudChip
import com.example.sightsage.ui.components.PageScaffold
import com.example.sightsage.ui.components.Pill
import com.example.sightsage.ui.components.ScreenBackground

@Composable
fun HotInsightsScreen(onMenuClick: () -> Unit, bottomBar: @Composable () -> Unit) {
    var searchQuery by remember { mutableStateOf("") }
    var periodIndex by remember { mutableIntStateOf(0) }
    var selectedTopic by remember { mutableStateOf<String?>(null) }

    val insightBundle = remember(periodIndex) { insightBundleFor(periodIndex) }
    val normalizedQuery = searchQuery.trim()
    val filteredCloudItems = remember(insightBundle, normalizedQuery) {
        insightBundle.cloudItems.filter { item ->
            normalizedQuery.isBlank() ||
                item.label.contains(normalizedQuery, ignoreCase = true) ||
                item.description.contains(normalizedQuery, ignoreCase = true)
        }
    }
    val filteredRankItems = remember(insightBundle, normalizedQuery, selectedTopic) {
        insightBundle.rankItems.filter { item ->
            val queryMatches = normalizedQuery.isBlank() ||
                item.title.contains(normalizedQuery, ignoreCase = true) ||
                item.description.contains(normalizedQuery, ignoreCase = true)
            val topicMatches = selectedTopic.isNullOrBlank() || item.title == selectedTopic
            queryMatches && topicMatches
        }
    }

    PageScaffold(title = "热点洞察", onMenuClick = onMenuClick, bottomBar = bottomBar) { padding ->
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(top = padding.calculateTopPadding()),
                contentPadding = PaddingValues(
                    start = 16.dp,
                    end = 16.dp,
                    top = 12.dp,
                    bottom = padding.calculateBottomPadding() + 8.dp
                ),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                item {
                    OutlinedTextField(
                        value = searchQuery,
                        onValueChange = {
                            searchQuery = it
                            if (selectedTopic != null && !it.trim().equals(selectedTopic, ignoreCase = true)) {
                                selectedTopic = null
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("搜索热点话题、目的地或出游灵感") },
                        singleLine = true,
                        leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                        shape = RoundedCornerShape(18.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = MaterialTheme.colorScheme.primary,
                            unfocusedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.72f),
                            focusedContainerColor = MaterialTheme.colorScheme.surface,
                            unfocusedContainerColor = MaterialTheme.colorScheme.surface
                        )
                    )
                }

                item {
                    CategoryChips(
                        items = listOf("今日", "本周", "全部"),
                        initialSelectedIndex = 0,
                        onSelectionChange = { index ->
                            periodIndex = index
                            selectedTopic = null
                            searchQuery = ""
                        }
                    )
                }

                item {
                    WordCloudCard(
                        title = insightBundle.cloudTitle,
                        subtitle = insightBundle.cloudSubtitle,
                        items = filteredCloudItems,
                        selectedTopic = selectedTopic,
                        onTopicClick = { topic ->
                            val isSameTopic = selectedTopic == topic
                            selectedTopic = if (isSameTopic) null else topic
                            searchQuery = if (isSameTopic) "" else topic
                        }
                    )
                }

                item {
                    RankingCard(
                        items = filteredRankItems,
                        emptyText = if (normalizedQuery.isBlank() && selectedTopic.isNullOrBlank()) {
                            "当前筛选下暂无热点排行"
                        } else {
                            "没有找到符合当前搜索或词云筛选的话题"
                        }
                    )
                }
            }
        }
    }
}

@Composable
private fun WordCloudCard(
    title: String,
    subtitle: String,
    items: List<HotCloudItem>,
    selectedTopic: String?,
    onTopicClick: (String) -> Unit
) {
    ElevatedCard(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(text = title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(modifier = Modifier.height(12.dp))

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(18.dp))
                    .background(
                        Brush.linearGradient(
                            colors = listOf(
                                MaterialTheme.colorScheme.tertiary.copy(alpha = 0.18f),
                                MaterialTheme.colorScheme.primary.copy(alpha = 0.10f)
                            )
                        )
                    )
                    .padding(14.dp)
            ) {
                if (items.isEmpty()) {
                    Text(
                        text = "没有匹配的词云关键词，换个搜索词试试。",
                        modifier = Modifier.padding(vertical = 36.dp),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                } else {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        items.forEach { item ->
                            CloudChip(
                                text = item.label,
                                weight = item.weight,
                                selected = selectedTopic == item.label,
                                onClick = { onTopicClick(item.label) }
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun RankingCard(
    items: List<HotRankItem>,
    emptyText: String
) {
    ElevatedCard(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(text = "热门话题排行", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = "看看大家最关心什么，快速获取出游灵感和实用信息。",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(modifier = Modifier.height(12.dp))
            if (items.isEmpty()) {
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)
                ) {
                    Text(
                        text = emptyText,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 16.dp),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items.forEachIndexed { index, item ->
                        Surface(
                            shape = RoundedCornerShape(16.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f)
                        ) {
                            androidx.compose.foundation.layout.Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 12.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Surface(
                                    shape = CircleShape,
                                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)
                                ) {
                                    Box(
                                        modifier = Modifier.size(28.dp),
                                        contentAlignment = Alignment.Center
                                    ) {
                                        Text(
                                            text = (index + 1).toString(),
                                            color = MaterialTheme.colorScheme.primary,
                                            fontWeight = FontWeight.SemiBold
                                        )
                                    }
                                }
                                Spacer(modifier = Modifier.width(12.dp))
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(text = item.title, fontWeight = FontWeight.SemiBold)
                                    Spacer(modifier = Modifier.height(2.dp))
                                    Text(
                                        text = item.description,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                                Pill(text = item.count.toString(), emphasized = true)
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun insightBundleFor(periodIndex: Int): HotInsightBundle {
    return when (periodIndex) {
        0 -> HotInsightBundle(
            cloudTitle = "今日词云",
            cloudSubtitle = "实时聚合游客今天最常提到的关键词，点击词项可快速查看对应热点。",
            cloudItems = listOf(
                HotCloudItem("日落观景台", 1.42f, "傍晚打卡热度最高，适合拍夕阳和城市灯光"),
                HotCloudItem("卫生间", 1.28f, "游客最关注的基础服务点位"),
                HotCloudItem("拍照机位", 1.18f, "热门出片角度与构图建议"),
                HotCloudItem("亲子路线", 1.12f, "适合带小朋友的轻松步行线路"),
                HotCloudItem("停车", 0.98f, "周边停车场和错峰到达建议"),
                HotCloudItem("夜游", 1.22f, "夜间灯光、路线与安全提醒"),
                HotCloudItem("咖啡馆", 0.92f, "附近休息补给点热度上升"),
                HotCloudItem("无障碍", 0.90f, "轮椅与婴儿车通行体验"),
                HotCloudItem("索道", 0.96f, "排队时长与上下山效率"),
                HotCloudItem("排队", 0.88f, "错峰入园与热门点位等待时间")
            ),
            rankItems = listOf(
                HotRankItem("日落观景台", 158, "傍晚 17:30 后客流增长明显，建议提前占位。"),
                HotRankItem("卫生间", 146, "游客持续搜索最近卫生间和母婴设施。"),
                HotRankItem("夜游", 131, "灯光亮起后的步行路线和拍照点讨论热度很高。"),
                HotRankItem("拍照机位", 120, "高频问题集中在广场前景和山顶平台构图。"),
                HotRankItem("亲子路线", 114, "大家更偏向平缓、停留点多的线路。")
            )
        )

        1 -> HotInsightBundle(
            cloudTitle = "本周词云",
            cloudSubtitle = "过去 7 天的热点更能反映持续趋势，适合做出游前准备。",
            cloudItems = listOf(
                HotCloudItem("推荐路线", 1.40f, "覆盖经典路线与避开人流的替代走法"),
                HotCloudItem("拍照点", 1.26f, "本周最稳定的出片需求"),
                HotCloudItem("古道故事", 1.18f, "历史文化讲解与打卡结合度很高"),
                HotCloudItem("餐饮", 1.06f, "游客常问附近吃饭与特色小店"),
                HotCloudItem("停车", 0.95f, "自驾用户比例上升带来的高频检索"),
                HotCloudItem("民宿", 1.10f, "周边住宿和清晨出发便利度讨论增多"),
                HotCloudItem("栈道", 1.04f, "临水步道安全与视野反馈集中"),
                HotCloudItem("缆车", 0.92f, "上下山效率与排队预测"),
                HotCloudItem("赏花", 0.98f, "季节性自然景观关注上升"),
                HotCloudItem("亲子", 0.90f, "家庭游客的路线和休息点需求")
            ),
            rankItems = listOf(
                HotRankItem("推荐路线", 186, "问得最多的是半日路线和顺路打卡组合。"),
                HotRankItem("拍照点", 171, "稳定热词，尤其集中在早晚光线条件。"),
                HotRankItem("古道故事", 149, "文化体验与讲解内容显著升温。"),
                HotRankItem("民宿", 132, "近景区短住需求在周末前明显上升。"),
                HotRankItem("餐饮", 124, "本地特色餐馆和排队时段讨论活跃。")
            )
        )

        else -> HotInsightBundle(
            cloudTitle = "全量词云",
            cloudSubtitle = "综合长期搜索与问答行为，适合快速把握景区的核心关注点。",
            cloudItems = listOf(
                HotCloudItem("卫生间", 1.35f, "长期最高频的基础服务关键词"),
                HotCloudItem("推荐路线", 1.30f, "出游前最常见的决策型问题"),
                HotCloudItem("拍照点", 1.16f, "全年稳定热词"),
                HotCloudItem("古道故事", 1.14f, "文化叙事和景点背景介绍"),
                HotCloudItem("停车", 0.92f, "自驾出行高频需求"),
                HotCloudItem("餐饮", 0.96f, "补给与本地特色体验"),
                HotCloudItem("无障碍", 0.90f, "路线可达性持续受到关注"),
                HotCloudItem("亲子", 0.94f, "家庭出游长期存在的决策需求"),
                HotCloudItem("索道", 0.98f, "上下山效率和观景体验"),
                HotCloudItem("日出", 1.02f, "清晨打卡与拍摄计划")
            ),
            rankItems = listOf(
                HotRankItem("卫生间", 342, "最稳定也最刚需的长期话题。"),
                HotRankItem("推荐路线", 327, "涉及时长、强度和景点组合。"),
                HotRankItem("拍照点", 288, "词云和排行都表现为持续高频。"),
                HotRankItem("古道故事", 261, "文化背景会明显影响游客停留时长。"),
                HotRankItem("日出", 233, "清晨路线和观景条件的咨询一直不少。")
            )
        )
    }
}

@Immutable
private data class HotInsightBundle(
    val cloudTitle: String,
    val cloudSubtitle: String,
    val cloudItems: List<HotCloudItem>,
    val rankItems: List<HotRankItem>
)

@Immutable
private data class HotCloudItem(
    val label: String,
    val weight: Float,
    val description: String
)

@Immutable
private data class HotRankItem(
    val title: String,
    val count: Int,
    val description: String
)
