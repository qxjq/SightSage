package com.example.sightsage.data.session

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStoreFile
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import com.example.sightsage.domain.model.AuthSession
import com.example.sightsage.domain.model.AuthUser
import com.example.sightsage.domain.model.StoredAuthSession
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.catch
import java.io.IOException

class AuthSessionStore(context: Context) {
    private val dataStore = PreferenceDataStoreFactory.create(
        produceFile = { context.preferencesDataStoreFile("auth_session.preferences_pb") }
    )

    @Volatile
    private var cached: StoredAuthSession? = null

    suspend fun read(): StoredAuthSession? {
        cached?.let { return it }
        val prefs = dataStore.data.catch {
            if (it is IOException) emit(emptyPreferences()) else throw it
        }.first()
        val token = prefs[KEY_TOKEN].orEmpty()
        val expiresAt = prefs[KEY_EXPIRES_AT].orEmpty()
        val name = prefs[KEY_NAME].orEmpty()
        val phone = prefs[KEY_PHONE].orEmpty()
        val id = prefs[KEY_ID]?.toIntOrNull() ?: -1
        if (token.isBlank() || expiresAt.isBlank() || name.isBlank() || phone.isBlank() || id < 0) {
            return null
        }
        return StoredAuthSession(
            user = AuthUser(id = id, name = name, phone = phone),
            session = AuthSession(token = token, expiresAt = expiresAt)
        ).also { cached = it }
    }

    suspend fun save(session: StoredAuthSession) {
        cached = session
        dataStore.edit { prefs ->
            prefs[KEY_TOKEN] = session.session.token
            prefs[KEY_EXPIRES_AT] = session.session.expiresAt
            prefs[KEY_NAME] = session.user.name
            prefs[KEY_PHONE] = session.user.phone
            prefs[KEY_ID] = session.user.id.toString()
        }
    }

    suspend fun clear() {
        cached = null
        dataStore.edit { it.clear() }
    }

    fun currentToken(): String? = cached?.session?.token

    companion object {
        private val KEY_TOKEN = stringPreferencesKey("token")
        private val KEY_EXPIRES_AT = stringPreferencesKey("expires_at")
        private val KEY_NAME = stringPreferencesKey("name")
        private val KEY_PHONE = stringPreferencesKey("phone")
        private val KEY_ID = stringPreferencesKey("id")
    }
}
