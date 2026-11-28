package com.shequn.gallery.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore(name = "gallery_session")

class SessionStore(private val context: Context) {
    private val keyToken = stringPreferencesKey("access_token")
    private val keyRefresh = stringPreferencesKey("refresh_token")
    private val keyUsername = stringPreferencesKey("username")
    private val keyUserId = stringPreferencesKey("user_id")

    @Volatile
    var cachedPersonKey: String = ""
        private set

    val token: Flow<String?> = context.dataStore.data.map { it[keyToken] }
    val refreshToken: Flow<String?> = context.dataStore.data.map { it[keyRefresh] }
    val username: Flow<String?> = context.dataStore.data.map { it[keyUsername] }

    suspend fun save(
        token: String,
        username: String,
        userId: Int? = null,
        refreshToken: String? = null,
    ) {
        context.dataStore.edit {
            it[keyToken] = token
            it[keyUsername] = username
            if (!refreshToken.isNullOrBlank()) {
                it[keyRefresh] = refreshToken
            } else {
                it.remove(keyRefresh)
            }
            if (userId != null && userId > 0) it[keyUserId] = userId.toString() else it.remove(keyUserId)
        }
        cachedPersonKey = if (userId != null && userId > 0) "mini:$userId" else ""
    }

    suspend fun updateAccess(token: String) {
        context.dataStore.edit { it[keyToken] = token }
    }

    suspend fun clear() {
        context.dataStore.edit { it.clear() }
        cachedPersonKey = ""
    }

    suspend fun userId(): Int? {
        val raw = context.dataStore.data.map { it[keyUserId] }.first()
        return raw?.toIntOrNull()
    }

    suspend fun refreshPersonKey(): String {
        val id = userId()
        cachedPersonKey = if (id != null && id > 0) "mini:$id" else ""
        return cachedPersonKey
    }

    fun personKey(): String = cachedPersonKey
}
