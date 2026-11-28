package com.shequn.gallery.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.gallery.data.AlbumItem
import com.shequn.gallery.data.ApiClient
import com.shequn.gallery.data.AppAnalytics
import com.shequn.gallery.data.ImageItem
import com.shequn.gallery.data.LoginRequest
import com.shequn.gallery.data.SessionStore
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class GalleryViewModel : ViewModel() {
    var loading by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var loggedIn by mutableStateOf(false)
        private set
    var username by mutableStateOf<String?>(null)
        private set
    var albums by mutableStateOf<List<AlbumItem>>(emptyList())
        private set
    var images by mutableStateOf<List<ImageItem>>(emptyList())
        private set
    var imagesTotal by mutableStateOf(0)
        private set
    var imagesPage by mutableStateOf(1)
        private set
    var unlockMessage by mutableStateOf<String?>(null)
        private set

    private var session: SessionStore? = null
    private var imagesBindingId: Int? = null

    fun bindSession(store: SessionStore) {
        session = store
        AppAnalytics.setPersonKeyProvider { store.personKey() }
        viewModelScope.launch {
            store.refreshPersonKey()
            AppAnalytics.setPersonKeyProvider { store.personKey() }
        }
    }

    fun bootstrap() {
        val store = session ?: return
        viewModelScope.launch {
            store.refreshPersonKey()
            AppAnalytics.setPersonKeyProvider { store.personKey() }
            val token = store.token.first()
            if (!token.isNullOrBlank()) {
                loggedIn = true
                username = store.username.first()
                loadAlbums()
            }
        }
    }

    fun login(loginUser: String, password: String, onSuccess: () -> Unit) {
        viewModelScope.launch {
            loading = true
            error = null
            try {
                val resp = ApiClient.api.login(LoginRequest(loginUser.trim(), password))
                val name = resp.user?.qq?.takeIf { it.isNotBlank() }
                    ?: resp.user?.username
                    ?: loginUser.trim()
                session?.save(resp.accessToken, name, resp.user?.id, resp.refreshToken)
                AppAnalytics.setPersonKeyProvider { session?.personKey() ?: "" }
                AppAnalytics.track("login", mapOf("qq" to (resp.user?.qq ?: loginUser.trim())))
                loggedIn = true
                username = name
                loadAlbums()
                onSuccess()
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
            } finally {
                loading = false
            }
        }
    }

    fun logout(onDone: () -> Unit) {
        viewModelScope.launch {
            AppAnalytics.track("logout")
            session?.clear()
            AppAnalytics.setPersonKeyProvider { "" }
            loggedIn = false
            username = null
            albums = emptyList()
            images = emptyList()
            imagesBindingId = null
            unlockMessage = null
            error = null
            onDone()
        }
    }

    private fun onApiError(e: Exception): String {
        if (ApiClient.isAuthExpired(e)) {
            viewModelScope.launch {
                session?.clear()
                AppAnalytics.setPersonKeyProvider { "" }
                loggedIn = false
                username = null
                albums = emptyList()
                images = emptyList()
                imagesBindingId = null
            }
            return "登录已过期，请重新登录"
        }
        return ApiClient.httpMessage(e)
    }

    fun loadAlbums() {
        viewModelScope.launch {
            loading = true
            error = null
            try {
                albums = ApiClient.api.albums().albums
                AppAnalytics.screen("albums")
                AppAnalytics.track("album_list_view", mapOf("count" to albums.size))
            } catch (e: Exception) {
                error = onApiError(e)
            } finally {
                loading = false
            }
        }
    }

    fun loadImages(bindingId: Int, page: Int = 1, append: Boolean = false) {
        viewModelScope.launch {
            loading = true
            error = null
            unlockMessage = null
            try {
                if (imagesBindingId != bindingId) {
                    images = emptyList()
                    imagesPage = 1
                    imagesBindingId = bindingId
                }
                val resp = ApiClient.api.images(bindingId, page = page)
                imagesTotal = resp.total
                imagesPage = resp.page
                images = if (append) images + resp.items else resp.items
                if (page == 1) {
                    AppAnalytics.screen("album_detail")
                    AppAnalytics.track(
                        "album_open",
                        mapOf(
                            "binding_id" to bindingId,
                            "album_name" to (resp.albumName ?: ""),
                            "total" to resp.total,
                            "items" to resp.items.size,
                        ),
                    )
                }
                if (append || page > 1) {
                    AppAnalytics.track("image_view", mapOf("binding_id" to bindingId, "page" to page))
                }
            } catch (e: Exception) {
                val msg = onApiError(e)
                if (msg.contains("解锁") || msg.contains("App")) {
                    unlockMessage = msg
                } else {
                    error = msg
                }
            } finally {
                loading = false
            }
        }
    }

    fun unlock(bindingId: Int, onDone: (Boolean) -> Unit) {
        viewModelScope.launch {
            loading = true
            error = null
            try {
                val resp = ApiClient.api.unlock(bindingId)
                AppAnalytics.track(
                    "unlock",
                    mapOf(
                        "binding_id" to bindingId,
                        "already" to (resp.already == true),
                    ),
                )
                unlockMessage = if (resp.already == true) "今日已解锁" else "解锁成功"
                loadImages(bindingId, page = 1)
                onDone(true)
            } catch (e: Exception) {
                error = onApiError(e)
                onDone(false)
            } finally {
                loading = false
            }
        }
    }

    fun imagesFor(bindingId: Int): List<ImageItem> {
        return if (imagesBindingId == bindingId) images else emptyList()
    }
}
