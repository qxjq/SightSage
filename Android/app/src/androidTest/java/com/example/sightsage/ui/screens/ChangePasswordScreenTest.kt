package com.example.sightsage.ui.screens

import androidx.activity.ComponentActivity
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import com.example.sightsage.presentation.AppViewModel
import com.example.sightsage.presentation.state.AppUiState
import com.example.sightsage.presentation.strings.AppStringBundles
import org.junit.Rule
import org.junit.Test

class ChangePasswordScreenTest {
    @get:Rule
    val rule = createAndroidComposeRule<ComponentActivity>()

    @Test
    fun submit_disabled_until_valid() {
        rule.setContent {
            MaterialTheme {
                ChangePasswordScreen(
                    strings = AppStringBundles.zh,
                    uiState = AppUiState(),
                    onBack = {},
                    bottomBar = {},
                    onSubmit = { _, _, _ -> AppViewModel.ChangePasswordResult.Success }
                )
            }
        }

        rule.onNodeWithTag("submitButton").assertIsNotEnabled()

        rule.onNodeWithTag("currentPassword").performTextInput("OldPass1!")
        rule.onNodeWithTag("newPassword").performTextInput("NewPass1!")
        rule.onNodeWithTag("confirmPassword").performTextInput("NewPass1!")

        rule.onNodeWithTag("submitButton").assertIsEnabled()
    }

    @Test
    fun shows_error_when_passwords_mismatch() {
        rule.setContent {
            MaterialTheme {
                ChangePasswordScreen(
                    strings = AppStringBundles.zh,
                    uiState = AppUiState(),
                    onBack = {},
                    bottomBar = {},
                    onSubmit = { _, _, _ -> AppViewModel.ChangePasswordResult.Success }
                )
            }
        }

        rule.onNodeWithTag("currentPassword").performTextInput("OldPass1!")
        rule.onNodeWithTag("newPassword").performTextInput("NewPass1!")
        rule.onNodeWithTag("confirmPassword").performTextInput("NewPass2!")

        rule.onNodeWithText("两次输入的新密码不一致").assertExists()
    }

    @Test
    fun shows_success_dialog_on_submit() {
        rule.setContent {
            MaterialTheme {
                ChangePasswordScreen(
                    strings = AppStringBundles.zh,
                    uiState = AppUiState(),
                    onBack = {},
                    bottomBar = {},
                    onSubmit = { _, _, _ -> AppViewModel.ChangePasswordResult.Success }
                )
            }
        }

        rule.onNodeWithTag("currentPassword").performTextInput("OldPass1!")
        rule.onNodeWithTag("newPassword").performTextInput("NewPass1!")
        rule.onNodeWithTag("confirmPassword").performTextInput("NewPass1!")
        rule.onNodeWithTag("submitButton").performClick()

        rule.onNodeWithText("修改成功").assertExists()
        rule.onNodeWithText("好的").performClick()
    }
}

