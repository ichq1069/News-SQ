package com.shequn.quicksave.ui.library

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.launch

data class LibraryUiState(
    val query: String = "",
    val platform: String? = null,
    val items: List<SavedNote> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val loading: Boolean = false,
    val loadingMore: Boolean = false,
    val error: String? = null,
)

class LibraryViewModel(
    private val repository: QuickSaveRepository,
) : ViewModel() {
    private val _state = MutableStateFlow(LibraryUiState())
    val state: StateFlow<LibraryUiState> = _state.asStateFlow()

    private var searchJob: Job? = null

    init {
        load(reset = true)
        viewModelScope.launch {
            repository.notesRevision.drop(1).collect {
                load(reset = true)
            }
        }
    }

    fun onQueryChange(value: String) {
        _state.value = _state.value.copy(query = value)
        searchJob?.cancel()
        searchJob = viewModelScope.launch {
            delay(380)
            load(reset = true)
        }
    }

    fun setPlatform(platform: String?) {
        if (_state.value.platform == platform) return
        _state.value = _state.value.copy(platform = platform)
        load(reset = true)
    }

    fun retry() {
        load(reset = true)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }

    fun loadMore() {
        val current = _state.value
        if (current.loading || current.loadingMore) return
        if (current.items.size >= current.total) return
        load(reset = false)
    }

    fun load(reset: Boolean) {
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
                val response = repository.notes(
                    page = nextPage,
                    query = current.query,
                    platform = current.platform,
                )
                val merged = if (reset) response.items else current.items + response.items
                _state.value = _state.value.copy(
                    items = merged,
                    total = response.total,
                    page = nextPage,
                    loading = false,
                    loadingMore = false,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loading = false,
                    loadingMore = false,
                    error = error.userMessage(),
                )
            }
        }
    }
}
