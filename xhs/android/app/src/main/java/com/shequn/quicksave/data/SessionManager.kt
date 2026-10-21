package com.shequn.quicksave.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import retrofit2.HttpException

private val Context.sessionDataStore by preferencesDataStore(name = "session")

sealed interface SessionState {
    data object Restoring : SessionState
    data object LoggedOut : SessionState
    data class LoggedIn(val user: User) : SessionState
}

class SessionManager(
    private val context: Context,
    private val authApi: AuthApi,
) {
    private val refreshKey = stringPreferencesKey("refresh_token")
    private val _state = MutableStateFlow<SessionState>(SessionState.Restoring)
    val state: StateFlow<SessionState> = _state.asStateFlow()

    @Volatile
    private var accessTokenValue: String? = null

    @Volatile
    private var refreshTokenValue: String? = null

    private val refreshMutex = Mutex()

    fun accessToken(): String? = accessTokenValue

    suspend fun bootstrapIfNeeded() {
        if (_state.value !is SessionState.Restoring) return
        bootstrap()
    }

    suspend fun bootstrap() {
        _state.value = SessionState.Restoring
        val stored = runCatching { context.sessionDataStore.data.first()[refreshKey] }.getOrNull()
        if (stored.isNullOrBlank()) {
            _state.value = SessionState.LoggedOut
            return
        }
        refreshTokenValue = stored
        val token = refreshAccessToken()
        if (token == null) {
            _state.value = SessionState.LoggedOut
            return
        }
        val user = runCatching { authApi.me(bearer(token)) }.getOrElse {
            if (it is HttpException && it.code() == 401) clearLocal()
            _state.value = SessionState.LoggedOut
            return
        }
        _state.value = SessionState.LoggedIn(user)
    }

    suspend fun login(username: String, password: String) {
        val payload = authApi.login(Credentials(username.trim(), password))
        accessTokenValue = payload.accessToken
        val refresh = payload.refreshToken
        if (!refresh.isNullOrBlank()) {
            refreshTokenValue = refresh
            context.sessionDataStore.edit { it[refreshKey] = refresh }
        }
        val user = payload.user ?: authApi.me(bearer(payload.accessToken))
        _state.value = SessionState.LoggedIn(user)
    }

    suspend fun refreshAccessToken(): String? = refreshMutex.withLock {
        val refresh = refreshTokenValue ?: runCatching {
            context.sessionDataStore.data.first()[refreshKey]
        }.getOrNull() ?: return null
        refreshTokenValue = refresh
        try {
            val payload = authApi.refresh(RefreshRequest(refresh))
            accessTokenValue = payload.accessToken
            payload.accessToken
        } catch (error: Throwable) {
            if (error is HttpException && error.code() == 401) {
                clearLocal()
            }
            null
        }
    }

    suspend fun logout() {
        val token = accessTokenValue
        if (token != null) {
            runCatching { authApi.logout(bearer(token)) }
        }
        clearLocal()
    }

    suspend fun clearLocal() {
        accessTokenValue = null
        refreshTokenValue = null
        runCatching { context.sessionDataStore.edit { it.remove(refreshKey) } }
        _state.value = SessionState.LoggedOut
    }

    private fun bearer(token: String) = "Bearer $token"
}
