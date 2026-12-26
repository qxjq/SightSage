@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.screens

import androidx.compose.foundation.background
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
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
import androidx.compose.ui.unit.sp
import com.example.sightsage.ui.components.AttractionArtwork
import com.example.sightsage.ui.components.CategoryChips
import com.example.sightsage.ui.components.PageScaffold
import com.example.sightsage.ui.components.ScreenBackground
import com.example.sightsage.ui.model.Attraction
import com.example.sightsage.ui.model.AttractionCatalog
import com.example.sightsage.ui.model.ItineraryDay

@Composable
fun ItineraryScreen(
    onMenuClick: () -> Unit,
    onOpenMap: () -> Unit,
    onOpenDigitalHuman: () -> Unit,
    bottomBar: @Composable () -> Unit
) {
    var selectedDay by remember { mutableIntStateOf(0) }
    val day = AttractionCatalog.itinerary[selectedDay]

    PageScaffold(title = "我的行程", onMenuClick = onMenuClick, bottomBar = bottomBar) { padding ->
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(top = padding.calculateTopPadding()),
                contentPadding = PaddingValues(
                    start = 18.dp,
                    end = 18.dp,
                    top = 14.dp,
                    bottom = padding.calculateBottomPadding() + 112.dp
                ),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                item { ItineraryHero(onOpenMap = onOpenMap) }
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("行程节奏", style = MaterialTheme.typography.titleMedium)
                        CategoryChips(
                            items = AttractionCatalog.itinerary.map { it.day },
                            initialSelectedIndex = 0,
                            onSelectionChange = { selectedDay = it }
                        )
                    }
                }
                item {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(day.title, style = MaterialTheme.typography.titleLarge)
                            Text(
                                "共 ${day.spots.size} 处 · 建议游玩 ${day.spots.sumOf { it.durationNumber() }} 小时",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        Surface(
                            color = MaterialTheme.colorScheme.primary.copy(alpha = 0.10f),
                            shape = RoundedCornerShape(999.dp)
                        ) {
                            Text(
                                "本地推荐",
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.primary
                            )
                        }
                    }
                }
                items(day.spots.size) { index ->
                    ItineraryTimelineItem(
                        day = day,
                        spot = day.spots[index],
                        index = index,
                        isLast = index == day.spots.lastIndex,
                        onOpenMap = onOpenMap
                    )
                }
                item { TravelTipsCard(onOpenDigitalHuman = onOpenDigitalHuman) }
                item { InspirationSection(onOpenMap = onOpenMap) }
            }
        }
    }
}

@Composable
private fun ItineraryHero(onOpenMap: () -> Unit) {
    Card(
        shape = RoundedCornerShape(26.dp),
        colors = CardDefaults.cardColors(containerColor = Color.Transparent)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.linearGradient(
                        listOf(Color(0xFF244E3C), Color(0xFF4C7B63), Color(0xFFD2B27B))
                    )
                )
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Filled.CalendarMonth, contentDescription = null, tint = Color.White)
                Text("桂林 · 3 天 2 晚", color = Color.White, style = MaterialTheme.typography.headlineMedium)
            }
            Text(
                "山水慢游 · 不赶路的桂林",
                color = Color.White.copy(alpha = 0.80f),
                style = MaterialTheme.typography.bodyMedium
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                HeroStat("8", "打卡点")
                HeroStat("3", "行程日")
                HeroStat("5h", "车程")
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = onOpenMap,
                    colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = Color(0xFF244E3C)),
                    shape = RoundedCornerShape(999.dp)
                ) {
                    Icon(Icons.Filled.Map, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("查看路线地图")
                }
                OutlinedButton(
                    onClick = onOpenMap,
                    shape = RoundedCornerShape(999.dp),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Color.White.copy(alpha = 0.65f))
                ) {
                    Text("导航到这里", color = Color.White)
                }
            }
        }
    }
}

@Composable
private fun HeroStat(value: String, label: String) {
    Surface(color = Color.White.copy(alpha = 0.14f), shape = RoundedCornerShape(14.dp)) {
        Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)) {
            Text(value, color = Color.White, style = MaterialTheme.typography.titleMedium)
            Text(label, color = Color.White.copy(alpha = 0.7f), style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
private fun ItineraryTimelineItem(
    day: ItineraryDay,
    spot: Attraction,
    index: Int,
    isLast: Boolean,
    onOpenMap: () -> Unit
) {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(
            modifier = Modifier.width(28.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Surface(
                modifier = Modifier.size(28.dp),
                shape = CircleShape,
                color = MaterialTheme.colorScheme.primary
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text("${index + 1}", color = Color.White, style = MaterialTheme.typography.labelSmall)
                }
            }
            if (!isLast) {
                Box(
                    modifier = Modifier
                        .width(2.dp)
                        .height(150.dp)
                        .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.22f))
                )
            }
        }
        Surface(
            modifier = Modifier.weight(1f),
            shape = RoundedCornerShape(20.dp),
            color = MaterialTheme.colorScheme.surface
        ) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    AttractionArtwork(
                        spot,
                        modifier = Modifier.size(88.dp),
                        corner = 16.dp,
                        glyphSize = 30.sp
                    )
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(spot.name, style = MaterialTheme.typography.titleMedium)
                        Text("建议 ${spot.duration} · ${spot.tag}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                            Icon(Icons.Filled.Star, contentDescription = null, tint = Color(0xFFC79A55), modifier = Modifier.size(13.dp))
                            Text(spot.rating, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
                Text(
                    spot.description,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
                OutlinedButton(
                    onClick = onOpenMap,
                    modifier = Modifier.align(Alignment.End),
                    shape = RoundedCornerShape(999.dp)
                ) {
                    Text("导航到这里")
                }
            }
        }
    }
}

@Composable
private fun TravelTipsCard(onOpenDigitalHuman: () -> Unit) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(22.dp),
        color = MaterialTheme.colorScheme.secondary.copy(alpha = 0.08f)
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Filled.AutoAwesome, contentDescription = null, tint = MaterialTheme.colorScheme.secondary)
                Text("小灵的行程提醒", style = MaterialTheme.typography.titleSmall)
            }
            Text(
                AttractionCatalog.tips.first(),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Button(onClick = onOpenDigitalHuman, shape = RoundedCornerShape(999.dp)) {
                Text("让数字人帮我调整行程")
            }
        }
    }
}

@Composable
private fun InspirationSection(onOpenMap: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("灵感推荐", style = MaterialTheme.typography.titleLarge)
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            InspirationCard(
                "漓江晨雾",
                "早起去江边，遇见一幅会呼吸的水墨画",
                Color(0xFF426B58),
                Modifier.weight(1f),
                onOpenMap
            )
            InspirationCard(
                "西街夜话",
                "一杯桂花酿，听一段阳朔的街头音乐",
                Color(0xFF8B5B46),
                Modifier.weight(1f),
                onOpenMap
            )
        }
    }
}

@Composable
private fun InspirationCard(title: String, subtitle: String, color: Color, modifier: Modifier, onClick: () -> Unit) {
    Surface(
        modifier = modifier
            .height(118.dp)
            .clip(RoundedCornerShape(18.dp))
            .background(Brush.linearGradient(listOf(color, color.copy(alpha = 0.62f))))
            .padding(14.dp),
        color = Color.Transparent,
        shape = RoundedCornerShape(18.dp)
    ) {
        Column(
            modifier = Modifier.fillMaxSize(),
            verticalArrangement = Arrangement.Bottom
        ) {
            Text(title, color = Color.White, style = MaterialTheme.typography.titleMedium)
            Text(subtitle, color = Color.White.copy(alpha = 0.75f), style = MaterialTheme.typography.labelSmall, maxLines = 2)
        }
    }
}

private fun Attraction.durationNumber(): Int {
    return duration.filter { it.isDigit() }.toIntOrNull() ?: 2
}