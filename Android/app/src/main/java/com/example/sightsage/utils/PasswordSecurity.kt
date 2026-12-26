@file:OptIn(kotlin.io.encoding.ExperimentalEncodingApi::class)

package com.example.sightsage.utils

import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec
import kotlin.io.encoding.Base64

data class PasswordHashRecord(
    val saltB64: String,
    val hashB64: String,
    val iterations: Int,
    val algorithm: String
)

object PasswordHasher {
    const val DefaultIterations: Int = 100_000

    private const val SaltBytes: Int = 16
    private const val KeyLengthBits: Int = 256
    private val rng = SecureRandom()

    fun hash(
        password: CharArray,
        iterations: Int = DefaultIterations
    ): PasswordHashRecord {
        val salt = ByteArray(SaltBytes).also(rng::nextBytes)
        val (hash, algo) = deriveKey(password = password, salt = salt, iterations = iterations)
        return PasswordHashRecord(
            saltB64 = Base64.encode(salt),
            hashB64 = Base64.encode(hash),
            iterations = iterations,
            algorithm = algo
        )
    }

    fun verify(
        password: CharArray,
        record: PasswordHashRecord
    ): Boolean {
        val salt = Base64.decode(record.saltB64)
        val expected = Base64.decode(record.hashB64)
        val (actual, _) = deriveKey(password = password, salt = salt, iterations = record.iterations, preferredAlgorithm = record.algorithm)
        return MessageDigest.isEqual(expected, actual)
    }

    private fun deriveKey(
        password: CharArray,
        salt: ByteArray,
        iterations: Int,
        preferredAlgorithm: String? = null
    ): Pair<ByteArray, String> {
        val algos = buildList {
            if (!preferredAlgorithm.isNullOrBlank()) add(preferredAlgorithm)
            add("PBKDF2WithHmacSHA256")
            add("PBKDF2WithHmacSHA1")
        }.distinct()

        val spec = PBEKeySpec(password, salt, iterations, KeyLengthBits)
        var lastError: Throwable? = null
        for (algo in algos) {
            try {
                val factory = SecretKeyFactory.getInstance(algo)
                return factory.generateSecret(spec).encoded to algo
            } catch (t: Throwable) {
                lastError = t
            }
        }
        throw IllegalStateException("No PBKDF2 algorithm available", lastError)
    }
}

enum class PasswordStrengthLevel {
    VeryWeak,
    Weak,
    Medium,
    Strong,
    VeryStrong
}

data class PasswordStrength(
    val score: Int,
    val level: PasswordStrengthLevel
)

object PasswordPolicy {
    private const val MinLength = 8
    private const val MaxLength = 64

    fun strength(password: String): PasswordStrength {
        if (password.isBlank()) {
            return PasswordStrength(score = 0, level = PasswordStrengthLevel.VeryWeak)
        }

        val score = when {
            password.length >= 16 -> 4
            password.length >= 12 -> 3
            password.length >= 10 -> 2
            password.length >= MinLength -> 1
            else -> 0
        }

        val level = when (score) {
            0 -> PasswordStrengthLevel.VeryWeak
            1 -> PasswordStrengthLevel.Weak
            2 -> PasswordStrengthLevel.Medium
            3 -> PasswordStrengthLevel.Strong
            else -> PasswordStrengthLevel.VeryStrong
        }
        return PasswordStrength(score = score, level = level)
    }

    fun validateNewPassword(
        currentPassword: String,
        newPassword: String,
        confirmPassword: String
    ): List<String> {
        val errors = mutableListOf<String>()

        if (newPassword.isBlank()) errors += "Please enter a new password"
        if (confirmPassword.isBlank()) errors += "Please confirm the new password"

        if (newPassword.isNotBlank()) {
            if (newPassword.length < MinLength) errors += "Password must be at least $MinLength characters"
            if (newPassword.length > MaxLength) errors += "Password must be at most $MaxLength characters"
            if (newPassword == currentPassword) errors += "New password must be different from current password"
        }

        if (newPassword.isNotBlank() && confirmPassword.isNotBlank() && newPassword != confirmPassword) {
            errors += "The two password entries do not match"
        }

        return errors.distinct()
    }
}

data class BruteForceGuard(
    val failedAttempts: Int,
    val lockedUntilMillis: Long
) {
    fun isLocked(nowMillis: Long): Boolean = lockedUntilMillis > nowMillis
    fun remainingMillis(nowMillis: Long): Long = (lockedUntilMillis - nowMillis).coerceAtLeast(0)
}

object BruteForceProtection {
    private const val MaxAttemptsBeforeLock = 5
    private const val BaseLockMillis = 30_000L
    private const val MaxLockMillis = 5 * 60_000L

    fun onFailure(nowMillis: Long, guard: BruteForceGuard): BruteForceGuard {
        val nextAttempts = guard.failedAttempts + 1
        val lockMillis = if (nextAttempts >= MaxAttemptsBeforeLock) {
            val exp = (nextAttempts - MaxAttemptsBeforeLock).coerceAtMost(6)
            (BaseLockMillis shl exp).coerceAtMost(MaxLockMillis)
        } else {
            0L
        }
        val nextLockedUntil = if (lockMillis > 0) nowMillis + lockMillis else guard.lockedUntilMillis
        return guard.copy(failedAttempts = nextAttempts, lockedUntilMillis = nextLockedUntil)
    }

    fun onSuccess(): BruteForceGuard = BruteForceGuard(failedAttempts = 0, lockedUntilMillis = 0L)
}
