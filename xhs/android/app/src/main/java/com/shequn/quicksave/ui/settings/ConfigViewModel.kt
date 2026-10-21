package com.shequn.quicksave.ui.settings

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.StbAlbum
import com.shequn.quicksave.data.StbPreferences
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class ConfigUiState(
    val defaultAlbum: StbAlbum? = null,
    val albums: List<StbAlbum> = emptyList(),
    val albumsLoading: Boolean = false,
    val albumsError: String? = null,
    val albumPickerOpen: Boolean = false,
)

class ConfigViewModel(
    private val repository: QuickSaveRepository,
    private val stbPreferences: StbPreferences,
) : ViewModel() {
    private val _state = MutableStateFlow(
        ConfigUiState(defaultAlbum = stbPreferences.defaultAlbum()),
    )
    val state: StateFlow<ConfigUiState> = _state.asStateFlow()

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
}
