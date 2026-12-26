@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.example.sightsage.presentation.state.AppUiState
import com.example.sightsage.presentation.strings.AppStrings
import com.example.sightsage.ui.components.PageScaffold
import com.example.sightsage.ui.components.Pill
import com.example.sightsage.ui.components.ScreenBackground
import com.example.sightsage.ui.components.TopBarIconButton
import com.example.sightsage.utils.PasswordPolicy

@Composable
fun ChangePasswordScreen(
    strings: AppStrings,
    uiState: AppUiState,
    onBack: () -> Unit,
    bottomBar: @Composable () -> Unit,
    onSubmit: (currentPassword: String, newPassword: String, confirmPassword: String) -> Unit
) {
    var current by rememberSaveable { mutableStateOf("") }
    var next by rememberSaveable { mutableStateOf("") }
    var confirm by rememberSaveable { mutableStateOf("") }

    var showCurrent by rememberSaveable { mutableStateOf(false) }
    var showNext by rememberSaveable { mutableStateOf(false) }
    var showConfirm by rememberSaveable { mutableStateOf(false) }

    var localError by remember { mutableStateOf<String?>(null) }
    val nowMillis = System.currentTimeMillis()
    val lockedRemaining = (uiState.passwordLockedUntilMillis - nowMillis).coerceAtLeast(0)
    val isLocked = lockedRemaining > 0

    val strength = remember(next) { PasswordPolicy.strength(next) }
    val validationErrors = remember(current, next, confirm) {
        if (current.isBlank() && next.isBlank() && confirm.isBlank()) emptyList()
        else PasswordPolicy.validateNewPassword(currentPassword = current, newPassword = next, confirmPassword = confirm)
    }

    val canSubmit = !isLocked &&
        current.isNotBlank() &&
        next.isNotBlank() &&
        confirm.isNotBlank() &&
        validationErrors.isEmpty()

    PageScaffold(
        title = strings.changePasswordTitle,
        onMenuClick = onBack,
        bottomBar = bottomBar,
        topBar = {
            TopAppBar(
                title = { Text(text = strings.changePasswordTitle, style = MaterialTheme.typography.titleLarge) },
                navigationIcon = { TopBarIconButton(text = "<", onClick = onBack, modifier = Modifier.padding(start = 12.dp)) },
                actions = {},
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.72f),
                    scrolledContainerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.72f)
                )
            )
        }
    ) { padding ->
        val scrollState = rememberScrollState()
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(top = padding.calculateTopPadding())
                    .verticalScroll(scrollState)
                    .padding(horizontal = 16.dp, vertical = 16.dp)
                    .padding(bottom = padding.calculateBottomPadding() + 8.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Surface(
                    shape = RoundedCornerShape(22.dp),
                    color = MaterialTheme.colorScheme.surface.copy(alpha = 0.94f),
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.10f), RoundedCornerShape(22.dp))
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        OutlinedTextField(
                            value = current,
                            onValueChange = { current = it; localError = null },
                            label = { Text(strings.currentPasswordLabel) },
                            modifier = Modifier.fillMaxWidth().testTag("currentPassword"),
                            singleLine = true,
                            visualTransformation = if (showCurrent) androidx.compose.ui.text.input.VisualTransformation.None else PasswordVisualTransformation(),
                            trailingIcon = {
                                Text(
                                    text = if (showCurrent) "Hide" else "Show",
                                    color = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { showCurrent = !showCurrent }
                                        .padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            },
                            shape = RoundedCornerShape(16.dp),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.28f),
                                unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.92f)
                            )
                        )

                        OutlinedTextField(
                            value = next,
                            onValueChange = { next = it; localError = null },
                            label = { Text(strings.newPasswordLabel) },
                            modifier = Modifier.fillMaxWidth().testTag("newPassword"),
                            singleLine = true,
                            visualTransformation = if (showNext) androidx.compose.ui.text.input.VisualTransformation.None else PasswordVisualTransformation(),
                            trailingIcon = {
                                Text(
                                    text = if (showNext) "Hide" else "Show",
                                    color = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { showNext = !showNext }
                                        .padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            },
                            shape = RoundedCornerShape(16.dp),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.28f),
                                unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.92f)
                            )
                        )

                        PasswordStrengthRow(
                            label = strings.passwordStrengthLabel,
                            score = strength.score
                        )

                        OutlinedTextField(
                            value = confirm,
                            onValueChange = { confirm = it; localError = null },
                            label = { Text(strings.confirmNewPasswordLabel) },
                            modifier = Modifier.fillMaxWidth().testTag("confirmPassword"),
                            singleLine = true,
                            visualTransformation = if (showConfirm) androidx.compose.ui.text.input.VisualTransformation.None else PasswordVisualTransformation(),
                            trailingIcon = {
                                Text(
                                    text = if (showConfirm) "Hide" else "Show",
                                    color = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { showConfirm = !showConfirm }
                                        .padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            },
                            shape = RoundedCornerShape(16.dp),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.28f),
                                unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.92f)
                            )
                        )

                        if (isLocked) {
                            val seconds = (lockedRemaining / 1000L).coerceAtLeast(1)
                            Pill(text = "尝试过多，请在 ${seconds}s 后重试", emphasized = false)
                        } else if (validationErrors.isNotEmpty()) {
                            Text(
                                text = validationErrors.first(),
                                color = MaterialTheme.colorScheme.error.copy(alpha = 0.92f),
                                style = MaterialTheme.typography.bodySmall
                            )
                        }

                        val visibleError = localError ?: uiState.authErrorMessage
                        if (!visibleError.isNullOrBlank()) {
                            Text(
                                text = visibleError,
                                color = MaterialTheme.colorScheme.error.copy(alpha = 0.92f),
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.testTag("submitError")
                            )
                        }

                        Button(
                            onClick = {
                                localError = null
                                onSubmit(current, next, confirm)
                            },
                            enabled = canSubmit && !uiState.authInFlight,
                            modifier = Modifier
                                .fillMaxWidth()
                                .testTag("submitButton"),
                            shape = RoundedCornerShape(18.dp),
                            contentPadding = PaddingValues(vertical = 14.dp)
                        ) {
                            Text(
                                text = if (uiState.authInFlight) "Loading..." else strings.passwordChangeSubmit,
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                }

                Surface(
                    shape = RoundedCornerShape(22.dp),
                    color = MaterialTheme.colorScheme.surface.copy(alpha = 0.84f),
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.84f), RoundedCornerShape(22.dp))
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(text = "Security", style = MaterialTheme.typography.titleSmall)
                        Text(
                            text = "修改密码成功后会自动退出并回到登录页。",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun PasswordStrengthRow(
    label: String,
    score: Int
) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(text = label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(modifier = Modifier.weight(1f))
            Text(
                text = when (score.coerceIn(0, 4)) {
                    0 -> "Very weak"
                    1 -> "Weak"
                    2 -> "Medium"
                    3 -> "Strong"
                    else -> "Very strong"
                },
                style = MaterialTheme.typography.bodySmall,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.primary
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            (1..4).forEach { index ->
                val filled = index <= score.coerceIn(0, 4)
                val color = when {
                    !filled -> MaterialTheme.colorScheme.outline.copy(alpha = 0.20f)
                    score <= 1 -> MaterialTheme.colorScheme.error.copy(alpha = 0.55f)
                    score == 2 -> Color(0xFFFFB200).copy(alpha = 0.65f)
                    else -> MaterialTheme.colorScheme.primary.copy(alpha = 0.65f)
                }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .height(8.dp)
                        .clip(RoundedCornerShape(999.dp))
                        .background(color)
                )
            }
        }
    }
}
