package com.shequn.quicksave.ui.library

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.NoteAsset
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

enum class ProcessDecision { KEEP, DELETE }

data class QuickProcessUiState(
    val note: SavedNote? = null,
    val images: List<NoteAsset> = emptyList(),
    val decisions: Map<Long, ProcessDecision> = emptyMap(),
    val history: List<Long> = emptyList(),
    val loading: Boolean = true,
    val busy: Boolean = false,
    val error: String? = null,
    val message: String? = null,
    val finished: Boolean = false,
) {
    val pending: List<NoteAsset> get() = images.filter { it.id !in decisions }
    val current: NoteAsset? get() = pending.firstOrNull()
    val processed: Int get() = images.count { it.id in decisions }
    val deleteIds: List<Long>
        get() = images.filter { decisions[it.id] == ProcessDecision.DELETE }.map { it.id }
    val keptCount: Int get() = images.count { decisions[it.id] == ProcessDecision.KEEP }
}

class QuickProcessViewModel(
    private val repository: QuickSaveRepository,
    private val noteId: Long,
) : ViewModel() {
    private val _state = MutableStateFlow(QuickProcessUiState())
    val state: StateFlow<QuickProcessUiState> = _state.asStateFlow()

    init {
        load()
    }

    fun load() {
        _state.value = _state.value.copy(loading = true, error = null)
        viewModelScope.launch {
            try {
                val note = repository.note(noteId)
                val images = note.assets.orEmpty()
                    .filter { it.assetType == "image" }
                    .sortedBy { it.sortOrder }
                _state.value = QuickProcessUiState(
                    note = note,
                    images = images,
                    loading = false,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(loading = false, error = error.userMessage())
            }
        }
    }

    fun keepCurrent() {
        val current = _state.value
        val asset = current.current ?: return
        if (current.busy) return
        _state.value = current.copy(
            decisions = current.decisions + (asset.id to ProcessDecision.KEEP),
            history = current.history + asset.id,
        )
    }

    fun deleteCurrent() {
        val current = _state.value
        val asset = current.current ?: return
        if (current.busy) return
        _state.value = current.copy(
            decisions = current.decisions + (asset.id to ProcessDecision.DELETE),
            history = current.history + asset.id,
        )
    }

    fun undo() {
        val current = _state.value
        val last = current.history.lastOrNull() ?: return
        if (current.busy) return
        _state.value = current.copy(
            decisions = current.decisions - last,
            history = current.history.dropLast(1),
        )
    }

    fun commit() {
        val current = _state.value
        if (current.busy) return
        val deleteIds = current.deleteIds
        if (deleteIds.isEmpty()) {
            _state.value = current.copy(
                finished = true,
                message = "已保留 ${current.keptCount} 张图片",
            )
            return
        }
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                val response = repository.deleteAssets(deleteIds)
                val message = if (response.deleted >= current.images.size) {
                    "全部删除，笔记已移入回收站"
                } else {
                    "已删除 ${response.deleted} 张，保留 ${current.images.size - response.deleted} 张"
                }
                _state.value = _state.value.copy(
                    busy = false,
                    finished = true,
                    message = message,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun deleteNote() {
        val current = _state.value
        if (current.busy) return
        _state.value = current.copy(busy = true, error = null)
        viewModelScope.launch {
            try {
                repository.deleteNote(noteId)
                _state.value = _state.value.copy(
                    busy = false,
                    finished = true,
                    message = "整篇笔记已移入回收站",
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busy = false, error = error.userMessage())
            }
        }
    }

    fun consumeMessage() {
        _state.value = _state.value.copy(message = null)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }
}
