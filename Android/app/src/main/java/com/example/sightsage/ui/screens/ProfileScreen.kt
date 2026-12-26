package com.example.sightsage.ui.screens

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.example.sightsage.presentation.strings.AppStrings
import com.example.sightsage.ui.components.AccountDrawer
import com.example.sightsage.ui.components.ScreenBackground

@Composable
fun ProfileScreen(
    name: String,
    phone: String,
    accountId: String,
    currentLocationName: String,
    strings: AppStrings,
    onEnterSmartQa: () -> Unit,
    onEnterMyReviews: () -> Unit,
    onEnterDigitalHuman: () -> Unit,
    onChangePassword: () -> Unit,
    onLogout: () -> Unit,
    currentLang: String,
    onLangChange: (String) -> Unit,
    themeMode: String,
    onThemeChange: (String) -> Unit,
    bottomBar: @Composable () -> Unit
) {
    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = bottomBar
    ) { padding ->
        ScreenBackground(
            modifier = Modifier
                .fillMaxSize()
                .padding(top = padding.calculateTopPadding())
        ) {
            AccountDrawer(
                name = name,
                phone = phone,
                accountId = accountId,
                currentLocationName = currentLocationName,
                strings = strings,
                onEnterSmartQa = onEnterSmartQa,
                onEnterMyReviews = onEnterMyReviews,
                onEnterDigitalHuman = onEnterDigitalHuman,
                onChangePassword = onChangePassword,
                onLogout = onLogout,
                currentLang = currentLang,
                onLangChange = onLangChange,
                themeMode = themeMode,
                onThemeChange = onThemeChange
            )
        }
    }
}