@file:OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)

package com.example.sightsage.ui.screens

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.content.pm.PackageManager
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Flag
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.MyLocation
import androidx.compose.material.icons.filled.NearMe
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Route
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.ContextCompat
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.amap.api.location.AMapLocation
import com.amap.api.location.AMapLocationClient
import com.amap.api.location.AMapLocationListener
import com.amap.api.maps.AMap
import com.amap.api.maps.CameraUpdateFactory
import com.amap.api.maps.MapView
import com.amap.api.maps.model.Circle
import com.amap.api.maps.model.CircleOptions
import com.amap.api.maps.model.LatLng
import com.amap.api.maps.model.PolylineOptions
import com.example.sightsage.domain.model.AgentRouteInfo
import com.example.sightsage.domain.model.AgentRouteOption
import com.example.sightsage.domain.model.AgentRouteSegment
import com.example.sightsage.domain.model.AppLocationInfo
import com.example.sightsage.location.buildAmapLocationOption
import com.example.sightsage.location.isFallbackLocation
import com.example.sightsage.location.isReliableLocation
import com.example.sightsage.location.locationRank
import com.example.sightsage.location.resolveLocationInfo
import com.example.sightsage.location.resolveLocationTitle
import com.example.sightsage.ui.components.PageScaffold
import com.example.sightsage.ui.components.Pill
import com.example.sightsage.ui.components.ScreenBackground
import com.example.sightsage.ui.components.Tag
import kotlin.math.roundToInt

private val scenicCenter = LatLng(39.918, 116.414)
private const val streetZoom = 18f
private const val maxStreetZoom = 19f

@Immutable
private data class RouteStop(
    val title: String,
    val subtitle: String,
    val point: LatLng
)

@Immutable
private data class RouteOption(
    val id: String,
    val title: String,
    val category: String,
    val duration: String,
    val distanceKm: Double,
    val tags: List<String>,
    val description: String,
    val stops: List<RouteStop>,
    val isUserCreated: Boolean = false
)

@Immutable
private data class LocationUiState(
    val title: String = "",
    val detail: String = "正在获取当前位置",
    val hasPermission: Boolean = false,
    val currentPoint: LatLng? = null,
    val locationInfo: AppLocationInfo? = null
)

@Immutable
private data class RoutePlan(
    val route: RouteOption,
    val startLabel: String,
    val approachMinutes: Int,
    val totalMinutes: Int,
    val summary: String
)

private enum class RouteSubPage {
    Map,
    Planner
}

private val defaultRouteOptions = listOf(
    RouteOption(
        id = "classic_landmark",
        title = "经典地标",
        category = "历史",
        duration = "约 3 小时",
        distanceKm = 3.6,
        tags = listOf("地标", "首访", "慢走"),
        description = "串联主要地标和核心街区，适合第一次到访时快速建立整体印象。",
        stops = listOf(
            RouteStop("东城门", "常规起点", LatLng(39.915, 116.404)),
            RouteStop("文庙广场", "核心地标", LatLng(39.918, 116.414)),
            RouteStop("古道观景台", "收尾视角佳", LatLng(39.922, 116.426))
        )
    ),
    RouteOption(
        id = "lakeside_walk",
        title = "湖畔散步",
        category = "自然",
        duration = "约 2.5 小时",
        distanceKm = 2.9,
        tags = listOf("散步", "拍照", "开阔"),
        description = "路线平缓开阔，适合大多数游客轻松浏览景观与水岸区域。",
        stops = listOf(
            RouteStop("游客中心", "出发方便", LatLng(39.913, 116.409)),
            RouteStop("湖畔栈道", "景观开阔", LatLng(39.917, 116.418)),
            RouteStop("水岸草坡", "适合停留", LatLng(39.921, 116.423))
        )
    ),
    RouteOption(
        id = "flavor_walk",
        title = "风味顺路",
        category = "美食",
        duration = "约 2 小时",
        distanceKm = 2.1,
        tags = listOf("小吃", "顺路", "补给"),
        description = "覆盖热门餐饮和轻松打卡点，适合常规用餐与中途补给。",
        stops = listOf(
            RouteStop("南市小吃街", "餐饮集中", LatLng(39.914, 116.412)),
            RouteStop("夜市牌楼", "氛围热闹", LatLng(39.917, 116.419)),
            RouteStop("河岸茶铺", "适合收尾", LatLng(39.919, 116.424))
        )
    ),
    RouteOption(
        id = "restroom_service",
        title = "卫生间便捷",
        category = "服务",
        duration = "约 1.5 小时",
        distanceKm = 1.8,
        tags = listOf("卫生间", "补给", "便捷"),
        description = "围绕卫生间、补给点和游客服务点组织，适合先熟悉基础设施。",
        stops = listOf(
            RouteStop("游客中心", "问询与补给", LatLng(39.913, 116.409)),
            RouteStop("中心卫生间", "主要服务点", LatLng(39.917, 116.413)),
            RouteStop("湖畔服务站", "补水与休息", LatLng(39.920, 116.419))
        )
    )
)

private val plannerFilters = listOf("全部", "历史", "自然", "美食", "服务", "我的")

@Composable
fun RouteMapScreen(
    onMenuClick: () -> Unit,
    bottomBar: @Composable () -> Unit,
    initialLocation: AppLocationInfo = AppLocationInfo(),
    onLocationResolved: (AppLocationInfo) -> Unit = {},
    agentRoute: AgentRouteInfo? = null,
    onSelectAgentRouteOption: (Int) -> Unit = {},
    onClearAgentRoute: () -> Unit = {}
) {
    val context = LocalContext.current
    var currentPage by rememberSaveable { mutableStateOf(RouteSubPage.Map) }
    var searchQuery by rememberSaveable { mutableStateOf("") }
    var selectedFilter by rememberSaveable { mutableStateOf("全部") }
    var selectedRouteId by rememberSaveable { mutableStateOf(defaultRouteOptions.first().id) }
    var activePlan by remember { mutableStateOf<RoutePlan?>(null) }
    var detailRoute by remember { mutableStateOf<RouteOption?>(null) }
    var showCreateMineDialog by remember { mutableStateOf(false) }
    var selectedAgentSegmentIndex by rememberSaveable { mutableStateOf<Int?>(null) }
    var showLocationCard by rememberSaveable { mutableStateOf(true) }
    var lastPlannerRouteKey by rememberSaveable { mutableStateOf<String?>(null) }
    val myRoutes = remember { mutableStateListOf<RouteOption>() }
    val hasInitialLocation = remember(initialLocation) {
        initialLocation.source == "amap_sdk" ||
            initialLocation.latitude != null ||
            initialLocation.longitude != null
    }
    var locationUi by remember(initialLocation) {
        mutableStateOf(
            LocationUiState(
                title = if (hasInitialLocation) initialLocation.displayName.trim() else "",
                detail = if (hasInitialLocation) "已定位到附近街区" else "应用启动后会自动尝试定位到当前街区",
                hasPermission = hasInitialLocation,
                currentPoint = if (hasInitialLocation && initialLocation.latitude != null && initialLocation.longitude != null) {
                    LatLng(initialLocation.latitude, initialLocation.longitude)
                } else {
                    null
                },
                locationInfo = initialLocation.takeIf { hasInitialLocation }
            )
        )
    }
    val hasLocationPermission = remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED ||
                ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        )
    }
    val pageLifecycleOwner = LocalLifecycleOwner.current

    DisposableEffect(pageLifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                hasLocationPermission.value =
                    ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED ||
                        ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
            }
        }
        pageLifecycleOwner.lifecycle.addObserver(observer)
        onDispose { pageLifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val showingMine = selectedFilter == "我的"
    val visibleRoutes = remember(searchQuery, selectedFilter, myRoutes.size) {
        val source = if (showingMine) myRoutes.toList() else defaultRouteOptions
        source
            .filter { matchesPlannerFilter(it, searchQuery, selectedFilter) }
            .sortedBy { route -> if (!showingMine && route.category == "服务") 1 else 0 }
    }

    val selectedRoute = visibleRoutes.firstOrNull { it.id == selectedRouteId }
        ?: if (showingMine) myRoutes.firstOrNull { it.id == selectedRouteId } else defaultRouteOptions.firstOrNull { it.id == selectedRouteId }
        ?: visibleRoutes.firstOrNull()
        ?: if (showingMine) null else defaultRouteOptions.first()
    val currentAgentRouteKey = agentRouteKey(agentRoute)

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { result ->
        val granted = result[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            result[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        hasLocationPermission.value = granted
        if (!granted) {
            locationUi = LocationUiState(detail = "请允许定位权限后再试")
            onLocationResolved(AppLocationInfo(source = "permission_denied"))
        }
    }

    LaunchedEffect(currentPage, hasLocationPermission.value) {
        if (currentPage == RouteSubPage.Map && !hasLocationPermission.value) {
            permissionLauncher.launch(
                arrayOf(
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION
                )
            )
        }
    }

    LaunchedEffect(currentAgentRouteKey) {
        if (currentAgentRouteKey == null) {
            lastPlannerRouteKey = null
        } else if (currentAgentRouteKey != lastPlannerRouteKey) {
            lastPlannerRouteKey = currentAgentRouteKey
            currentPage = RouteSubPage.Planner
            selectedAgentSegmentIndex = null
        }
    }

    PageScaffold(
        title = if (currentPage == RouteSubPage.Map) "路线地图" else "路径规划",
        onMenuClick = onMenuClick,
        bottomBar = bottomBar
    ) { padding ->
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            if (currentPage == RouteSubPage.Map) {
                MapBrowseContent(
                    padding = padding,
                    locationUi = locationUi,
                    hasPlan = activePlan != null,
                    selectedRoute = selectedRoute ?: defaultRouteOptions.first(),
                    activePlan = activePlan,
                    agentRoute = agentRoute,
                    selectedAgentSegmentIndex = selectedAgentSegmentIndex,
                    hasLocationPermission = hasLocationPermission.value,
                    onShowMap = { currentPage = RouteSubPage.Map },
                    onShowPlanner = { currentPage = RouteSubPage.Planner },
                    onRecenter = {
                        if (!hasLocationPermission.value) {
                            permissionLauncher.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION))
                        }
                    },
                    onClearPlan = { activePlan = null },
                    onRequestPermission = {
                        permissionLauncher.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION))
                    },
                    showLocationCard = showLocationCard,
                    onToggleLocationCard = { showLocationCard = !showLocationCard },
                    onLocationStateChanged = {
                        locationUi = it
                        onLocationResolved(
                            it.locationInfo ?: AppLocationInfo(
                                displayName = it.title,
                                latitude = it.currentPoint?.latitude,
                                longitude = it.currentPoint?.longitude,
                                source = "route_map"
                            )
                        )
                        activePlan = activePlan?.let { plan -> buildRoutePlan(plan.route, it) }
                    }
                )
            } else {
                RoutePlannerContent(
                    padding = padding,
                    searchQuery = searchQuery,
                    onSearchQueryChange = { searchQuery = it },
                    selectedFilter = selectedFilter,
                    onSelectFilter = { selectedFilter = it },
                    locationUi = locationUi,
                    hasPlan = activePlan != null,
                    selectedRoute = selectedRoute,
                    visibleRoutes = visibleRoutes,
                    activePlan = activePlan?.takeIf { plan -> selectedRoute?.id == plan.route.id },
                    agentRoute = agentRoute,
                    selectedAgentSegmentIndex = selectedAgentSegmentIndex,
                    onShowMap = { currentPage = RouteSubPage.Map },
                    onShowPlanner = { currentPage = RouteSubPage.Planner },
                    onRecenter = {
                        if (!hasLocationPermission.value) {
                            permissionLauncher.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION))
                        }
                    },
                    onClearPlan = { activePlan = null },
                    onPlanRoute = { route ->
                        selectedRouteId = route.id
                        activePlan = buildRoutePlan(route, locationUi)
                    },
                    onSelectRoute = { route ->
                        selectedRouteId = route.id
                        activePlan = null
                    },
                    onSelectAgentRouteOption = onSelectAgentRouteOption,
                    onOpenExternalNavigation = { url -> openExternalRoute(context, url) },
                    onClearAgentRoute = {
                        lastPlannerRouteKey = null
                        selectedAgentSegmentIndex = null
                        onClearAgentRoute()
                    },
                    onSelectAgentSegment = { selectedAgentSegmentIndex = it },
                    onOpenCreateMine = { showCreateMineDialog = true },
                    onDeleteMine = { route ->
                        myRoutes.removeAll { it.id == route.id }
                        if (selectedRouteId == route.id) {
                            selectedRouteId = defaultRouteOptions.first().id
                            activePlan = null
                        }
                    },
                    onOpenDetail = { detailRoute = it }
                )
            }
        }
    }

    if (showCreateMineDialog) {
        NewMyRouteDialog(
            onDismiss = { showCreateMineDialog = false },
            onCreate = { title, category ->
                val baseRoute = selectedRoute ?: defaultRouteOptions.first()
                val newRoute = createPersonalRoute(baseRoute, title, category, myRoutes.size)
                myRoutes.add(0, newRoute)
                showCreateMineDialog = false
                selectedFilter = "我的"
                selectedRouteId = newRoute.id
                activePlan = null
            }
        )
    }

    detailRoute?.let { route ->
        RouteDetailDialog(
            route = route,
            onDismiss = { detailRoute = null },
            onPlan = {
                selectedRouteId = route.id
                activePlan = buildRoutePlan(route, locationUi)
                detailRoute = null
            }
        )
    }
}

@Composable
private fun RouteWorkspaceTabs(
    currentPage: RouteSubPage,
    onShowMap: () -> Unit,
    onShowPlanner: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(22.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.16f))
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Button(
                onClick = onShowMap,
                modifier = Modifier.weight(1f),
                shape = RoundedCornerShape(16.dp),
                colors = tabButtonColors(currentPage == RouteSubPage.Map)
            ) {
                Text("地图浏览")
            }
            Button(
                onClick = onShowPlanner,
                modifier = Modifier.weight(1f),
                shape = RoundedCornerShape(16.dp),
                colors = tabButtonColors(currentPage == RouteSubPage.Planner)
            ) {
                Text("路径规划")
            }
        }
    }
}

@Composable
private fun PlannerFilterRow(selectedFilter: String, onSelectFilter: (String) -> Unit) {
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        plannerFilters.forEach { item ->
            Surface(
                modifier = Modifier.clickable { onSelectFilter(item) },
                shape = RoundedCornerShape(999.dp),
                color = if (selectedFilter == item) {
                    MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)
                } else {
                    MaterialTheme.colorScheme.surface
                },
                border = BorderStroke(
                    1.dp,
                    if (selectedFilter == item) {
                        MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)
                    } else {
                        MaterialTheme.colorScheme.outline.copy(alpha = 0.3f)
                    }
                )
            ) {
                Text(
                    item,
                    modifier = Modifier.padding(horizontal = 18.dp, vertical = 12.dp),
                    color = if (selectedFilter == item) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
    }
}

@Composable
private fun MapBrowseContent(
    padding: PaddingValues,
    locationUi: LocationUiState,
    hasPlan: Boolean,
    selectedRoute: RouteOption,
    activePlan: RoutePlan?,
    agentRoute: AgentRouteInfo?,
    selectedAgentSegmentIndex: Int?,
    hasLocationPermission: Boolean,
    onShowMap: () -> Unit,
    onShowPlanner: () -> Unit,
    onRecenter: () -> Unit,
    onClearPlan: () -> Unit,
    onRequestPermission: () -> Unit,
    showLocationCard: Boolean,
    onToggleLocationCard: () -> Unit,
    onLocationStateChanged: (LocationUiState) -> Unit
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .padding(
                top = padding.calculateTopPadding(),
                bottom = padding.calculateBottomPadding()
            )
    ) {
        SafeAmapMapPanel(
            selectedRoute = selectedRoute,
            activePlan = activePlan,
            agentRoute = agentRoute,
            selectedAgentSegmentIndex = selectedAgentSegmentIndex,
            hasLocationPermission = hasLocationPermission,
            onRequestPermission = onRequestPermission,
            onLocationStateChanged = onLocationStateChanged,
            modifier = Modifier.fillMaxSize()
        )
        Column(
            modifier = Modifier
                .align(Alignment.TopCenter)
                .fillMaxWidth()
                .padding(14.dp)
        ) {
            RouteWorkspaceTabs(RouteSubPage.Map, onShowMap, onShowPlanner)
        }
        if (showLocationCard) {
            Column(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(horizontal = 14.dp, vertical = 14.dp),
                horizontalAlignment = Alignment.End,
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Surface(
                    modifier = Modifier
                        .clickable(onClick = onToggleLocationCard),
                    color = MaterialTheme.colorScheme.surface.copy(alpha = 0.96f),
                    shape = RoundedCornerShape(999.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.12f)),
                    shadowElevation = 3.dp
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Icon(Icons.Filled.KeyboardArrowDown, contentDescription = null, modifier = Modifier.size(16.dp), tint = MaterialTheme.colorScheme.primary)
                        Text("隐藏定位信息", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                    }
                }
                LocationSummaryCard(locationUi, hasPlan, onRecenter, onClearPlan)
            }
        } else {
            Surface(
                modifier = Modifier
                    .align(Alignment.BottomStart)
                    .padding(14.dp)
                    .clickable(onClick = onToggleLocationCard),
                color = MaterialTheme.colorScheme.surface.copy(alpha = 0.94f),
                shape = RoundedCornerShape(999.dp),
                shadowElevation = 3.dp
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    Icon(Icons.Filled.LocationOn, contentDescription = null, modifier = Modifier.size(17.dp), tint = MaterialTheme.colorScheme.primary)
                    Text("显示定位信息", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                }
            }
        }
    }
}

@Composable
private fun RoutePlannerContent(
    padding: PaddingValues,
    searchQuery: String,
    onSearchQueryChange: (String) -> Unit,
    selectedFilter: String,
    onSelectFilter: (String) -> Unit,
    locationUi: LocationUiState,
    hasPlan: Boolean,
    selectedRoute: RouteOption?,
    visibleRoutes: List<RouteOption>,
    activePlan: RoutePlan?,
    agentRoute: AgentRouteInfo?,
    selectedAgentSegmentIndex: Int?,
    onShowMap: () -> Unit,
    onShowPlanner: () -> Unit,
    onRecenter: () -> Unit,
    onClearPlan: () -> Unit,
    onPlanRoute: (RouteOption) -> Unit,
    onSelectRoute: (RouteOption) -> Unit,
    onSelectAgentRouteOption: (Int) -> Unit,
    onOpenExternalNavigation: (String) -> Unit,
    onClearAgentRoute: () -> Unit,
    onSelectAgentSegment: (Int?) -> Unit,
    onOpenCreateMine: () -> Unit,
    onDeleteMine: (RouteOption) -> Unit,
    onOpenDetail: (RouteOption) -> Unit
) {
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
            RouteWorkspaceTabs(RouteSubPage.Planner, onShowMap, onShowPlanner)
        }
        item {
            LocationSummaryCard(locationUi, hasPlan, onRecenter, onClearPlan)
        }
        agentRoute?.let { route ->
            item {
                AgentRoutePlanCard(
                    routeInfo = route,
                    onSelectOption = onSelectAgentRouteOption,
                    onOpenNavigation = onOpenExternalNavigation,
                    onClear = onClearAgentRoute
                )
            }
            if (route.effectiveSegments.isNotEmpty()) {
                item {
                    AgentRouteSegmentTimeline(
                        routeInfo = route,
                        selectedSegmentIndex = selectedAgentSegmentIndex,
                        onSelectSegment = onSelectAgentSegment
                    )
                }
            }
        }
        item {
            OutlinedTextField(
                value = searchQuery,
                onValueChange = onSearchQueryChange,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("搜索路径") },
                singleLine = true,
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                shape = RoundedCornerShape(18.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = MaterialTheme.colorScheme.primary,
                    unfocusedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.82f),
                    focusedContainerColor = MaterialTheme.colorScheme.surface,
                    unfocusedContainerColor = MaterialTheme.colorScheme.surface
                )
            )
        }
        item {
            PlannerFilterRow(selectedFilter, onSelectFilter)
        }
        if (selectedFilter == "我的") {
            item {
                Button(
                    onClick = onOpenCreateMine,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(18.dp)
                ) {
                    Text("新建我的路径")
                }
            }
        }
        selectedRoute?.let { route ->
            item {
                CurrentPlanCard(
                    plan = activePlan,
                    route = route,
                    onPlan = { onPlanRoute(route) },
                    onDetail = { onOpenDetail(route) }
                )
            }
        }
        if (visibleRoutes.isEmpty()) {
            item {
                EmptyRouteCard(
                    title = if (selectedFilter == "我的") "暂无我的路径" else "暂无路径",
                    description = if (selectedFilter == "我的") "点击上方按钮创建" else "换个筛选或搜索试试"
                )
            }
        } else {
            items(visibleRoutes, key = { it.id }) { route ->
                PlannerRouteCard(
                    route = route,
                    selected = selectedRoute?.id == route.id,
                    showDelete = route.isUserCreated,
                    onSelect = { onSelectRoute(route) },
                    onPlan = { onPlanRoute(route) },
                    onDetail = { onOpenDetail(route) },
                    onDelete = if (route.isUserCreated) ({ onDeleteMine(route) }) else null
                )
            }
        }
    }
}

@Composable
private fun LocationSummaryCard(
    locationUi: LocationUiState,
    hasPlan: Boolean,
    onRecenter: () -> Unit,
    onClearPlan: () -> Unit
) {
    ElevatedCard(
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)
                ) {
                    Box(modifier = Modifier.padding(10.dp)) {
                        Icon(
                            Icons.Default.LocationOn,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary
                        )
                    }
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        "当前位置",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Text(
                        if (locationUi.title.isBlank()) "定位不可用" else locationUi.title,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                Pill(text = if (locationUi.hasPermission) "已定位" else "未定位", emphasized = locationUi.hasPermission)
            }
            Text(
                locationUi.detail,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = onRecenter,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(16.dp)
                ) {
                    Icon(Icons.Default.MyLocation, contentDescription = null)
                    Spacer(modifier = Modifier.width(8.dp))
                    Text("重新定位")
                }
                TextButton(
                    onClick = onClearPlan,
                    modifier = Modifier.weight(1f),
                    enabled = hasPlan
                ) {
                    Text("清除规划")
                }
            }
        }
    }
}

@Composable
private fun AgentRoutePlanCard(
    routeInfo: AgentRouteInfo,
    onSelectOption: (Int) -> Unit,
    onOpenNavigation: (String) -> Unit,
    onClear: () -> Unit
) {
    val options = routeInfo.options.ifEmpty { listOfNotNull(routeInfo.selectedOption) }
    val selected = routeInfo.selectedOption ?: options.firstOrNull()
    ElevatedCard(
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                "智能问答路线",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold
            )
            Text(
                routeInfo.destination.ifBlank { "已生成路线结果" },
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold
            )
            if (routeInfo.origin.isNotBlank()) {
                Text(
                    "出发地：${routeInfo.origin}",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Text(
                routeInfo.effectiveSummary.ifBlank { "路线已生成，可切换不同出行方式。" },
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            if (options.isNotEmpty()) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    options.forEach { option ->
                        AgentRouteOptionRow(
                            option = option,
                            selected = option.index == routeInfo.selectedOptionIndex,
                            onClick = { onSelectOption(option.index) }
                        )
                    }
                }
            }
            val navigationUrl = buildAmapNavigationUrl(routeInfo)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = { onOpenNavigation(navigationUrl) },
                    modifier = Modifier.weight(1f),
                    enabled = navigationUrl.isNotBlank(),
                    shape = RoundedCornerShape(16.dp)
                ) {
                    Text(if (routeInfo.alreadyArrived) "查看地图" else "打开高德导航")
                }
                TextButton(
                    onClick = onClear,
                    modifier = Modifier.weight(1f)
                ) {
                    Text("清除问答路线")
                }
            }
        }
    }
}

private fun agentRouteKey(route: AgentRouteInfo?): String? {
    if (route == null) return null
    return listOf(
        route.origin,
        route.destination,
        route.summary,
        route.options.joinToString("|") { option ->
            listOf(
                option.index.toString(),
                option.mode,
                option.displayLabel,
                option.summary,
                option.distanceMeters?.toString().orEmpty(),
                option.durationSeconds?.toString().orEmpty(),
                option.deepLinkAppUrl
            ).joinToString("~")
        }
    ).joinToString("::")
}

@Composable
private fun AgentRouteOptionRow(
    option: AgentRouteOption,
    selected: Boolean,
    onClick: () -> Unit
) {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(16.dp),
        color = if (selected) {
            MaterialTheme.colorScheme.primary.copy(alpha = 0.10f)
        } else {
            MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.20f)
        },
        border = BorderStroke(
            1.dp,
            if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.40f)
            else MaterialTheme.colorScheme.outline.copy(alpha = 0.18f)
        )
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    routeModeLabel(option.mode, option.displayLabel),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    formatRouteMetrics(option.distanceMeters, option.durationSeconds),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary
                )
            }
            Text(
                option.summary.ifBlank { "路线入口已准备好" },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis
            )
            if (option.realRouteReasons.isNotEmpty() || option.walkDistanceMeters != null || option.transferCount != null) {
                Text(
                    buildAgentRealRouteDetail(option),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.primary
                )
            }
        }
    }
}

private fun buildAgentRealRouteDetail(option: AgentRouteOption): String {
    val parts = buildList {
        if (option.realRouteIndex != null) add("真实路线 #${option.realRouteIndex + 1}")
        addAll(option.realRouteReasons.take(2))
        option.walkDistanceMeters?.let { add("步行 ${formatDistanceMeters(it)}") }
        option.transferCount?.let { add("换乘 ${it} 次") }
    }
    return parts.joinToString(" · ")
}

@Composable
private fun CurrentPlanCard(
    plan: RoutePlan?,
    route: RouteOption,
    onPlan: () -> Unit,
    onDetail: () -> Unit
) {
    ElevatedCard(
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(
                "当前规划",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(route.title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            Text(
                "${route.category} · ${route.duration} · ${route.distanceKm} km",
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
                if (plan == null) "尚未生成路线" else "${plan.startLabel} · ${plan.totalMinutes} 分钟",
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = onPlan,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(16.dp)
                ) {
                    Text("开始规划")
                }
                TextButton(onClick = onDetail, modifier = Modifier.weight(1f)) {
                    Text("查看详情")
                }
            }
        }
    }
}

@Composable
private fun PlannerRouteCard(
    route: RouteOption,
    selected: Boolean,
    showDelete: Boolean,
    onSelect: () -> Unit,
    onPlan: () -> Unit,
    onDetail: () -> Unit,
    onDelete: (() -> Unit)?
) {
    ElevatedCard(
        modifier = Modifier.border(
            width = if (selected) 2.dp else 1.dp,
            color = if (selected) {
                MaterialTheme.colorScheme.primary.copy(alpha = 0.55f)
            } else {
                MaterialTheme.colorScheme.outline.copy(alpha = 0.14f)
            },
            shape = RoundedCornerShape(24.dp)
        ),
        shape = RoundedCornerShape(24.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.elevatedCardElevation(defaultElevation = if (selected) 6.dp else 2.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                verticalAlignment = Alignment.Top,
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(route.title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Text(
                        "${route.category} · ${route.duration} · ${route.distanceKm} km",
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (selected) {
                    Surface(
                        shape = RoundedCornerShape(999.dp),
                        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.10f),
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.28f))
                    ) {
                        Text(
                            "已选",
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                route.tags.forEach { Tag(text = it) }
                if (route.isUserCreated) {
                    Tag(text = "我的")
                }
            }
            Text(
                route.description,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                PlannerActionChip(
                    label = if (selected) "已选择" else "选择",
                    icon = Icons.Default.Flag,
                    modifier = Modifier.weight(1f),
                    active = selected,
                    onClick = onSelect
                )
                PlannerActionChip(
                    label = "规划",
                    icon = Icons.Default.Route,
                    modifier = Modifier.weight(1f),
                    emphasis = true,
                    onClick = onPlan
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                PlannerActionChip(
                    label = "详情",
                    icon = Icons.Default.NearMe,
                    modifier = Modifier.weight(1f),
                    onClick = onDetail
                )
                if (showDelete && onDelete != null) {
                    PlannerActionChip(
                        label = "删除",
                        icon = Icons.Default.DeleteOutline,
                        modifier = Modifier.weight(1f),
                        accentColor = MaterialTheme.colorScheme.error,
                        onClick = onDelete
                    )
                } else {
                    Spacer(modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun PlannerActionChip(
    label: String,
    icon: ImageVector,
    modifier: Modifier = Modifier,
    active: Boolean = false,
    emphasis: Boolean = false,
    accentColor: Color? = null,
    onClick: () -> Unit
) {
    val tint = accentColor
        ?: if (emphasis || active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant
    val backgroundColor = when {
        accentColor != null -> accentColor.copy(alpha = 0.08f)
        emphasis -> MaterialTheme.colorScheme.primary.copy(alpha = 0.10f)
        active -> MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)
        else -> MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.26f)
    }
    val borderColor = when {
        accentColor != null -> accentColor.copy(alpha = 0.22f)
        active -> MaterialTheme.colorScheme.primary.copy(alpha = 0.25f)
        else -> MaterialTheme.colorScheme.outline.copy(alpha = 0.12f)
    }

    Surface(
        modifier = modifier.clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        color = backgroundColor,
        border = BorderStroke(1.dp, borderColor)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(18.dp))
            Spacer(modifier = Modifier.width(8.dp))
            Text(label, color = tint, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
private fun EmptyRouteCard(title: String, description: String) {
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.36f)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
            Text(description, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun AgentRouteSegmentTimeline(
    routeInfo: AgentRouteInfo,
    selectedSegmentIndex: Int?,
    onSelectSegment: (Int?) -> Unit
) {
    val segments = routeInfo.effectiveSegments
    if (segments.isEmpty()) return
    ElevatedCard(
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    "分段路线",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold
                )
                TextButton(onClick = { onSelectSegment(null) }) {
                    Text("查看全程")
                }
            }
            segments.forEach { segment ->
                AgentRouteSegmentRow(
                    segment = segment,
                    selected = selectedSegmentIndex == segment.index,
                    onSelect = { onSelectSegment(segment.index) }
                )
            }
        }
    }
}

@Composable
private fun AgentRouteSegmentRow(
    segment: AgentRouteSegment,
    selected: Boolean,
    onSelect: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.10f)
        else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.22f),
        border = BorderStroke(
            1.dp,
            if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.42f)
            else MaterialTheme.colorScheme.outline.copy(alpha = 0.14f)
        )
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    segmentTitle(segment),
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    listOf(formatDistanceMeters(segment.distanceMeters), formatDurationSeconds(segment.durationSeconds))
                        .filter { it.isNotBlank() }
                        .joinToString(" / "),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary
                )
            }
            Text(
                segment.instruction.ifBlank { segment.title },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis
            )
            if (segment.startStation.isNotBlank() || segment.endStation.isNotBlank()) {
                Text(
                    listOf(segment.startStation, segment.endStation)
                        .filter { it.isNotBlank() }
                        .joinToString(" -> "),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            TextButton(
                onClick = onSelect,
                enabled = segment.polylinePoints.size >= 2
            ) {
                Text(if (selected) "正在查看本段" else "查看本段导航")
            }
        }
    }
}

private fun segmentTitle(segment: AgentRouteSegment): String {
    if (segment.busLine.isNotBlank()) {
        val stops = segment.stopCount?.let { " · ${it}站" }.orEmpty()
        return "${segment.busLine}$stops"
    }
    return when (segment.type.lowercase()) {
        "walk" -> "步行"
        "transit" -> "公交"
        else -> segment.title.ifBlank { "路线段" }
    }
}

@Composable
private fun MapCard(
    selectedRoute: RouteOption,
    activePlan: RoutePlan?,
    agentRoute: AgentRouteInfo?,
    selectedAgentSegmentIndex: Int?,
    hasLocationPermission: Boolean,
    onRequestPermission: () -> Unit,
    onLocationStateChanged: (LocationUiState) -> Unit
) {
    ElevatedCard(
        shape = RoundedCornerShape(24.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("地图", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(
                    "定位成功后会自动放大到附近街区，尽量减少你手动继续放大的操作。",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            SafeAmapMapPanel(
                selectedRoute = selectedRoute,
                activePlan = activePlan,
                agentRoute = agentRoute,
                selectedAgentSegmentIndex = selectedAgentSegmentIndex,
                hasLocationPermission = hasLocationPermission,
                onRequestPermission = onRequestPermission,
                onLocationStateChanged = onLocationStateChanged,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(332.dp)
            )
        }
    }
}

@Composable
private fun SafeAmapMapPanel(
    selectedRoute: RouteOption,
    activePlan: RoutePlan?,
    agentRoute: AgentRouteInfo?,
    selectedAgentSegmentIndex: Int?,
    hasLocationPermission: Boolean,
    onRequestPermission: () -> Unit,
    onLocationStateChanged: (LocationUiState) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var latestPoint by remember { mutableStateOf<LatLng?>(null) }
    var hasCenteredOnLocation by remember { mutableStateOf(false) }
    val locationCircle = remember { mutableStateOf<Circle?>(null) }
    val mapView = remember {
        MapView(context).apply {
            onCreate(null)
            map.setOnMapLoadedListener {
                android.util.Log.i("SightSageMap", "Amap map loaded")
            }
            map.moveCamera(CameraUpdateFactory.newLatLngZoom(scenicCenter, streetZoom))
            map.isTrafficEnabled = false
            map.uiSettings.isZoomControlsEnabled = false
            map.uiSettings.isScaleControlsEnabled = false
        }
    }

    DisposableEffect(mapView, lifecycleOwner) {
        val observer = object : DefaultLifecycleObserver {
            override fun onResume(owner: LifecycleOwner) {
                mapView.onResume()
            }

            override fun onPause(owner: LifecycleOwner) {
                mapView.onPause()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            runCatching { mapView.onDestroy() }
        }
    }

    DisposableEffect(mapView, selectedRoute, activePlan, agentRoute, selectedAgentSegmentIndex) {
        renderMapState(mapView.map, activePlan, agentRoute, selectedAgentSegmentIndex)
        onDispose { }
    }

    DisposableEffect(mapView, latestPoint, selectedRoute, activePlan, agentRoute, selectedAgentSegmentIndex) {
        locationCircle.value?.remove()
        locationCircle.value = latestPoint?.let { point ->
            mapView.map.addCircle(
                CircleOptions()
                    .center(point)
                    .radius(6.0)
                    .fillColor(0xCC1565C0.toInt())
                    .strokeColor(0xFFFFFFFF.toInt())
                    .strokeWidth(3f)
            )
        }
        onDispose { }
    }

    DisposableEffect(mapView, hasLocationPermission) {
        if (!hasLocationPermission) {
            onLocationStateChanged(LocationUiState(detail = "需要定位权限后才能在地图中显示当前位置"))
            onDispose { }
        } else {
            val locationClient = runCatching { AMapLocationClient(context.applicationContext) }.getOrNull()
            if (locationClient == null) {
                onLocationStateChanged(LocationUiState(detail = "定位客户端初始化失败，请检查高德 Key 配置"))
                onDispose { }
            } else {
                val handler = Handler(Looper.getMainLooper())
                var bestLocation: AMapLocation? = null
                val listener = object : AMapLocationListener {
                    override fun onLocationChanged(location: AMapLocation?) {
                        if (location == null) return
                        android.util.Log.i(
                            "SightSageLocation",
                            "route_map code=${location.errorCode} type=${location.locationType} " +
                                "acc=${location.accuracy} lat=${location.latitude} lng=${location.longitude}"
                        )
                        if (location.errorCode != 0) {
                            onLocationStateChanged(LocationUiState(detail = "定位失败，错误码 ${location.errorCode}"))
                            return
                        }
                        val currentBest = bestLocation
                        bestLocation = when {
                            currentBest == null -> location
                            locationRank(location) > locationRank(currentBest) -> location
                            locationRank(location) == locationRank(currentBest) &&
                                location.accuracy < currentBest.accuracy -> location
                            else -> currentBest
                        }

                        if (isReliableLocation(location)) {
                            val point = LatLng(location.latitude, location.longitude)
                            latestPoint = point
                            if (!hasCenteredOnLocation) {
                                hasCenteredOnLocation = true
                                mapView.map.animateCamera(
                                    CameraUpdateFactory.newLatLngZoom(point, maxStreetZoom)
                                )
                            }
                            onLocationStateChanged(
                                LocationUiState(
                                    title = resolveLocationTitle(location),
                                    detail = "定位成功，已持续更新当前位置",
                                    hasPermission = true,
                                    currentPoint = point,
                                    locationInfo = resolveLocationInfo(location)
                                )
                            )
                        }
                    }
                }

                locationClient.setLocationOption(buildAmapLocationOption(singleShot = false))
                locationClient.setLocationListener(listener)
                runCatching { locationClient.startLocation() }

                handler.postDelayed({
                    val fallbackLocation = bestLocation?.takeIf(::isFallbackLocation)
                    if (fallbackLocation != null) {
                        val fallbackPoint = LatLng(fallbackLocation.latitude, fallbackLocation.longitude)
                        latestPoint = fallbackPoint
                        onLocationStateChanged(
                            LocationUiState(
                                title = resolveLocationTitle(fallbackLocation),
                                detail = "定位精度一般，正在继续等待更精确的位置",
                                hasPermission = true,
                                currentPoint = fallbackPoint,
                                locationInfo = resolveLocationInfo(fallbackLocation)
                            )
                        )
                    } else {
                        Toast.makeText(context, "定位信号较弱，请到开阔处或开启精确位置", Toast.LENGTH_SHORT).show()
                    }
                }, 20_000)

                onDispose {
                    handler.removeCallbacksAndMessages(null)
                    runCatching { locationClient.unRegisterLocationListener(listener) }
                    runCatching { locationClient.stopLocation() }
                    runCatching { locationClient.onDestroy() }
                }
            }
        }
    }

    Column(
        modifier = modifier,
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Surface(shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface) {
            Box {
                AndroidView(
                    factory = { mapView },
                    modifier = Modifier.fillMaxSize()
                )
                MapFloatingControls(
                    modifier = Modifier
                        .align(Alignment.CenterEnd)
                        .padding(end = 14.dp),
                    onZoomIn = {
                        val zoom = (mapView.map.cameraPosition.zoom + 1f).coerceAtMost(21f)
                        mapView.map.animateCamera(CameraUpdateFactory.zoomTo(zoom))
                    },
                    onZoomOut = {
                        val zoom = (mapView.map.cameraPosition.zoom - 1f).coerceAtLeast(4f)
                        mapView.map.animateCamera(CameraUpdateFactory.zoomTo(zoom))
                    },
                    onLocate = {
                        val point = latestPoint ?: scenicCenter
                        mapView.map.animateCamera(CameraUpdateFactory.newLatLngZoom(point, maxStreetZoom))
                    }
                )
            }
        }
        if (!hasLocationPermission) {
            Button(
                onClick = onRequestPermission,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(16.dp)
            ) {
                Text("开启定位权限")
            }
        }
    }
}

@SuppressLint("MissingPermission")
private fun renderMapState(
    map: AMap,
    activePlan: RoutePlan?,
    agentRoute: AgentRouteInfo?,
    selectedAgentSegmentIndex: Int?
) {
    map.clear()

    val agentPoints = agentRoutePolyline(agentRoute, selectedAgentSegmentIndex)
    if (agentPoints.size >= 2) {
        map.addCircle(
            CircleOptions()
                .center(agentPoints.first())
                .radius(16.0)
                .fillColor(0xFF1565C0.toInt())
                .strokeWidth(0f)
        )
        map.addCircle(
            CircleOptions()
                .center(agentPoints.last())
                .radius(14.0)
                .fillColor(0xFF2E7D32.toInt())
                .strokeWidth(0f)
        )
        map.addPolyline(
            PolylineOptions()
                .addAll(agentPoints)
                .width(14f)
                .color(0xCC1565C0.toInt())
        )
        map.animateCamera(CameraUpdateFactory.newLatLngZoom(agentPoints.first(), streetZoom))
        return
    }

    val routeStops = activePlan?.route?.stops.orEmpty()
    if (routeStops.size < 2) return

    routeStops.forEachIndexed { index, stop ->
        map.addCircle(
            CircleOptions()
                .center(stop.point)
                .radius(if (index == 0) 16.0 else 12.0)
                .fillColor(if (index == 0) 0xFF1565C0.toInt() else 0xFF5C6BC0.toInt())
                .strokeWidth(0f)
        )
    }

    map.addPolyline(
        PolylineOptions()
            .addAll(routeStops.map { it.point })
            .width(14f)
            .color(0xCC1565C0.toInt())
    )
    map.animateCamera(CameraUpdateFactory.newLatLngZoom(routeStops.first().point, streetZoom))
}

private fun agentRoutePolyline(agentRoute: AgentRouteInfo?, selectedSegmentIndex: Int? = null): List<LatLng> {
    if (selectedSegmentIndex != null) {
        val segmentPoints = agentRoute
            ?.effectiveSegments
            ?.firstOrNull { it.index == selectedSegmentIndex }
            ?.polylinePoints
            ?.takeIf { it.size >= 2 }
        if (segmentPoints != null) {
            return segmentPoints.map { LatLng(it.latitude, it.longitude) }
        }
    }
    val points = agentRoute
        ?.selectedOption
        ?.polylinePoints
        ?.takeIf { it.size >= 2 }
        ?: agentRoute?.options?.firstOrNull { it.polylinePoints.size >= 2 }?.polylinePoints
        ?: emptyList()
    return points.map { LatLng(it.latitude, it.longitude) }
}



@Composable
private fun MapFloatingControls(
    modifier: Modifier = Modifier,
    onZoomIn: () -> Unit,
    onZoomOut: () -> Unit,
    onLocate: () -> Unit
) {
    Column(
        modifier = modifier,
        verticalArrangement = Arrangement.spacedBy(14.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        MapControlButton(icon = Icons.Default.Add, onClick = onZoomIn)
        MapControlButton(icon = Icons.Default.Remove, onClick = onZoomOut)
        MapControlButton(icon = Icons.Default.MyLocation, onClick = onLocate)
    }
}

@Composable
private fun MapControlButton(
    icon: ImageVector,
    onClick: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.96f),
        shadowElevation = 10.dp
    ) {
        Box(
            modifier = Modifier
                .size(58.dp)
                .clickable(onClick = onClick),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}

private fun buildRoutePlan(route: RouteOption, locationUi: LocationUiState): RoutePlan {
    val startLabel = locationUi.title.ifBlank { "游客中心" }
    val start = locationUi.currentPoint
    val destination = route.stops.firstOrNull()?.point
    val approachMinutes = if (start == null || destination == null) {
        8
    } else {
        val latGap = kotlin.math.abs(start.latitude - destination.latitude)
        val lngGap = kotlin.math.abs(start.longitude - destination.longitude)
        ((latGap + lngGap) * 11_000).roundToInt().coerceIn(3, 20)
    }
    val walkingMinutes = (route.distanceKm * 18).roundToInt().coerceAtLeast(12)
    return RoutePlan(
        route = route,
        startLabel = startLabel,
        approachMinutes = approachMinutes,
        totalMinutes = approachMinutes + walkingMinutes,
        summary = "从${startLabel}出发，先前往${route.stops.firstOrNull()?.title ?: route.title}，全程约 ${approachMinutes + walkingMinutes} 分钟。"
    )
}

private fun matchesPlannerFilter(route: RouteOption, query: String, selectedFilter: String): Boolean {
    val filterMatched = selectedFilter == "全部" || selectedFilter == "我的" || route.category == selectedFilter
    if (!filterMatched) return false
    if (query.isBlank()) return true
    return buildString {
        append(route.title)
        append(route.category)
        append(route.description)
        route.tags.forEach(::append)
        route.stops.forEach {
            append(it.title)
            append(it.subtitle)
        }
    }.contains(query.trim(), ignoreCase = true)
}

private fun createPersonalRoute(baseRoute: RouteOption, title: String, category: String, index: Int): RouteOption {
    return baseRoute.copy(
        id = "mine_${index}_${System.currentTimeMillis()}",
        title = title.ifBlank { "我的路径 ${index + 1}" },
        category = category.ifBlank { "我的" },
        tags = listOf("自定义", "我的") + baseRoute.tags.take(2),
        description = "由当前路径快速生成，可作为后续 agent 自动生成规划卡片的承载对象。",
        isUserCreated = true
    )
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

private fun formatRouteMetrics(distanceMeters: Int?, durationSeconds: Int?): String {
    val parts = listOf(
        formatDistanceMeters(distanceMeters),
        formatDurationSeconds(durationSeconds)
    ).filter { it.isNotBlank() }
    return parts.joinToString(" / ").ifBlank { "点击切换" }
}

private fun formatDistanceMeters(distanceMeters: Int?): String {
    if (distanceMeters == null) return ""
    return if (distanceMeters >= 1000) {
        String.format("%.1f km", distanceMeters / 1000.0)
    } else {
        "${distanceMeters} m"
    }
}

private fun formatDurationSeconds(durationSeconds: Int?): String {
    if (durationSeconds == null) return ""
    val totalMinutes = durationSeconds / 60
    if (totalMinutes < 60) return "${totalMinutes} 分钟"
    val hours = totalMinutes / 60
    val remainMinutes = totalMinutes % 60
    return if (remainMinutes == 0) {
        "${hours} 小时"
    } else {
        "${hours} 小时 ${remainMinutes} 分钟"
    }
}

private fun buildAmapNavigationUrl(routeInfo: AgentRouteInfo): String {
    val direct = routeInfo.effectiveDeepLinkAppUrl.trim()
    if (direct.isNotBlank()) return direct

    val points = routeInfo.selectedOption?.polylinePoints.orEmpty()
        .ifEmpty { routeInfo.options.firstOrNull { it.polylinePoints.size >= 2 }?.polylinePoints.orEmpty() }
    if (points.size >= 2) {
        val from = points.first()
        val to = points.last()
        val mode = when (routeInfo.effectiveMode) {
            "walking" -> "walk"
            "driving" -> "car"
            "riding" -> "ride"
            "transit" -> "bus"
            else -> "walk"
        }
        return Uri.parse("https://uri.amap.com/navigation").buildUpon()
            .appendQueryParameter("from", "${from.longitude},${from.latitude},起点")
            .appendQueryParameter("to", "${to.longitude},${to.latitude},${routeInfo.destination.ifBlank { "终点" }}")
            .appendQueryParameter("mode", mode)
            .appendQueryParameter("policy", "1")
            .appendQueryParameter("src", "SightSage")
            .appendQueryParameter("coordinate", "gaode")
            .appendQueryParameter("callnative", "1")
            .build()
            .toString()
    }

    return Uri.parse("https://uri.amap.com/search").buildUpon()
        .appendQueryParameter("keyword", routeInfo.destination.ifBlank { "目的地" })
        .appendQueryParameter("src", "SightSage")
        .appendQueryParameter("callnative", "1")
        .build()
        .toString()
}

private fun openExternalRoute(context: android.content.Context, url: String) {
    val target = url.trim()
    if (target.isBlank()) return
    runCatching {
        context.startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(target)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
        )
    }.onFailure {
        Toast.makeText(context, "无法打开高德导航，请确认已安装高德地图或系统浏览器", Toast.LENGTH_SHORT).show()
    }
}

@Composable
private fun tabButtonColors(selected: Boolean) = ButtonDefaults.buttonColors(
    containerColor = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
    contentColor = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface
)

@Composable
private fun NewMyRouteDialog(
    onDismiss: () -> Unit,
    onCreate: (String, String) -> Unit
) {
    var title by remember { mutableStateOf("") }
    var category by remember { mutableStateOf("我的") }

    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .padding(20.dp),
            shape = RoundedCornerShape(24.dp),
            color = MaterialTheme.colorScheme.surface
        ) {
            Column(
                modifier = Modifier.padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Text("新建路径", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("例如：午后慢走") },
                    singleLine = true
                )
                OutlinedTextField(
                    value = category,
                    onValueChange = { category = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("分类") },
                    singleLine = true
                )
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    TextButton(onClick = onDismiss, modifier = Modifier.weight(1f)) {
                        Text("取消")
                    }
                    Button(
                        onClick = { onCreate(title.trim(), category.trim()) },
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(16.dp)
                    ) {
                        Icon(Icons.Default.Add, contentDescription = null)
                        Spacer(modifier = Modifier.width(6.dp))
                        Text("创建")
                    }
                }
            }
        }
    }
}

@Composable
private fun RouteDetailDialog(
    route: RouteOption,
    onDismiss: () -> Unit,
    onPlan: () -> Unit
) {
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .padding(20.dp),
            shape = RoundedCornerShape(24.dp),
            color = MaterialTheme.colorScheme.surface
        ) {
            Column(
                modifier = Modifier.padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Text(route.title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                Text(
                    "${route.category} · ${route.duration} · ${route.distanceKm} km",
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Text(route.description, color = MaterialTheme.colorScheme.onSurfaceVariant)
                route.stops.forEachIndexed { index, stop ->
                    Surface(
                        shape = RoundedCornerShape(18.dp),
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.28f)
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Pill(text = "${index + 1}", emphasized = true)
                            Column(modifier = Modifier.weight(1f)) {
                                Text(stop.title, fontWeight = FontWeight.SemiBold)
                                Text(stop.subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    TextButton(onClick = onDismiss, modifier = Modifier.weight(1f)) {
                        Text("关闭")
                    }
                    Button(
                        onClick = onPlan,
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(16.dp)
                    ) {
                        Text("生成规划")
                    }
                }
            }
        }
    }
}
