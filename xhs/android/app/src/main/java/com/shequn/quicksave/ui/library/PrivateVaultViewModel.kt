package com.shequn.quicksave.ui.library

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.PrivateAsset
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class PrivateVaultUiState(
    val items: List<PrivateAsset> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val loading: Boolean = false,
    val loadingMore: Boolean = false,
    val busyId: Long? = null,
    val error: String? = null,
    val message: String? = null,
)

class PrivateVaultViewModel(
    private val repository: QuickSaveRepository,
) : ViewModel() {
    private val _state = MutableStateFlow(PrivateVaultUiState())
    val state: StateFlow<PrivateVaultUiState> = _state.asStateFlow()

    init {
        load(reset = true)
    }

    fun retry() = load(reset = true)

    fun loadMore() {
        val current = _state.value
        if (current.loading || current.loadingMore) return
        if (current.items.size >= current.total) return
        load(reset = false)
    }

    private fun load(reset: Boolean) {
        val current = _state.value
        if (current.loading || current.loadingMore) return
        val nextPage = if (reset) 1 else current.page + 1
        _state.value = current.copy(loading = reset, loadingMore = !reset, error = null)
        viewModelScope.launch {
            try {
                val response = repository.privateAssets(page = nextPage)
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

    fun removeFromVault(assetId: Long) {
        val current = _state.value
        if (current.busyId != null) return
        _state.value = current.copy(busyId = assetId, error = null)
        viewModelScope.launch {
            try {
                repository.setAssetPrivate(assetId, false)
                _state.value = _state.value.copy(
                    busyId = null,
                    items = _state.value.items.filterNot { it.id == assetId },
                    total = (_state.value.total - 1).coerceAtLeast(0),
                    message = "已移出私密库",
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(busyId = null, error = error.userMessage())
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
