package com.shequn.quicksave.ui.settings

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.AccountPreferences
import com.shequn.quicksave.data.QuickAccount
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SessionManager
import com.shequn.quicksave.data.StbAlbum
import com.shequn.quicksave.data.StbPreferences
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class ProfileUiState(
    val accounts: List<QuickAccount> = emptyList(),
    val selection: Map<String, Long> = emptyMap(),
    val loading: Boolean = false,
    val dialogPlatform: String? = null,
    val error: String? = null,
    val defaultAlbum: StbAlbum? = null,
    val albums: List<StbAlbum> = emptyList(),
    val albumsLoading: Boolean = false,
    val albumsError: String? = null,
    val albumPickerOpen: Boolean = false,
)

class ProfileViewModel(
    private val session: SessionManager,
    private val repository: QuickSaveRepository,
    private val accountPreferences: AccountPreferences,
    private val stbPreferences: StbPreferences,
) : ViewModel() {
    private val _state = MutableStateFlow(
        ProfileUiState(
            selection = accountPreferences.selected(),
            defaultAlbum = stbPreferences.defaultAlbum(),
        ),
    )
    val state: StateFlow<ProfileUiState> = _state.asStateFlow()

    init {
        loadAccounts()
    }

    fun logout() {
        viewModelScope.launch { session.logout() }
    }

    fun loadAccounts() {
        if (_state.value.loading) return
        _state.value = _state.value.copy(loading = true, error = null)
        viewModelScope.launch {
            try {
                val accounts = repository.quickAccounts()
                _state.value = _state.value.copy(accounts = accounts, loading = false)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(loading = false, error = error.userMessage())
            }
        }
    }

    fun openDialog(platform: String) {
        _state.value = _state.value.copy(dialogPlatform = platform)
    }

    fun dismissDialog() {
        _state.value = _state.value.copy(dialogPlatform = null)
    }

    fun selectAccount(platform: String, accountId: Long) {
        accountPreferences.set(platform, accountId)
        val selection = _state.value.selection.toMutableMap()
        selection[platform] = accountId
        _state.value = _state.value.copy(selection = selection, dialogPlatform = null)
    }

    fun openAlbumPicker() {
        _state.value = _state.value.copy(albumPickerOpen = true, albumsError = null)
        if (_state.value.albums.isEmpty() && !_state.value.albumsLoading) loadAlbums()
    }

    fun dismissAlbumPicker() {
        _state.value = _state.value.copy(albumPickerOpen = false)
    }

    fun loadAlbums() {
        if (_state.value.albumsLoading) return
        _state.value = _state.value.copy(albumsLoading = true, albumsError = null)
        viewModelScope.launch {
            try {
                val albums = repository.stbAlbums()
                _state.value = _state.value.copy(albums = albums, albumsLoading = false)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    albumsLoading = false,
                    albumsError = error.userMessage(),
                )
            }
        }
    }

    fun setDefaultAlbum(album: StbAlbum?) {
        stbPreferences.setDefaultAlbum(album)
        _state.value = _state.value.copy(defaultAlbum = album, albumPickerOpen = false)
    }

    fun useAutoAccount(platform: String) {
        accountPreferences.clear(platform)
        val selection = _state.value.selection.toMutableMap()
        selection.remove(platform)
        _state.value = _state.value.copy(selection = selection, dialogPlatform = null)
    }
}
