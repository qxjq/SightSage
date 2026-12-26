@file:OptIn(
    androidx.compose.material3.ExperimentalMaterial3Api::class,
    androidx.compose.foundation.layout.ExperimentalLayoutApi::class
)

package com.example.sightsage.ui.screens

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.Explore
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Restaurant
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.outlined.ConfirmationNumber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.sightsage.R
import com.example.sightsage.ui.components.AppLottie
import com.example.sightsage.ui.components.AttractionArtwork
import com.example.sightsage.ui.components.EntranceAnimation
import com.example.sightsage.ui.components.SpotDetailSheet
import com.example.sightsage.ui.components.pressScaleClickable
import com.example.sightsage.ui.model.Attraction
import com.example.sightsage.ui.model.AttractionCatalog

private data class HomeAction(
    val label: String,
    val icon: ImageVector,
    val color: Color,
    val pulse: Boolean = false,
    val onClick: () -> Unit
)

@Composable
fun HomeDiscoverScreen(
    userName: String,
    currentLocationName: String,
    onOpenMap: () -> Unit,
    onOpenItinerary: () -> Unit,
    onOpenDigitalHuman: () -> Unit,
    onOpenQa: () -> Unit,
    onOpenAttractions: () -> Unit,
    onOpenReviews: () -> Unit,
    bottomBar: @Composable () -> Unit
) {
    var searchQuery by rememberSaveable { mutableStateOf("") }
    var showSearch by rememberSaveable { mutableStateOf(false) }
    var showAttractions by rememberSaveable { mutableStateOf(false) }
    var showCityPicker by rememberSaveable { mutableStateOf(false) }
    var selectedCity by rememberSaveable {
        mutableStateOf(currentLocationName.substringBefore("(").trim().ifBlank { "桂林" }.take(8))
    }
    var selectedSpot by remember { mutableStateOf<Attraction?>(null) }
    var featureDialog by rememberSaveable { mutableStateOf<String?>(null) }
    var selectedTheme by rememberSaveable { mutableStateOf("全部") }

    val visibleSpots = remember(searchQuery, selectedTheme) {
        AttractionCatalog.all.filter { spot ->
            val queryMatch = searchQuery.isBlank() ||
                spot.name.contains(searchQuery, true) ||
                spot.city.contains(searchQuery, true) ||
                spot.tag.contains(searchQuery, true)
            val themeMatch = selectedTheme == "全部" || spot.tag == selectedTheme
            queryMatch && themeMatch
        }
    }

    val actions = listOf(
        HomeAction("景区门票", Icons.Outlined.ConfirmationNumber, Color(0xFFE9B36C)) { featureDialog = "景区门票" },
        HomeAction("智慧导览", Icons.Filled.Explore, Color(0xFF76A58B)) { onOpenMap() },
        HomeAction("路线规划", Icons.Filled.Map, Color(0xFF7EA7C4)) { onOpenMap() },
        HomeAction("AI 问答", Icons.Filled.Mic, Color(0xFFD88A72), pulse = true) { onOpenQa() },
        HomeAction("美食住宿", Icons.Filled.Restaurant, Color(0xFFD7A35B)) { featureDialog = "美食住宿" },
        HomeAction("景点列表", Icons.Filled.List, Color(0xFF8BAF79)) { onOpenAttractions() },
        HomeAction("AR 扫码", Icons.Filled.QrCodeScanner, Color(0xFF8C8BC5)) { featureDialog = "AR 扫码" },
        HomeAction("我的行程", Icons.Filled.CalendarMonth, Color(0xFF9C7D65)) { onOpenItinerary() }
    )

    androidx.compose.material3.Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = bottomBar
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(bottom = padding.calculateBottomPadding() + 112.dp)
        ) {
            item {
                EntranceAnimation(index = 0, modifier = Modifier.fillMaxWidth()) {
                    HomeHero(
                        userName = userName,
                        location = selectedCity,
                        onCityClick = { showCityPicker = true },
                        onSearchClick = { onOpenQa() }
                    )
                }
            }

            item {
                EntranceAnimation(index = 1, modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 18.dp, vertical = 18.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        actions.take(4).forEach { action ->
                            QuickActionItem(action, Modifier.weight(1f))
                        }
                    }
                }
            }
            item {
                EntranceAnimation(index = 2, modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 18.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        actions.drop(4).forEach { action ->
                            QuickActionItem(action, Modifier.weight(1f))
                        }
                    }
                }
            }

            item {
                EntranceAnimation(index = 3, modifier = Modifier.fillMaxWidth()) {
                    SectionHeader(
                        title = "本周精选",
                        subtitle = "把桂林的山水装进行程",
                        action = "查看全部",
                        onAction = onOpenAttractions
                    )
                }
            }
            item {
                EntranceAnimation(index = 4, modifier = Modifier.fillMaxWidth()) {
                    LazyRow(
                        contentPadding = PaddingValues(horizontal = 18.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        items(AttractionCatalog.guilin.take(4), key = { it.id }) { spot ->
                            FeaturedSpotCard(spot, onClick = { selectedSpot = spot })
                        }
                    }
                }
            }

            item {
                EntranceAnimation(index = 5, modifier = Modifier.fillMaxWidth()) {
                    SectionHeader(
                        title = "按主题找",
                        subtitle = "今天想怎么玩？",
                        action = null,
                        onAction = {}
                    )
                }
            }
            item {
                EntranceAnimation(index = 6, modifier = Modifier.fillMaxWidth()) {
                    FlowRow(
                        modifier = Modifier.padding(horizontal = 18.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        AttractionCatalog.themes.forEach { theme ->
                            ThemeChip(
                                text = theme,
                                selected = selectedTheme == theme,
                                onClick = { selectedTheme = theme }
                            )
                        }
                    }
                }
            }

            item {
                EntranceAnimation(index = 7, modifier = Modifier.fillMaxWidth()) {
                    ItineraryPreviewCard(onClick = onOpenItinerary)
                }
            }

            item {
                EntranceAnimation(index = 8, modifier = Modifier.fillMaxWidth()) {
                    TipsCard(onOpenReviews = onOpenReviews)
                }
            }
        }
    }

    if (showSearch) {
        SearchDialog(
            query = searchQuery,
            onQueryChange = { searchQuery = it },
            results = visibleSpots,
            onDismiss = { showSearch = false },
            onOpenAll = {
                showSearch = false
                onOpenAttractions()
            }
        )
    }

    if (showAttractions) {
        AttractionsSheet(
            spots = visibleSpots,
            onDismiss = { showAttractions = false }
        )
    }

    selectedSpot?.let { spot ->
        SpotDetailSheet(
            spot = spot,
            onDismiss = { selectedSpot = null },
            onOpenMap = {
                selectedSpot = null
                onOpenMap()
            }
        )
    }

    if (showCityPicker) {
        ModalBottomSheet(onDismissRequest = { showCityPicker = false }) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 18.dp)
                    .padding(bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text("选择城市", style = MaterialTheme.typography.titleLarge)
                Text("看看不同城市的文旅精选", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                AttractionCatalog.cities.forEach { (city, color) ->
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .clickable {
                                selectedCity = city
                                showCityPicker = false
                            },
                        color = color.copy(alpha = 0.12f),
                        shape = RoundedCornerShape(16.dp)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp)
                        ) {
                            Icon(Icons.Filled.LocationOn, contentDescription = null, tint = color)
                            Text(city, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                            Text("查看", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                        }
                    }
                }
            }
        }
    }

    featureDialog?.let { feature ->
        AlertDialog(
            onDismissRequest = { featureDialog = null },
            title = { Text(feature) },
            text = {
                Text(
                    when (feature) {
                        "景区门票" -> "门票入口已预留。需要接入票务平台 API（如文旅官方票务或企业合作渠道）后即可查询余票、下单和核销。"
                        "美食住宿" -> "美食住宿会根据当前定位展示周边餐厅和酒店。建议接入高德 POI + 酒店/本地生活企业 API。"
                        else -> "AR 扫码入口已预留。二维码识别可使用本地 ML Kit；实景 AR 导览需要接入 ARCore/SceneView 和景区素材。"
                    }
                )
            },
            confirmButton = {
                TextButton(onClick = { featureDialog = null }) { Text("知道了") }
            }
        )
    }
}

@Composable
private fun HomeHero(
    userName: String,
    location: String,
    onCityClick: () -> Unit,
    onSearchClick: () -> Unit
) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(310.dp)
            .clip(RoundedCornerShape(bottomStart = 34.dp, bottomEnd = 34.dp))
            .background(
                Brush.verticalGradient(
                    listOf(Color(0xFF173F32), Color(0xFF2F6B52), Color(0xFF87A88F))
                )
            )
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            val w = size.width
            val h = size.height
            drawCircle(Color.White.copy(alpha = 0.08f), radius = w * 0.42f, center = Offset(w * 0.92f, h * 0.12f))
            drawCircle(Color(0xFFC8A86A).copy(alpha = 0.16f), radius = w * 0.24f, center = Offset(w * 0.08f, h * 0.46f))
            val mountain = Path().apply {
                moveTo(0f, h * 0.82f)
                cubicTo(w * 0.18f, h * 0.60f, w * 0.33f, h * 0.74f, w * 0.52f, h * 0.66f)
                cubicTo(w * 0.70f, h * 0.57f, w * 0.82f, h * 0.76f, w, h * 0.62f)
                lineTo(w, h)
                lineTo(0f, h)
                close()
            }
            drawPath(mountain, Color(0xFF0F2B21).copy(alpha = 0.34f))
            val water = Path().apply {
                moveTo(0f, h * 0.90f)
                cubicTo(w * 0.28f, h * 0.84f, w * 0.58f, h * 0.96f, w, h * 0.86f)
                lineTo(w, h)
                lineTo(0f, h)
                close()
            }
            drawPath(water, Color(0xFFA8C8BE).copy(alpha = 0.20f))
        }

        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .padding(horizontal = 18.dp, vertical = 8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Surface(
                        modifier = Modifier
                            .clip(RoundedCornerShape(999.dp))
                            .clickable(onClick = onCityClick),
                        color = Color.White.copy(alpha = 0.14f),
                        shape = RoundedCornerShape(999.dp)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)
                        ) {
                            Icon(Icons.Filled.LocationOn, contentDescription = null, tint = Color.White, modifier = Modifier.size(14.dp))
                            Text(
                                "$location · 22°C 多云",
                                color = Color.White,
                                style = MaterialTheme.typography.labelLarge,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            Icon(Icons.Filled.KeyboardArrowDown, contentDescription = "切换城市", tint = Color.White, modifier = Modifier.size(16.dp))
                        }
                    }
                }
                Surface(
                    modifier = Modifier.size(40.dp),
                    shape = CircleShape,
                    color = Color.White.copy(alpha = 0.14f)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Notifications, contentDescription = "通知", tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                }
            }

            Spacer(modifier = Modifier.weight(1f))
            Text(
                text = if (userName.isBlank()) "山水之间\n遇见桂林" else "${userName}，\n山水之间遇见桂林",
                color = Color.White,
                style = MaterialTheme.typography.displaySmall,
                lineHeight = 40.sp
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "AI 伴游 · 一程一景一故事",
                color = Color.White.copy(alpha = 0.78f),
                style = MaterialTheme.typography.bodyMedium
            )
            Spacer(modifier = Modifier.height(18.dp))
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp)
                    .clip(RoundedCornerShape(999.dp))
                    .clickable(onClick = onSearchClick),
                color = Color.White.copy(alpha = 0.94f),
                shape = RoundedCornerShape(999.dp)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Icon(Icons.Filled.Search, contentDescription = null, tint = Color(0xFF6D786F))
                    Text("搜景点、美食、行程灵感", color = Color(0xFF6D786F), style = MaterialTheme.typography.bodyMedium)
                    Spacer(modifier = Modifier.weight(1f))
                    Surface(color = Color(0xFFE9E1D2), shape = RoundedCornerShape(999.dp)) {
                        Text("探索", modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp), color = Color(0xFF2F6B52), style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
            Spacer(modifier = Modifier.height(14.dp))
        }
    }
}

@Composable
private fun QuickActionItem(action: HomeAction, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = action.onClick)
            .padding(vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Box(contentAlignment = Alignment.Center) {
            if (action.pulse) {
                AppLottie(R.raw.lottie_ai_pulse, modifier = Modifier.size(64.dp))
            }
            Surface(
                modifier = Modifier.size(48.dp),
                shape = RoundedCornerShape(16.dp),
                color = action.color.copy(alpha = 0.16f)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(action.icon, contentDescription = action.label, tint = action.color, modifier = Modifier.size(23.dp))
                }
            }
        }
        Text(action.label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurface, maxLines = 1)
    }
}

@Composable
private fun SectionHeader(
    title: String,
    subtitle: String,
    action: String?,
    onAction: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 18.dp, end = 18.dp, top = 22.dp, bottom = 10.dp),
        verticalAlignment = Alignment.Bottom,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge)
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (action != null) {
            Row(
                modifier = Modifier.clickable(onClick = onAction),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(2.dp)
            ) {
                Text(action, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(16.dp))
            }
        }
    }
}

@Composable
private fun FeaturedSpotCard(spot: Attraction, onClick: () -> Unit) {
    Column(
        modifier = Modifier
            .width(220.dp)
            .clip(RoundedCornerShape(22.dp))
            .background(MaterialTheme.colorScheme.surface)
            .pressScaleClickable(onClick)
            .padding(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        AttractionArtwork(spot, modifier = Modifier.fillMaxWidth().height(126.dp), corner = 18.dp, glyphSize = 48.sp)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(spot.name, style = MaterialTheme.typography.titleSmall)
                Text(spot.city, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                Icon(Icons.Filled.Star, contentDescription = null, tint = Color(0xFFC79A55), modifier = Modifier.size(14.dp))
                Text(spot.rating, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun CityCard(city: String, color: Color, onClick: () -> Unit) {
    Surface(
        modifier = Modifier
            .width(120.dp)
            .height(82.dp)
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onClick),
        color = color.copy(alpha = 0.86f),
        shape = RoundedCornerShape(18.dp)
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.Bottom
        ) {
            Text(city, color = Color.White, style = MaterialTheme.typography.titleMedium)
            Text("去看看", color = Color.White.copy(alpha = 0.72f), style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
private fun ThemeChip(text: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .clickable(onClick = onClick),
        color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(999.dp),
        border = androidx.compose.foundation.BorderStroke(
            1.dp,
            if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline
        )
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(horizontal = 15.dp, vertical = 9.dp),
            color = if (selected) Color.White else MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.labelLarge
        )
    }
}

@Composable
private fun ItineraryPreviewCard(onClick: () -> Unit) {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 18.dp, vertical = 22.dp)
            .clip(RoundedCornerShape(24.dp))
            .clickable(onClick = onClick),
        color = MaterialTheme.colorScheme.primary,
        shape = RoundedCornerShape(24.dp)
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 18.dp, vertical = 18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Surface(modifier = Modifier.size(48.dp), shape = CircleShape, color = Color.White.copy(alpha = 0.16f)) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(Icons.Filled.CalendarMonth, contentDescription = null, tint = Color.White)
                }
            }
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text("我的桂林 3 日行程", color = Color.White, style = MaterialTheme.typography.titleMedium)
                Text("象鼻山 · 漓江 · 阳朔 · 龙脊梯田", color = Color.White.copy(alpha = 0.72f), style = MaterialTheme.typography.bodySmall)
            }
            Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = null, tint = Color.White)
        }
    }
}

@Composable
private fun TipsCard(onOpenReviews: () -> Unit) {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 18.dp),
        shape = RoundedCornerShape(22.dp),
        color = MaterialTheme.colorScheme.surface
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Filled.Explore, contentDescription = null, tint = MaterialTheme.colorScheme.secondary)
                Text("旅行灵感", style = MaterialTheme.typography.titleSmall)
            }
            Text(
                "清晨的漓江容易起雾，想拍水墨感建议 7:00 前出发；阳朔西街适合傍晚之后慢慢逛。",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            TextButton(onClick = onOpenReviews) {
                Text("看看大家的真实游记")
            }
        }
    }
}

@Composable
private fun SearchDialog(
    query: String,
    onQueryChange: (String) -> Unit,
    results: List<Attraction>,
    onDismiss: () -> Unit,
    onOpenAll: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("去哪儿走走？") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = query,
                    onValueChange = onQueryChange,
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("景点、城市或主题") },
                    singleLine = true
                )
                Text(
                    if (results.isEmpty()) "暂时没有匹配的目的地" else "找到 ${results.size} 个目的地",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                results.take(3).forEach { spot ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .clickable(onClick = onOpenAll)
                            .padding(vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        AttractionArtwork(spot, modifier = Modifier.size(44.dp), corner = 12.dp, glyphSize = 18.sp)
                        Column {
                            Text(spot.name, style = MaterialTheme.typography.titleSmall)
                            Text("${spot.city} · ${spot.tag}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onOpenAll) { Text("查看全部") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } }
    )
}

@Composable
private fun AttractionsSheet(spots: List<Attraction>, onDismiss: () -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(max = 620.dp)
                .padding(horizontal = 18.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text("景点列表", style = MaterialTheme.typography.titleLarge)
            Text("桂林与全国精选目的地", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            LazyColumn(
                modifier = Modifier.fillMaxWidth(),
                contentPadding = PaddingValues(bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(spots, key = { it.id }) { spot ->
                    Surface(
                        shape = RoundedCornerShape(18.dp),
                        color = MaterialTheme.colorScheme.surface
                    ) {
                        Row(
                            modifier = Modifier.padding(10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            AttractionArtwork(spot, modifier = Modifier.size(76.dp), corner = 14.dp, glyphSize = 26.sp)
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text(spot.name, style = MaterialTheme.typography.titleSmall)
                                Text("${spot.city} · ${spot.duration}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                Text(spot.description, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }
    }
}