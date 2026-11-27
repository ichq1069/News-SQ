package com.shequn.gallery.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore(name = "gallery_session")

class SessionStore(private val context: Context) {
    private val keyToken = stringPreferencesKey("access_token")
    private val keyUsername = stringPreferencesKey("username")

    val token: Flow<String?> = context.dataStore.data.map { it[keyToken] }
    val username: Flow<String?> = context.dataStore.data.map { it[keyUsername] }

    suspend fun save(token: String, username: String) {
        context.dataStore.edit {
            it[keyToken] = token
            it[keyUsername] = username
        }
    }

    suspend fun clear() {
        context.dataStore.edit { it.clear() }
    }
}
