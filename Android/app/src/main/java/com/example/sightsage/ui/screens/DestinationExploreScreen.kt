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
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.WbSunny
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.sightsage.ui.components.AttractionArtwork
import com.example.sightsage.ui.components.SpotDetailSheet
import com.example.sightsage.ui.components.pressScaleClickable
import com.example.sightsage.ui.model.Attraction
import com.example.sightsage.ui.model.AttractionCatalog

@Composable
fun DestinationExploreScreen(
    onBack: () -> Unit,
    onOpenMap: () -> Unit,
    bottomBar: @Composable () -> Unit
) {
    var selectedProvince by rememberSaveable { mutableStateOf("广西") }
    var selectedCity by rememberSaveable { mutableStateOf("全部") }
    var query by rememberSaveable { mutableStateOf("") }
    var selectedSpot by remember { mutableStateOf<Attraction?>(null) }

    val cityOptions = remember(selectedProvince) {
        AttractionCatalog.provinceCities.firstOrNull { it.first == selectedProvince }?.second.orEmpty()
    }

    val visibleSpots = remember(selectedProvince, selectedCity, query) {
        AttractionCatalog.all.filter { spot ->
            val provinceMatch = query.isNotBlank() ||
                AttractionCatalog.provinceOf(spot.city) == selectedProvince
            val cityMatch = query.isNotBlank() || selectedCity == "全部" || spot.city == selectedCity
            val queryMatch = query.isBlank() ||
                spot.name.contains(query, true) ||
                spot.city.contains(query, true) ||
                spot.tag.contains(query, true)
            provinceMatch && cityMatch && queryMatch
        }
    }
    val grouped = visibleSpots.groupBy { it.city }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = bottomBar
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(bottom = padding.calculateBottomPadding() + 106.dp)
        ) {
            item {
                DestinationHeader(
                    selectedProvince = selectedProvince,
                    selectedCity = selectedCity,
                    query = query,
                    onQueryChange = { query = it },
                    onBack = onBack
                )
            }
            item {
                ProvinceSelector(
                    selectedProvince = selectedProvince,
                    onSelect = {
                        selectedProvince = it
                        selectedCity = "全部"
                    }
                )
            }
            item {
                CitySelector(
                    cities = cityOptions,
                    selectedCity = selectedCity,
                    onSelect = { selectedCity = it }
                )
            }
            if (visibleSpots.isEmpty()) {
                item {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(40.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text("没有找到匹配的景点，换个关键词试试", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
            grouped.forEach { (city, spots) ->
                item(key = "city-$city") {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(start = 18.dp, end = 18.dp, top = 20.dp, bottom = 8.dp),
                        verticalAlignment = Alignment.Bottom,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Column {
                            Text(city, style = MaterialTheme.typography.titleLarge)
                            Text(
                                "${AttractionCatalog.provinceOf(city)} · ${spots.size} 个精选景点",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        Text(
                            "按城市浏览",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.primary
                        )
                    }
                }
                items(spots, key = { it.id }) { spot ->
                    DestinationSpotRow(
                        spot = spot,
                        onClick = { selectedSpot = spot }
                    )
                }
            }
        }
    }

    selectedSpot?.let { spot ->
        SpotDetailSheet(
            spot = spot,
            onDismiss = { selectedSpot = null },
            onOpenMap = onOpenMap
        )
    }
}

@Composable
private fun DestinationHeader(
    selectedProvince: String,
    selectedCity: String,
    query: String,
    onQueryChange: (String) -> Unit,
    onBack: () -> Unit
) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(bottomStart = 30.dp, bottomEnd = 30.dp),
        color = Color(0xFF244E3C)
    ) {
        Column(
            modifier = Modifier
                .statusBarsPadding()
                .background(
                    Brush.linearGradient(
                        listOf(Color(0xFF244E3C), Color(0xFF3E7158), Color(0xFF79947D))
                    )
                )
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回", tint = Color.White)
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text("山河有韵", color = Color.White, style = MaterialTheme.typography.headlineMedium)
                    Text(
                        "从省份到城市，找到下一站",
                        color = Color.White.copy(alpha = 0.72f),
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                Surface(
                    color = Color.White.copy(alpha = 0.14f),
                    shape = RoundedCornerShape(999.dp)
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Icon(Icons.Filled.WbSunny, contentDescription = null, tint = Color(0xFFF0C674), modifier = Modifier.size(14.dp))
                        Text("22°C 多云", color = Color.White, style = MaterialTheme.typography.labelSmall)
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Surface(color = Color.White.copy(alpha = 0.14f), shape = RoundedCornerShape(999.dp)) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Icon(Icons.Filled.LocationOn, contentDescription = null, tint = Color.White, modifier = Modifier.size(15.dp))
                        Text("$selectedProvince · $selectedCity", color = Color.White, style = MaterialTheme.typography.labelLarge)
                    }
                }
                OutlinedTextField(
                    value = query,
                    onValueChange = onQueryChange,
                    modifier = Modifier.weight(1f),
                    placeholder = { Text("搜索景点/美食", color = Color(0xFF6D786F)) },
                    singleLine = true,
                    leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null, tint = Color(0xFF6D786F)) },
                    shape = RoundedCornerShape(999.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedContainerColor = Color.White.copy(alpha = 0.96f),
                        unfocusedContainerColor = Color.White.copy(alpha = 0.94f),
                        focusedBorderColor = Color.Transparent,
                        unfocusedBorderColor = Color.Transparent
                    )
                )
            }
        }
    }
}

@Composable
private fun ProvinceSelector(selectedProvince: String, onSelect: (String) -> Unit) {
    LazyRow(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        items(AttractionCatalog.provinceCities.map { it.first }) { province ->
            Surface(
                modifier = Modifier.clip(RoundedCornerShape(999.dp)),
                color = if (province == selectedProvince) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface,
                shape = RoundedCornerShape(999.dp)
            ) {
                Text(
                    province,
                    modifier = Modifier
                        .pressScaleClickable { onSelect(province) }
                        .padding(horizontal = 16.dp, vertical = 10.dp),
                    color = if (province == selectedProvince) Color.White else MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.labelLarge
                )
            }
        }
    }
}

@Composable
private fun CitySelector(cities: List<String>, selectedCity: String, onSelect: (String) -> Unit) {
    LazyRow(
        contentPadding = PaddingValues(horizontal = 18.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        items(listOf("全部") + cities) { city ->
            Surface(
                modifier = Modifier.clip(RoundedCornerShape(999.dp)),
                color = if (city == selectedCity) MaterialTheme.colorScheme.secondary.copy(alpha = 0.14f) else MaterialTheme.colorScheme.surface,
                shape = RoundedCornerShape(999.dp),
                border = androidx.compose.foundation.BorderStroke(
                    1.dp,
                    if (city == selectedCity) MaterialTheme.colorScheme.secondary.copy(alpha = 0.32f)
                    else MaterialTheme.colorScheme.outline.copy(alpha = 0.6f)
                )
            ) {
                Text(
                    city,
                    modifier = Modifier
                        .pressScaleClickable { onSelect(city) }
                        .padding(horizontal = 14.dp, vertical = 8.dp),
                    color = if (city == selectedCity) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.labelLarge
                )
            }
        }
    }
}

@Composable
private fun DestinationSpotRow(spot: Attraction, onClick: () -> Unit) {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 18.dp, vertical = 5.dp)
            .clip(RoundedCornerShape(20.dp))
            .pressScaleClickable(onClick),
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(20.dp)
    ) {
        Row(
            modifier = Modifier.padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            AttractionArtwork(
                spot,
                modifier = Modifier.size(94.dp),
                corner = 16.dp,
                glyphSize = 32.sp
            )
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(spot.name, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                        Icon(Icons.Filled.Star, contentDescription = null, tint = Color(0xFFC79A55), modifier = Modifier.size(13.dp))
                        Text(spot.rating, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                Text("${spot.city} · ${spot.tag} · ${spot.duration}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(
                    spot.description,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Icon(
                Icons.AutoMirrored.Filled.ArrowForward,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(18.dp)
            )
        }
    }
}