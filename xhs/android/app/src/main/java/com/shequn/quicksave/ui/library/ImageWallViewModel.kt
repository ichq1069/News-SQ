package com.shequn.quicksave.ui.library

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.ExpiredScanResult
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.RepairExpiredResult
import com.shequn.quicksave.data.StbAlbum
import com.shequn.quicksave.data.StbPreferences
import com.shequn.quicksave.data.WallAsset
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class ImageWallUiState(
    val items: List<WallAsset> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val loading: Boolean = false,
    val loadingMore: Boolean = false,
    val platforms: Set<String> = emptySet(),
    val cloudMarked: Boolean? = null,
    val telegramSynced: Boolean? = null,
    val stbPushed: Boolean? = null,
    val media: String? = null,
    val tidiedFilter: Boolean? = null,
    val sortOrder: String = "newest",
    val defaultAlbum: StbAlbum? = null,
    val pushAlbum: StbAlbum? = null,
    val albums: List<StbAlbum> = emptyList(),
    val albumsLoading: Boolean = false,
    val albumsError: String? = null,
    val selected: Set<Long> = emptySet(),
    val selectionForced: Boolean = false,
    val busy: Boolean = false,
    val error: String? = null,
    val message: String? = null,
    val expiredOpen: Boolean = false,
    val expiredScanning: Boolean = false,
    val expiredRepairing: Boolean = false,
    val expiredScanProgress: Float = 0f,
    val expiredRepairProgress: Float = 0f,
    val expiredResult: ExpiredScanResult? = null,
    val expiredRepair: RepairExpiredResult? = null,
    val expiredError: String? = null,
) {
    val selectionMode: Boolean get() = selected.isNotEmpty() || selectionForced
}

class ImageWallViewModel(
    private val repository: QuickSaveRepository,
    private val stbPreferences: StbPreferences,
) : ViewModel() {
    private val defaultAlbum = stbPreferences.defaultAlbum()
    private val _state = MutableStateFlow(
        ImageWallUiState(
            defaultAlbum = defaultAlbum,
            pushAlbum = defaultAlbum,
        ),
    )
    val state: StateFlow<ImageWallUiState> = _state.asStateFlow()
    private var ignoreRevision = 0
    private var loadJob: Job? = null
    private var requestSeq = 0

    init {
        load(reset = true)
        viewModelScope.launch {
            repository.notesRevision.drop(1).collect {
                if (ignoreRevision > 0) {
                    ignoreRevision -= 1
                } else {
                    load(reset = true)
                }
            }
        }
    }

    fun togglePlatform(value: String?) {
        if (value == null) {
            if (_state.value.platforms.isEmpty()) return
            _state.value = _state.value.copy(platforms = emptySet(), selected = emptySet())
        } else {
            val next = if (value in _state.value.platforms) {
                _state.value.platforms - value
            } else {
                _state.value.platforms + value
            }
            _state.value = _state.value.copy(platforms = next, selected = emptySet())
        }
        load(reset = true)
    }

    fun setCloudMarked(value: Boolean?) {
        if (_state.value.cloudMarked == value) return
        _state.value = _state.value.copy(cloudMarked = value)
        load(reset = true)
    }

    fun setTelegramSynced(value: Boolean?) {
        if (_state.value.telegramSynced == value) return
        _state.value = _state.value.copy(telegramSynced = value)
        load(reset = true)
    }

    fun setStbPushed(value: Boolean?) {
        if (_state.value.stbPushed == value) return
        _state.value = _state.value.copy(stbPushed = value)
        load(reset = true)
    }

    fun setMedia(value: String?) {
        if (_state.value.media == value) return
        _state.value = _state.value.copy(media = value, selected = emptySet())
        load(reset = true)
    }

    fun setTidiedFilter(value: Boolean?) {
        if (_state.value.tidiedFilter == value) return
        _state.value = _state.value.copy(tidiedFilter = value, selected = emptySet())
        load(reset = true)
    }

    fun setSortOrder(value: String) {
        val order = if (value == "oldest") "oldest" else "newest"
        if (_state.value.sortOrder == order) return
        _state.value = _state.value.copy(sortOrder = order, selected = emptySet())
        load(reset = true)
    }

    fun toggleSelected(assetId: Long) {
        val current = _state.value
        val next = if (assetId in current.selected) current.selected - assetId else current.selected + assetId
        _state.value = current.copy(selected = next)
    }

    fun isSelectedDuringSwipe(assetId: Long): Boolean = assetId in _state.value.selected

    fun applySwipeSelection(assetId: Long, select: Boolean) {
        val current = _state.value
        val next = if (select) current.selected + assetId else current.selected - assetId
        if (next != current.selected) {
            _state.value = current.copy(selected = next)
        }
    }

    fun selectNote(assetId: Long, noteAssetIds: Set<Long>) {
        val current = _state.value
        _state.value = current.copy(selected = current.selected + noteAssetIds + assetId)
    }

    fun enterSelectionMode() {
        val current = _state.value
        _state.value = current.copy(selectionForced = true)
    }

    fun clearSelection() {
        _state.value = _state.value.copy(selected = emptySet(), selectionForced = false)
    }

    fun addToVault(assetId: Long) {
        if (_state.value.busy) return
        cancelLoad()
        val current = _state.value
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                repository.setAssetPrivate(assetId, true)
                _state.value = _state.value.copy(
                    busy = false,
                    items = _state.value.items.filterNot { it.id == assetId },
                    total = (_state.value.total - 1).coerceAtLeast(0),
                    selected = _state.value.selected - assetId,
                    message = "已加入私密库",
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun addSelectedToVault() {
        if (_state.value.busy) return
        val ids = _state.value.selected
        if (ids.isEmpty()) return
        cancelLoad()
        val current = _state.value
        ignoreRevision += 1
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                val response = repository.setAssetsPrivate(ids.toList(), true)
                val remaining = current.items.filterNot { it.id in ids }
                _state.value = _state.value.copy(
                    busy = false,
                    selected = emptySet(),
                    items = remaining,
                    total = (current.total - (current.items.size - remaining.size)).coerceAtLeast(0),
                    message = "已加入私密库 ${response.updated} 张",
                )
            } catch (error: Throwable) {
                ignoreRevision = (ignoreRevision - 1).coerceAtLeast(0)
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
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

    fun selectPushAlbum(album: StbAlbum?) {
        _state.value = _state.value.copy(pushAlbum = album)
    }

    fun refreshDefaultAlbum() {
        val album = stbPreferences.defaultAlbum()
        _state.value = _state.value.copy(defaultAlbum = album, pushAlbum = album)
    }

    fun retry() {
        load(reset = true)
    }

    fun loadMore() {
        val current = _state.value
        if (current.loading || current.loadingMore) return
        if (current.items.size >= current.total) return
        load(reset = false)
    }

    private fun cancelLoad() {
        requestSeq += 1
        loadJob?.cancel()
        loadJob = null
        val current = _state.value
        if (current.loading || current.loadingMore) {
            _state.value = current.copy(loading = false, loadingMore = false)
        }
    }

    fun load(reset: Boolean) {
        val current = _state.value
        if (!reset && (current.loading || current.loadingMore)) return
        if (!reset && current.items.size >= current.total) return
        // 新请求取消旧请求：加载中切换筛选/排序不会被丢弃，旧响应也不会覆盖新筛选结果
        loadJob?.cancel()
        val seq = ++requestSeq
        val nextPage = if (reset) 1 else current.page + 1
        val filters = current
        _state.value = current.copy(
            loading = reset,
            loadingMore = !reset,
            error = null,
        )
        loadJob = viewModelScope.launch {
            try {
                // 60ms 合并连续快速点击筛选
                if (reset) delay(60)
                val response = repository.wallAssets(
                    page = nextPage,
                    query = "",
                    platforms = filters.platforms,
                    cloudMarked = filters.cloudMarked,
                    telegramSynced = filters.telegramSynced,
                    stbPushed = filters.stbPushed,
                    media = filters.media,
                    tidied = filters.tidiedFilter,
                    order = filters.sortOrder,
                )
                if (seq != requestSeq) return@launch
                val latest = _state.value
                val merged = if (reset) {
                    response.items.distinctBy { it.id }
                } else {
                    (latest.items + response.items).distinctBy { it.id }
                }
                _state.value = latest.copy(
                    items = merged,
                    total = response.total,
                    page = nextPage,
                    loading = false,
                    loadingMore = false,
                    error = null,
                )
            } catch (error: CancellationException) {
                throw error
            } catch (error: Throwable) {
                if (seq != requestSeq) return@launch
                val latest = _state.value
                _state.value = if (reset) {
                    latest.copy(
                        items = emptyList(),
                        total = 0,
                        page = 1,
                        loading = false,
                        loadingMore = false,
                        error = error.userMessage(),
                    )
                } else {
                    latest.copy(
                        loading = false,
                        loadingMore = false,
                        error = error.userMessage(),
                    )
                }
            }
        }
    }

    fun deleteAssets(ids: Set<Long>) {
        if (_state.value.busy || ids.isEmpty()) return
        cancelLoad()
        val current = _state.value
        ignoreRevision += 1
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                val response = repository.deleteAssets(ids.toList())
                val remaining = current.items.filterNot { it.id in ids }
                _state.value = _state.value.copy(
                    busy = false,
                    selected = emptySet(),
                    selectionForced = false,
                    items = remaining,
                    total = (current.total - response.deleted).coerceAtLeast(0),
                    message = "已删除 ${response.deleted} 张图片",
                )
            } catch (error: Throwable) {
                ignoreRevision = (ignoreRevision - 1).coerceAtLeast(0)
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun tidySelected(ids: Set<Long>) {
        if (_state.value.busy || ids.isEmpty()) return
        cancelLoad()
        val current = _state.value
        ignoreRevision += 1
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                val response = repository.tidyAssets(ids.toList())
                val remaining = current.items.filterNot { it.id in ids }
                _state.value = _state.value.copy(
                    busy = false,
                    selected = emptySet(),
                    selectionForced = false,
                    items = remaining,
                    total = (current.total - response.updated).coerceAtLeast(0),
                    message = "已标记 ${response.updated} 张为已整理",
                )
            } catch (error: Throwable) {
                ignoreRevision = (ignoreRevision - 1).coerceAtLeast(0)
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun pushAssets(ids: Set<Long>, albumName: String, albumId: String) {
        if (_state.value.busy || ids.isEmpty()) return
        // 推送在途时不允许列表重新加载覆盖选中快照，先取消分页请求
        cancelLoad()
        val current = _state.value
        val picked = current.items.filter { it.id in ids }
        if (picked.isEmpty()) return
        val name = albumName.trim()
        val resolvedAlbumId = albumId.takeIf { it.isNotBlank() }
            ?: stbPreferences.defaultAlbum()?.takeIf { it.name == name }?.id.orEmpty()
        ignoreRevision += 1
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                val result = repository.pushAssetsToStb(picked, name, resolvedAlbumId)
                val message = when {
                    result.failed > 0 -> "推送完成，${result.failed} 张失败"
                    result.pushed > 0 -> "已推送 ${result.pushed} 张到 STB"
                    result.skipped > 0 -> "图片已存在，跳过 ${result.skipped} 张"
                    else -> "推送完成"
                }
                val updated = if (result.failed == 0) {
                    current.items.map { item ->
                        if (item.id in ids) item.copy(stbPushed = true) else item
                    }
                } else {
                    current.items
                }
                val remaining = if (current.stbPushed == false && result.failed == 0) {
                    updated.filterNot { it.id in ids }
                } else {
                    updated
                }
                _state.value = _state.value.copy(
                    busy = false,
                    selected = emptySet(),
                    items = remaining,
                    total = (current.total - (current.items.size - remaining.size)).coerceAtLeast(0),
                    message = message,
                )
            } catch (error: Throwable) {
                ignoreRevision = (ignoreRevision - 1).coerceAtLeast(0)
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun openExpiredScan() {
        val current = _state.value
        if (current.expiredScanning || current.expiredRepairing) return
        _state.value = current.copy(
            expiredOpen = true,
            expiredResult = null,
            expiredRepair = null,
            expiredError = null,
        )
        scanExpired()
    }

    fun scanExpired() {
        if (_state.value.expiredScanning || _state.value.expiredRepairing) return
        _state.value = _state.value.copy(
            expiredScanning = true,
            expiredScanProgress = 0f,
            expiredResult = null,
            expiredRepair = null,
            expiredError = null,
        )
        viewModelScope.launch {
            try {
                val started = repository.startExpiredScan()
                val taskId = started.taskId
                if (started.status == "done" || taskId.isBlank()) {
                    _state.value = _state.value.copy(
                        expiredScanning = false,
                        expiredScanProgress = 1f,
                        expiredResult = started,
                        expiredError = null,
                    )
                    return@launch
                }
                var finished: ExpiredScanResult? = null
                for (attempt in 0 until 90) {
                    delay(2000)
                    // 探测是并行批量请求，无逐张进度时用时间近似推进，避免进度条卡在 0
                    val approx = ((attempt + 1) / 90f).coerceAtMost(0.92f)
                    _state.value = _state.value.copy(expiredScanProgress = approx)
                    val status = repository.expiredScanStatus(taskId)
                    if (status.status == "done") {
                        finished = status
                        break
                    }
                    if (status.status == "failed") {
                        _state.value = _state.value.copy(
                            expiredScanning = false,
                            expiredError = status.error.ifBlank { "检测任务失败，请稍后重试" },
                        )
                        return@launch
                    }
                }
                val result = finished
                if (result != null) {
                    _state.value = _state.value.copy(
                        expiredScanning = false,
                        expiredScanProgress = 1f,
                        expiredResult = result,
                        expiredError = null,
                    )
                } else {
                    _state.value = _state.value.copy(
                        expiredScanning = false,
                        expiredError = "检测超时，请稍后重试",
                    )
                }
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    expiredScanning = false,
                    expiredError = error.userMessage(),
                )
            }
        }
    }

    fun repairExpired() {
        val current = _state.value
        val result = current.expiredResult ?: return
        if (current.expiredScanning || current.expiredRepairing) return
        val noteIds = result.noteIds.ifEmpty { result.items.map { it.noteId }.distinct() }
        if (noteIds.isEmpty()) return
        _state.value = current.copy(
            expiredRepairing = true,
            expiredRepairProgress = 0f,
            expiredError = null,
        )
        viewModelScope.launch {
            try {
                val started = repository.startRepairExpiredAssets(noteIds)
                if (
                    started.taskId.isBlank() ||
                    started.status == "done" ||
                    started.status == "failed" ||
                    started.progressComplete
                ) {
                    finishRepair(
                        if (started.status == "running") started.copy(status = "done") else started,
                    )
                    return@launch
                }
                var latest = started
                var completedAt: RepairExpiredResult? = null
                for (attempt in 0 until 180) {
                    delay(if (latest.progressComplete) 400 else 1500)
                    latest = repository.repairExpiredStatus(started.taskId)
                    val progress = if (latest.total > 0) {
                        latest.processed.toFloat() / latest.total
                    } else {
                        latest.progress / 100f
                    }
                    _state.value = _state.value.copy(
                        expiredRepairProgress = progress.coerceIn(0f, 1f),
                    )
                    if (latest.status == "failed") {
                        completedAt = latest
                        break
                    }
                    if (latest.status == "done") {
                        completedAt = latest
                        break
                    }
                    if (latest.progressComplete) {
                        // 进度已到顶：再等一拍拿终态，仍 running 则按完成收尾
                        if (completedAt == null) {
                            completedAt = latest
                            continue
                        }
                        completedAt = latest.copy(status = "done")
                        break
                    }
                }
                val finished = completedAt
                if (finished == null) {
                    _state.value = _state.value.copy(
                        expiredRepairing = false,
                        expiredError = "修复超时，请稍后重试",
                    )
                    return@launch
                }
                finishRepair(
                    if (finished.status == "running") finished.copy(status = "done") else finished,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    expiredRepairing = false,
                    expiredError = error.userMessage(),
                )
            }
        }
    }

    private fun finishRepair(repaired: RepairExpiredResult) {
        val failed = repaired.failedNotes.size
        _state.value = _state.value.copy(
            expiredRepairing = false,
            expiredRepairProgress = 1f,
            expiredRepair = repaired,
            message = if (repaired.status == "failed") {
                repaired.error.ifBlank { "修复任务失败，请稍后重试" }
            } else if (failed > 0) {
                "修复 ${repaired.notes} 篇，更新 ${repaired.updated} 张，${failed} 篇失败"
            } else {
                "修复 ${repaired.notes} 篇，更新 ${repaired.updated} 张"
            },
            expiredError = if (repaired.status == "failed") {
                repaired.error.ifBlank { "修复任务失败，请稍后重试" }
            } else {
                null
            },
        )
        repository.notesRevision.update { it + 1 }
    }

    fun closeExpiredScan() {
        val current = _state.value
        if (current.expiredScanning || current.expiredRepairing) return
        _state.value = current.copy(expiredOpen = false, expiredError = null)
    }

    fun consumeMessage() {
        _state.value = _state.value.copy(message = null)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }
}
