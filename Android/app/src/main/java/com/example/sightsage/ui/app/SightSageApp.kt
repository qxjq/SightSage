@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Handler
import android.os.Looper
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.BackHandler
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.LocalFireDepartment
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.RateReview
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Popup
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.amap.api.location.AMapLocation
import com.amap.api.location.AMapLocationClient
import com.amap.api.location.AMapLocationListener
import com.example.sightsage.domain.model.AppLocationInfo
import com.example.sightsage.location.buildAmapLocationOption
import com.example.sightsage.location.isFallbackLocation
import com.example.sightsage.location.isReliableLocation
import com.example.sightsage.location.locationRank
import com.example.sightsage.location.resolveLocationInfo
import com.example.sightsage.avatar.XunfeiAvatarConfig
import com.example.sightsage.presentation.AppViewModel
import com.example.sightsage.ui.components.AccountDrawer
import com.example.sightsage.ui.components.BottomTabs
import com.example.sightsage.ui.components.FloatingGuideBubble
import com.example.sightsage.ui.components.GuideAvatarSheet
import com.example.sightsage.ui.model.AppTab
import com.example.sightsage.ui.screens.ChangePasswordScreen
import com.example.sightsage.ui.screens.DestinationExploreScreen
import com.example.sightsage.ui.screens.ExploreReviewsScreen
import com.example.sightsage.ui.screens.HomeDiscoverScreen
import com.example.sightsage.ui.screens.HotInsightsScreen
import com.example.sightsage.ui.screens.ItineraryScreen
import com.example.sightsage.ui.screens.LoginScreen
import com.example.sightsage.ui.screens.ProfileScreen
import com.example.sightsage.ui.screens.RegisterScreen
import com.example.sightsage.ui.screens.RouteMapScreen
import com.example.sightsage.ui.screens.SmartQaScreen
import com.example.sightsage.ui.theme.SightSageTheme
import kotlinx.coroutines.launch

@Composable
fun SightSageApp(viewModel: AppViewModel) {
    val uiState by viewModel.uiState.collectAsState()
    val strings = remember(uiState.language) { viewModel.stringsFor(uiState.language) }

    val isDarkTheme = when (uiState.themeMode) {
        "light" -> false
        "dark" -> true
        else -> isSystemInDarkTheme()
    }

    SightSageTheme(darkTheme = isDarkTheme) {

        if (uiState.authRestoring) {
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Box(
                    modifier = Modifier.fillMaxSize(),
                    contentAlignment = Alignment.Center
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        CircularProgressIndicator()
                        Spacer(modifier = Modifier.height(16.dp))
                        Text(
                            text = if (uiState.language == "zh") "正在恢复登录状态..." else "Restoring your session...",
                            style = MaterialTheme.typography.bodyMedium
                        )
                    }
                }
            }
            return@SightSageTheme
        }

        if (!uiState.isLoggedIn) {
            var authPage by rememberSaveable { mutableStateOf("login") }

            when (authPage) {
                "login" -> LoginScreen(
                    strings = strings,
                    errorMessage = uiState.authErrorMessage,
                    isSubmitting = uiState.authInFlight,
                    onLogin = { phone, password -> viewModel.loginRemote(phone, password) },
                    onInputChanged = viewModel::clearAuthError,
                    onGoToRegister = { authPage = "register" }
                )

                else -> RegisterScreen(
                    strings = strings,
                    errorMessage = uiState.authErrorMessage,
                    isSubmitting = uiState.authInFlight,
                    onRegistered = { name, phone, password ->
                        viewModel.registerRemote(name, phone, password)
                    },
                    onInputChanged = viewModel::clearAuthError,
                    onGoToLogin = { authPage = "login" }
                )
            }
            return@SightSageTheme
        }

        StartupLocationBootstrap(
            accountKey = uiState.accountPhone,
            onLocationResolved = viewModel::setCurrentLocation
        )

        var showChangePassword by remember { mutableStateOf(false) }
        var showGuideSheet by rememberSaveable { mutableStateOf(false) }
        var bubbleOffsetX by rememberSaveable { mutableStateOf(0f) }
        var bubbleOffsetY by rememberSaveable { mutableStateOf(0f) }
        var showQaScreen by rememberSaveable { mutableStateOf(false) }
        var showDestinationExplorer by rememberSaveable { mutableStateOf(false) }
        val avatarConfig = remember { XunfeiAvatarConfig.fromBuildConfig() }
        val openGuideSheet: () -> Unit = { showGuideSheet = true }

        val tabs = remember(strings, uiState.language) {
            val homeLabel = if (uiState.language == "zh") "首页" else "Home"
            val tripLabel = if (uiState.language == "zh") "行程" else "Trips"
            val profileLabel = if (uiState.language == "zh") "个人信息" else "Profile"
            listOf(
                AppTab(key = "home", label = homeLabel, icon = Icons.Filled.Home),
                AppTab(key = "map", label = strings.mapTab, icon = Icons.Filled.Map),
                AppTab(key = "itinerary", label = tripLabel, icon = Icons.Filled.CalendarMonth),
                AppTab(key = "reviews", label = if (uiState.language == "zh") "社区" else "Community", icon = Icons.Filled.RateReview),
                AppTab(key = "profile", label = profileLabel, icon = Icons.Filled.Person)
            )
        }
        val currentTab = tabs.getOrNull(uiState.selectedTabIndex)

        val bottomBar = @Composable {
            BottomTabs(
                tabs = tabs,
                selectedIndex = uiState.selectedTabIndex,
                onSelect = viewModel::selectTab
            )
        }

        BackHandler(enabled = showQaScreen || showDestinationExplorer) {
            showQaScreen = false
            showDestinationExplorer = false
        }

        Box(modifier = Modifier.fillMaxSize()) {
            if (showQaScreen) {
                SmartQaScreen(
                    onMenuClick = { showQaScreen = false },
                    strings = strings,
                    uiState = uiState,
                    onInputChange = viewModel::setQaInput,
                    onSend = viewModel::sendQaMessage,
                    onSuggestionClick = viewModel::sendQaMessage,
                    onOpenRoutePlan = { route, index ->
                        viewModel.openQaRoute(route, index)
                        showQaScreen = false
                    },
                    onOpenFacilityRoute = { facility, candidate ->
                        viewModel.openFacilityRoute(facility, candidate)
                        showQaScreen = false
                    },
                    onToggleSearchMode = viewModel::toggleQaSearchMode,
                    onClearError = viewModel::clearQaError,
                    bottomBar = {}
                )
            } else if (showDestinationExplorer) {
                DestinationExploreScreen(
                    onBack = { showDestinationExplorer = false },
                    onOpenMap = {
                        showDestinationExplorer = false
                        viewModel.selectTab(1)
                    },
                    bottomBar = bottomBar
                )
            } else if (showChangePassword) {
                ChangePasswordScreen(
                    strings = strings,
                    uiState = uiState,
                    onBack = { showChangePassword = false },
                    bottomBar = bottomBar,
                    onSubmit = viewModel::changePasswordRemote
                )
            } else {
                when (currentTab?.key) {
                    "home" -> HomeDiscoverScreen(
                        userName = uiState.accountName,
                        currentLocationName = uiState.currentLocationName,
                        onOpenMap = { viewModel.selectTab(1) },
                        onOpenItinerary = { viewModel.selectTab(2) },
                        onOpenDigitalHuman = openGuideSheet,
                        onOpenQa = { showQaScreen = true },
                        onOpenAttractions = { showDestinationExplorer = true },
                        onOpenReviews = { viewModel.selectTab(3) },
                        bottomBar = bottomBar
                    )

                    "map" -> RouteMapScreen(
                        onMenuClick = { viewModel.selectTab(0) },
                        bottomBar = bottomBar,
                        initialLocation = uiState.currentLocation,
                        onLocationResolved = viewModel::setCurrentLocation,
                        agentRoute = uiState.activeQaRoute,
                        onSelectAgentRouteOption = viewModel::selectActiveQaRouteOption,
                        onClearAgentRoute = viewModel::clearActiveQaRoute
                    )

                    "itinerary" -> ItineraryScreen(
                        onMenuClick = { viewModel.selectTab(0) },
                        onOpenMap = { viewModel.selectTab(1) },
                        onOpenDigitalHuman = openGuideSheet,
                        bottomBar = bottomBar
                    )

                    "profile" -> ProfileScreen(
                        name = uiState.accountName,
                        phone = uiState.accountPhone,
                        accountId = uiState.accountId,
                        currentLocationName = uiState.currentLocationName,
                        strings = strings,
                        onEnterSmartQa = { showQaScreen = true },
                        onEnterMyReviews = {
                            viewModel.selectTab(3)
                            viewModel.setReviewScope("mine")
                        },
                        onEnterDigitalHuman = openGuideSheet,
                        onChangePassword = { showChangePassword = true },
                        onLogout = viewModel::logout,
                        currentLang = uiState.language,
                        onLangChange = viewModel::setLanguage,
                        themeMode = uiState.themeMode,
                        onThemeChange = viewModel::setThemeMode,
                        bottomBar = bottomBar
                    )

                    else -> ExploreReviewsScreen(
                        onMenuClick = { viewModel.selectTab(0) },
                        bottomBar = bottomBar,
                        uiState = uiState,
                        currentLang = uiState.language,
                        strings = strings,
                        onScopeChange = viewModel::setReviewScope,
                        onPeriodChange = viewModel::setReviewPeriod,
                        onQueryChange = viewModel::setReviewQuery,
                        onRefresh = viewModel::refreshReviews,
                        onAddReview = viewModel::addReviewRemote,
                        onDeleteReview = viewModel::deleteReviewRemote,
                        onLikeReview = viewModel::likeReviewRemote,
                        onClearError = viewModel::clearReviewError
                    )
                }
            }

            if (!showGuideSheet) {
                FloatingGuideBubble(
                    onClick = { showGuideSheet = true },
                    offsetX = bubbleOffsetX,
                    offsetY = bubbleOffsetY,
                    onOffsetChange = { x, y ->
                        bubbleOffsetX = x
                        bubbleOffsetY = y
                    },
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(end = 18.dp, bottom = 104.dp)
                )
            }
        }

        if (showGuideSheet) {
            GuideAvatarSheet(
                config = avatarConfig,
                qaMessages = uiState.qaMessages,
                qaInput = uiState.qaInput,
                qaLoading = uiState.qaLoading,
                onInputChange = viewModel::setQaInput,
                onSend = viewModel::sendQaMessage,
                onSuggestionClick = viewModel::sendQaMessage,
                onDismiss = { showGuideSheet = false },
                onOpenFull = {
                    showGuideSheet = false
                    showQaScreen = true
                }
            )
        }
    }
}

@Composable
private fun StartupLocationBootstrap(
    accountKey: String,
    onLocationResolved: (AppLocationInfo) -> Unit
) {
    val context = LocalContext.current
    var bootstrapDone by rememberSaveable(accountKey) { mutableStateOf(false) }
    val hasPermission = remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED ||
                ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        )
    }
    val bootstrapLifecycleOwner = LocalLifecycleOwner.current

    DisposableEffect(bootstrapLifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                hasPermission.value =
                    ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED ||
                        ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
            }
        }
        bootstrapLifecycleOwner.lifecycle.addObserver(observer)
        onDispose { bootstrapLifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { result ->
        hasPermission.value = result[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            result[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (!hasPermission.value) {
            bootstrapDone = true
            onLocationResolved(
                AppLocationInfo(
                    source = "permission_denied",
                    displayName = "定位未开启"
                )
            )
        }
    }

    LaunchedEffect(accountKey, hasPermission.value, bootstrapDone) {
        if (accountKey.isBlank() || bootstrapDone) return@LaunchedEffect
        if (!hasPermission.value) {
            permissionLauncher.launch(
                arrayOf(
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION
                )
            )
        }
    }

    val locationClient = remember(context, accountKey) {
        runCatching { AMapLocationClient(context.applicationContext) }.getOrNull()
    }
    val mainHandler = remember { Handler(Looper.getMainLooper()) }

    DisposableEffect(accountKey, hasPermission.value, bootstrapDone, locationClient) {
        if (accountKey.isBlank() || bootstrapDone || !hasPermission.value || locationClient == null) {
            onDispose { }
        } else {
            val client = locationClient!!
            var bestLocation: AMapLocation? = null
            val listener = object : AMapLocationListener {
                override fun onLocationChanged(location: AMapLocation?) {
                    if (location == null || location.latitude.isNaN() || location.longitude.isNaN()) return
                    android.util.Log.i(
                        "SightSageLocation",
                        "bootstrap code=${location.errorCode} type=${location.locationType} " +
                            "acc=${location.accuracy} lat=${location.latitude} lng=${location.longitude}"
                    )
                    if (location.errorCode != 0) return
                    bestLocation = when {
                        bestLocation == null -> location
                        locationRank(location) > locationRank(bestLocation!!) -> location
                        locationRank(location) == locationRank(bestLocation!!) &&
                            location.accuracy < (bestLocation?.accuracy ?: Float.MAX_VALUE) -> location
                        location.accuracy < (bestLocation?.accuracy ?: Float.MAX_VALUE) -> location
                        else -> bestLocation
                    }
                    if (isReliableLocation(location)) {
                        bootstrapDone = true
                        onLocationResolved(resolveLocationInfo(location))
                        runCatching { client.stopLocation() }
                    }
                }
            }

            val fallbackTask = Runnable {
                if (!bootstrapDone) {
                    bootstrapDone = true
                    onLocationResolved(
                        bestLocation?.takeIf(::isFallbackLocation)?.let(::resolveLocationInfo)
                            ?: AppLocationInfo(
                                source = "bootstrap_fallback",
                                displayName = "定位暂不可用"
                            )
                    )
                    runCatching { client.stopLocation() }
                }
            }

            runCatching {
                client.setLocationOption(buildAmapLocationOption(singleShot = true))
                client.setLocationListener(listener)
                client.startLocation()
                mainHandler.postDelayed(fallbackTask, 20_000)
            }.onFailure {
                bootstrapDone = true
                onLocationResolved(
                    AppLocationInfo(
                        source = "bootstrap_failed",
                        displayName = "定位暂不可用"
                    )
                )
            }

            onDispose {
                runCatching {
                    mainHandler.removeCallbacks(fallbackTask)
                    client.unRegisterLocationListener(listener)
                    client.stopLocation()
                }
            }
        }
    }
}
