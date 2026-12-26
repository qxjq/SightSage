package com.example.sightsage.ui.theme

import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext

private val DarkColorScheme = darkColorScheme(
    primary = Color(0xFF9BCBAE),
    onPrimary = Color(0xFF10251A),
    secondary = Color(0xFFE0B08A),
    onSecondary = Color(0xFF2F1B12),
    tertiary = Color(0xFFD8B777),
    onTertiary = Color(0xFF2C240F),
    background = Color(0xFF101713),
    onBackground = Color(0xFFE8EFE7),
    surface = Color(0xFF18221C),
    onSurface = Color(0xFFE8EFE7),
    surfaceVariant = Color(0xFF202D25),
    onSurfaceVariant = Color(0xFFB9C7BA),
    outline = Color(0xFF3A4A3E)
)

private val LightColorScheme = lightColorScheme(
    primary = Primary,
    onPrimary = Color.White,
    secondary = Terracotta,
    onSecondary = Color.White,
    tertiary = Gold,
    onTertiary = Color(0xFF2C240F),
    background = Bg,
    onBackground = Text,
    surface = Surface,
    onSurface = Text,
    surfaceVariant = SurfaceSoft,
    onSurfaceVariant = Muted,
    outline = Line,
    error = Color(0xFFB3261E)
)

@Composable
fun SightSageTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    dynamicColor: Boolean = false,
    content: @Composable () -> Unit
) {
    val colorScheme = when {
        dynamicColor && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> {
            val context = LocalContext.current
            if (darkTheme) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        }

        darkTheme -> DarkColorScheme
        else -> LightColorScheme
    }

    MaterialTheme(
        colorScheme = colorScheme,
        typography = Typography,
        content = content
    )
}