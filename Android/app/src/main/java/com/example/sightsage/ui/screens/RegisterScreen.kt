@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.screens

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextFieldColors
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.example.sightsage.presentation.strings.AppStrings
import com.example.sightsage.ui.components.AppIconButton
import com.example.sightsage.ui.components.ScreenBackground

@Composable
fun RegisterScreen(
    strings: AppStrings,
    errorMessage: String?,
    isSubmitting: Boolean,
    onRegistered: (name: String, phone: String, password: String) -> Unit,
    onInputChanged: () -> Unit,
    onGoToLogin: () -> Unit
) {
    var name by rememberSaveable { mutableStateOf("") }
    var phone by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var confirm by rememberSaveable { mutableStateOf("") }
    var localError by rememberSaveable { mutableStateOf<String?>(null) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(text = strings.registerTitle, style = MaterialTheme.typography.titleLarge) },
                navigationIcon = { AppIconButton(text = "◎", onClick = {}) },
                actions = { AppIconButton(text = "◈", onClick = {}) },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.72f),
                    scrolledContainerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.72f)
                )
            )
        }
    ) { padding ->
        ScreenBackground(modifier = Modifier.padding(padding)) {
            Box(modifier = Modifier.fillMaxSize().techGridBackground()) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 18.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    item {
                        ElevatedCard(
                            shape = RoundedCornerShape(26.dp),
                            colors = CardDefaults.elevatedCardColors(
                                containerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.82f)
                            ),
                            elevation = CardDefaults.elevatedCardElevation(defaultElevation = 10.dp),
                            modifier = Modifier
                                .fillMaxWidth()
                                .border(
                                    width = 1.dp,
                                    brush = Brush.linearGradient(
                                        listOf(
                                            MaterialTheme.colorScheme.primary.copy(alpha = 0.75f),
                                            MaterialTheme.colorScheme.tertiary.copy(alpha = 0.55f),
                                            MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)
                                        )
                                    ),
                                    shape = RoundedCornerShape(26.dp)
                                )
                        ) {
                            Column(
                                modifier = Modifier.padding(18.dp),
                                verticalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                val visibleError = localError ?: errorMessage

                                Text(text = strings.registerSubtitle, style = MaterialTheme.typography.titleMedium)
                                Text(
                                    text = "注册会把账号信息写入 SQLite，后续登录可长期复用。",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )

                                if (!visibleError.isNullOrBlank()) {
                                    Surface(
                                        shape = RoundedCornerShape(16.dp),
                                        color = MaterialTheme.colorScheme.error.copy(alpha = 0.12f),
                                        modifier = Modifier.fillMaxWidth()
                                    ) {
                                        Text(
                                            text = visibleError,
                                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                            color = MaterialTheme.colorScheme.error,
                                            style = MaterialTheme.typography.bodySmall
                                        )
                                    }
                                }

                                OutlinedTextField(
                                    value = name,
                                    onValueChange = {
                                        name = it
                                        localError = null
                                        onInputChanged()
                                    },
                                    label = { Text(strings.nicknameLabel) },
                                    singleLine = true,
                                    shape = RoundedCornerShape(18.dp),
                                    colors = authTextFieldColors(),
                                    modifier = Modifier.fillMaxWidth()
                                )

                                OutlinedTextField(
                                    value = phone,
                                    onValueChange = {
                                        phone = it
                                        localError = null
                                        onInputChanged()
                                    },
                                    label = { Text(strings.phoneLabel) },
                                    singleLine = true,
                                    shape = RoundedCornerShape(18.dp),
                                    colors = authTextFieldColors(),
                                    modifier = Modifier.fillMaxWidth()
                                )

                                OutlinedTextField(
                                    value = password,
                                    onValueChange = {
                                        password = it
                                        localError = null
                                        onInputChanged()
                                    },
                                    label = { Text(strings.passwordLabel) },
                                    singleLine = true,
                                    visualTransformation = PasswordVisualTransformation(),
                                    shape = RoundedCornerShape(18.dp),
                                    colors = authTextFieldColors(),
                                    modifier = Modifier.fillMaxWidth()
                                )

                                OutlinedTextField(
                                    value = confirm,
                                    onValueChange = {
                                        confirm = it
                                        localError = null
                                        onInputChanged()
                                    },
                                    label = { Text(strings.confirmPasswordLabel) },
                                    singleLine = true,
                                    visualTransformation = PasswordVisualTransformation(),
                                    shape = RoundedCornerShape(18.dp),
                                    colors = authTextFieldColors(),
                                    modifier = Modifier.fillMaxWidth()
                                )

                                Button(
                                    onClick = {
                                        val normalizedName = name.trim()
                                        val normalizedPhone = phone.trim()
                                        when {
                                            normalizedName.isBlank() -> localError = "请输入昵称"
                                            normalizedPhone.isBlank() -> localError = "请输入手机号"
                                            password.isBlank() -> localError = "请输入密码"
                                            password.length < 8 -> localError = "密码至少需要 8 位"
                                            password != confirm -> localError = "两次输入的密码不一致"
                                            else -> onRegistered(normalizedName, normalizedPhone, password)
                                        }
                                    },
                                    enabled = !isSubmitting,
                                    modifier = Modifier.fillMaxWidth(),
                                    shape = RoundedCornerShape(18.dp),
                                    colors = ButtonDefaults.buttonColors(
                                        containerColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.95f)
                                    )
                                ) {
                                    Text(text = if (isSubmitting) "Loading..." else strings.registerButton)
                                }

                                TextButton(
                                    onClick = onGoToLogin,
                                    enabled = !isSubmitting,
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    Text(text = strings.goToLogin, color = MaterialTheme.colorScheme.primary)
                                }
                            }
                        }
                    }

                    item {
                        Surface(
                            shape = RoundedCornerShape(22.dp),
                            color = MaterialTheme.colorScheme.surface.copy(alpha = 0.74f),
                            modifier = Modifier
                                .fillMaxWidth()
                                .border(
                                    1.dp,
                                    MaterialTheme.colorScheme.outline.copy(alpha = 0.22f),
                                    RoundedCornerShape(22.dp)
                                )
                        ) {
                            Column(
                                modifier = Modifier.padding(16.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Text(text = strings.privacyTitle, style = MaterialTheme.typography.titleSmall)
                                Text(
                                    text = strings.privacySubtitle,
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
}

@Composable
private fun authTextFieldColors(): TextFieldColors {
    return OutlinedTextFieldDefaults.colors(
        focusedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.65f),
        unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.35f),
        focusedContainerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.18f),
        unfocusedContainerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.12f),
        cursorColor = MaterialTheme.colorScheme.primary
    )
}

@Composable
private fun Modifier.techGridBackground(): Modifier {
    val background = MaterialTheme.colorScheme.background
    return this.drawBehind {
        val step = 72.dp.toPx()
        val lineColor = Color.White.copy(alpha = 0.06f)

        var x = 0f
        while (x <= size.width) {
            drawLine(
                color = lineColor,
                start = Offset(x, 0f),
                end = Offset(x, size.height),
                strokeWidth = 1.dp.toPx()
            )
            x += step
        }

        var y = 0f
        while (y <= size.height) {
            drawLine(
                color = lineColor,
                start = Offset(0f, y),
                end = Offset(size.width, y),
                strokeWidth = 1.dp.toPx()
            )
            y += step
        }

        drawRect(
            brush = Brush.verticalGradient(
                colors = listOf(
                    background.copy(alpha = 0.05f),
                    background.copy(alpha = 0.35f),
                    background.copy(alpha = 0.65f)
                )
            )
        )
    }
}
