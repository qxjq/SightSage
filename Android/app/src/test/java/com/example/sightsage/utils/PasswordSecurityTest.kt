package com.example.sightsage.utils

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PasswordSecurityTest {
    @Test
    fun `hasher roundtrip verify`() {
        val record = PasswordHasher.hash("Abcdef1!".toCharArray(), iterations = 10_000)
        assertTrue(PasswordHasher.verify("Abcdef1!".toCharArray(), record))
        assertFalse(PasswordHasher.verify("wrong".toCharArray(), record))
    }

    @Test
    fun `policy rejects mismatch`() {
        val errors = PasswordPolicy.validateNewPassword(
            currentPassword = "oldPass1!",
            newPassword = "12345678",
            confirmPassword = "12345679"
        )
        assertTrue(errors.any { it.contains("do not match") })
    }

    @Test
    fun `policy accepts simple eight character password`() {
        val errors = PasswordPolicy.validateNewPassword(
            currentPassword = "oldPass1!",
            newPassword = "12345678",
            confirmPassword = "12345678"
        )
        assertTrue(errors.isEmpty())
    }
}
