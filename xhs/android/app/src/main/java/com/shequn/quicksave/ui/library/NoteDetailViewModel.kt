package com.shequn.quicksave.ui.library

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.ApiHost
import com.shequn.quicksave.data.NoteAsset
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.StbAlbum
import com.shequn.quicksave.data.StbPreferences
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class NoteDetailUiState(
    val note: SavedNote? = null,
    val images: List<String> = emptyList(),
    val assets: List<NoteAsset> = emptyList(),
    val videos: List<NoteAsset> = emptyList(),
    val loading: Boolean = true,
    val deleting: Boolean = false,
    val pushing: Boolean = false,
    val pushMessage: String? = null,
    val telegramBusy: Boolean = false,
    val telegramMessage: String? = null,
    val defaultAlbum: StbAlbum? = null,
    val error: String? = null,
    val noteDeleted: Boolean = false,
)

class NoteDetailViewModel(
    private val repository: QuickSaveRepository,
    private val stbPreferences: StbPreferences,
    private val noteId: Long,
) : ViewModel() {
    private val _state = MutableStateFlow(NoteDetailUiState(defaultAlbum = stbPreferences.defaultAlbum()))
    val state: StateFlow<NoteDetailUiState> = _state.asStateFlow()

    init {
        load()
    }

    fun load() {
        _state.value = _state.value.copy(loading = true, error = null)
        viewModelScope.launch {
            try {
                val note = repository.note(noteId)
                val allAssets = note.assets.orEmpty()
                val assets = allAssets
                    .filter { it.assetType == "image" }
                    .sortedBy { it.sortOrder }
                val videos = allAssets
                    .filter { it.assetType == "video" }
                    .sortedBy { it.sortOrder }
                val images = buildImages(note)
                _state.value = NoteDetailUiState(
                    note = note,
                    images = images,
                    assets = assets,
                    videos = videos,
                    loading = false,
                    defaultAlbum = _state.value.defaultAlbum ?: stbPreferences.defaultAlbum(),
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loading = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun deleteNote(onDone: () -> Unit) {
        if (_state.value.deleting) return
        _state.value = _state.value.copy(deleting = true, error = null)
        viewModelScope.launch {
            try {
                repository.deleteNote(noteId)
                _state.value = _state.value.copy(deleting = false)
                onDone()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    deleting = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun pushToStb(albumName: String, albumId: String) {
        if (_state.value.pushing) return
        val name = albumName.trim()
        val resolvedAlbumId = albumId.takeIf { it.isNotBlank() }
            ?: stbPreferences.defaultAlbum()?.takeIf { it.name == name }?.id.orEmpty()
        _state.value = _state.value.copy(pushing = true, error = null, pushMessage = null)
        viewModelScope.launch {
            try {
                val result = repository.pushNoteToStb(noteId, name, resolvedAlbumId)
                val message = when {
                    result.failed > 0 -> "推送完成，${result.failed} 张图片失败"
                    result.pushed > 0 -> "已推送 ${result.pushed} 张图片到 STB"
                    result.skipped > 0 -> "图片已存在，跳过 ${result.skipped} 张"
                    else -> "推送完成"
                }
                val note = if (result.failed == 0) {
                    _state.value.note?.let { it.copy(stbPushed = true) }
                } else {
                    _state.value.note
                }
                _state.value = _state.value.copy(pushing = false, pushMessage = message, note = note)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    pushing = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun syncVideosToTelegram(delivery: String) {
        if (_state.value.telegramBusy) return
        _state.value = _state.value.copy(telegramBusy = true, telegramMessage = null)
        viewModelScope.launch {
            try {
                val result = repository.syncVideosToTelegram(noteId, delivery)
                val mode = if (delivery == "direct") "Telegram 直传" else "服务器上传"
                _state.value = _state.value.copy(
                    telegramBusy = false,
                    telegramMessage = "$mode 已入队，共 ${result.queued} 个视频",
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    telegramBusy = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    suspend fun resolveR2Url(assetId: Long): String? = runCatching {
        repository.resolveAssetSource(assetId, "r2")
    }.getOrNull()?.takeIf { it.ok }?.url?.let { url ->
        if (url.startsWith("/")) ApiHost.baseUrl().trimEnd('/') + url else url
    }

    fun clearTelegramMessage() {
        _state.value = _state.value.copy(telegramMessage = null)
    }

    fun clearPushMessage() {
        _state.value = _state.value.copy(pushMessage = null)
    }

    fun deleteAsset(assetId: Long) {
        if (_state.value.deleting) return
        _state.value = _state.value.copy(deleting = true, error = null)
        viewModelScope.launch {
            try {
                repository.deleteNoteAsset(noteId, assetId)
                val removed = _state.value.assets.firstOrNull { it.id == assetId }
                val removedUrl = removed?.url.orEmpty()
                val assets = _state.value.assets.filterNot { it.id == assetId }
                val images = _state.value.images.filterNot { it == removedUrl }
                val note = _state.value.note?.let { saved ->
                    saved.copy(assets = saved.assets?.filterNot { it.id == assetId })
                }
                _state.value = _state.value.copy(
                    deleting = false,
                    assets = assets,
                    images = images,
                    note = note,
                    noteDeleted = images.isEmpty(),
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    deleting = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    private fun buildImages(note: SavedNote): List<String> {
        val fromAssets = note.assets.orEmpty()
            .filter { it.assetType == "image" && it.url.isNotBlank() }
            .sortedBy { it.sortOrder }
            .map(NoteAsset::url)
        if (fromAssets.isNotEmpty()) return fromAssets
        val urls = note.assetUrls.orEmpty().filter { url ->
            url.isNotBlank() && !url.substringBefore("?").lowercase().let { path ->
                path.endsWith(".mp4") || path.endsWith(".m3u8") || path.endsWith(".webm") || path.endsWith(".mov")
            }
        }
        if (urls.isNotEmpty()) return urls
        return listOfNotNull(note.coverUrl.takeIf { it.isNotBlank() })
    }
}
