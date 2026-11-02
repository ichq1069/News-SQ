package com.shequn.quicksave.ui.library

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.TidyPreferences
import com.shequn.quicksave.data.WallAsset
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class TidyUiState(
    val items: List<WallAsset> = emptyList(),
    val index: Int = 0,
    val page: Int = 0,
    val total: Int = 0,
    val rawLoaded: Int = 0,
    val loading: Boolean = false,
    val loadingMore: Boolean = false,
    val busy: Boolean = false,
    val deletedCount: Int = 0,
    val skippedCount: Int = 0,
    val tidiedCount: Int = 0,
    val pending: List<WallAsset> = emptyList(),
    val batchSelected: Set<Long> = emptySet(),
    val batchMode: Boolean = false,
    val hasMore: Boolean = false,
    val error: String? = null,
    val message: String? = null,
) {
    val current: WallAsset? get() = items.getOrNull(index)
    val finished: Boolean get() = !loading && !loadingMore && !hasMore && current == null
    val reviewed: Int get() = (index + pending.size).coerceAtMost(total.coerceAtLeast(index))
    val upcoming: List<WallAsset> get() = items.drop(index + 1).take(3)
}

class TidyViewModel(
    private val repository: QuickSaveRepository,
    private val preferences: TidyPreferences,
) : ViewModel() {
    companion object {
        private const val BATCH_SIZE = 42
    }
    private val _state = MutableStateFlow(TidyUiState(skippedCount = preferences.skippedIds().size))
    val state: StateFlow<TidyUiState> = _state.asStateFlow()

    init {
        load(reset = true)
    }

    fun load(reset: Boolean = true) {
        val current = _state.value
        if (current.loading || current.loadingMore) return
        val nextPage = if (reset) 1 else current.page + 1
        _state.value = current.copy(
            loading = reset,
            loadingMore = !reset,
            error = null,
        )
        viewModelScope.launch {
            try {
                val response = repository.wallAssets(
                    page = nextPage,
                    pageSize = 60,
                    media = "image",
                    excludeTidied = true,
                )
                val skipped = preferences.skippedIds()
                val fresh = response.items.filter { it.id !in skipped }
                val state = _state.value
                val merged = if (reset) fresh else state.items + fresh
                val rawLoaded = if (reset) response.items.size else state.rawLoaded + response.items.size
                _state.value = state.copy(
                    items = merged,
                    total = response.total,
                    rawLoaded = rawLoaded,
                    page = nextPage,
                    index = if (reset) 0 else state.index,
                    deletedCount = if (reset) 0 else state.deletedCount,
                    skippedCount = skipped.size,
                    hasMore = rawLoaded < response.total,
                    loading = false,
                    loadingMore = false,
                )
                maybeLoadMore()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loading = false,
                    loadingMore = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    private fun maybeLoadMore() {
        val current = _state.value
        if (current.loading || current.loadingMore) return
        if (!current.hasMore) return
        if (current.items.size - current.index > 4) return
        load(reset = false)
    }

    fun skip() {
        val current = _state.value
        val asset = current.current ?: return
        if (current.busy) return
        preferences.markSkipped(asset.id)
        _state.value = current.copy(
            index = current.index + 1,
            skippedCount = current.skippedCount + 1,
        )
        maybeLoadMore()
    }

    fun queueCurrent() {
        val current = _state.value
        val asset = current.current ?: return
        if (current.busy) return
        val remaining = current.items.toMutableList().apply {
            if (current.index in indices) removeAt(current.index)
        }
        _state.value = current.copy(
            items = remaining,
            pending = current.pending + asset,
            message = "已放入待删除区",
        )
        maybeLoadMore()
    }

    fun undo() {
        val current = _state.value
        val asset = current.pending.lastOrNull() ?: return
        if (current.busy) return
        val restored = current.items.toMutableList().apply {
            add(current.index.coerceAtMost(size), asset)
        }
        _state.value = current.copy(
            items = restored,
            pending = current.pending.dropLast(1),
            message = "已撤销待删除",
        )
    }

    fun removePending(assetId: Long) {
        val current = _state.value
        val asset = current.pending.firstOrNull { it.id == assetId } ?: return
        if (current.busy) return
        val restored = current.items.toMutableList().apply {
            add(current.index.coerceAtMost(size), asset)
        }
        _state.value = current.copy(
            items = restored,
            pending = current.pending.filterNot { it.id == assetId },
        )
    }

    fun clearPending() {
        val current = _state.value
        if (current.pending.isEmpty() || current.busy) return
        val restored = current.items.toMutableList().apply {
            addAll(current.index.coerceAtMost(size), current.pending)
        }
        _state.value = current.copy(
            items = restored,
            pending = emptyList(),
            message = "已保留待删除图片",
        )
    }

    fun enterBatchMode() {
        _state.value = _state.value.copy(batchMode = true, batchSelected = emptySet())
    }

    fun exitBatchMode() {
        _state.value = _state.value.copy(batchMode = false, batchSelected = emptySet())
    }

    fun toggleBatchSelected(assetId: Long) {
        val current = _state.value
        val next = if (assetId in current.batchSelected) {
            current.batchSelected - assetId
        } else {
            current.batchSelected + assetId
        }
        _state.value = current.copy(batchSelected = next)
    }

    fun selectAllBatch() {
        val current = _state.value
        val visible = current.items.drop(current.index).take(BATCH_SIZE)
        _state.value = current.copy(batchSelected = visible.map { it.id }.toSet())
    }

    fun clearBatchSelection() {
        _state.value = _state.value.copy(batchSelected = emptySet())
    }

    fun deleteBatchSelected() {
        val current = _state.value
        val ids = current.batchSelected
        if (current.busy || ids.isEmpty()) return
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                repository.deleteAssets(ids.toList())
                val remaining = current.items.filterNot { it.id in ids }
                _state.value = _state.value.copy(
                    busy = false,
                    batchSelected = emptySet(),
                    items = remaining,
                    deletedCount = current.deletedCount + ids.size,
                    message = "已删除 ${ids.size} 张，可在回收站恢复",
                )
                maybeLoadMore()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun tidyBatchSelected() {
        val current = _state.value
        if (current.busy) return
        val selectedIds = current.batchSelected
        val visible = current.items.drop(current.index).take(BATCH_SIZE)
        val toTidy = visible.filterNot { it.id in selectedIds }.map { it.id }
        if (selectedIds.isEmpty() && toTidy.isEmpty()) return
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                if (selectedIds.isNotEmpty()) {
                    repository.deleteAssets(selectedIds.toList())
                }
                val response = if (toTidy.isNotEmpty()) {
                    repository.tidyAssets(toTidy)
                } else {
                    null
                }
                val removed = selectedIds + toTidy.toSet()
                val remaining = current.items.filterNot { it.id in removed }
                val deletedMsg = if (selectedIds.isNotEmpty()) "删除 ${selectedIds.size} 张" else ""
                val tidiedMsg = response?.let { "标记 ${it.updated} 张已整理" } ?: ""
                val msg = listOf(
                    deletedMsg,
                    tidiedMsg,
                    if (toTidy.isNotEmpty()) "本批剩余已纳入已整理" else "",
                )
                    .filter { it.isNotBlank() }
                    .joinToString("，")
                _state.value = _state.value.copy(
                    busy = false,
                    batchSelected = emptySet(),
                    items = remaining,
                    deletedCount = current.deletedCount + selectedIds.size,
                    tidiedCount = current.tidiedCount + (response?.updated ?: 0),
                    message = msg,
                )
                maybeLoadMore()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun commitPending() {
        val current = _state.value
        if (current.pending.isEmpty() || current.busy) return
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                repository.deleteAssets(current.pending.map { it.id })
                _state.value = _state.value.copy(
                    busy = false,
                    pending = emptyList(),
                    deletedCount = current.deletedCount + current.pending.size,
                    message = "已删除 ${current.pending.size} 张，可在回收站恢复",
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun resetSkipped() {
        val current = _state.value
        if (current.busy || current.loading) return
        preferences.clearSkipped()
        _state.value = current.copy(skippedCount = 0, index = 0, deletedCount = 0)
        load(reset = true)
    }

    fun consumeMessage() {
        _state.value = _state.value.copy(message = null)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }
}
