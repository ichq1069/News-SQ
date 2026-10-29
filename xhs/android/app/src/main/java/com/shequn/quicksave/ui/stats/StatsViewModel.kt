package com.shequn.quicksave.ui.stats

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.AlbumStatItem
import com.shequn.quicksave.data.AlbumStatsResponse
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.WechatStatsOverview
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class StatsUiState(
    val days: Int = 7,
    val overview: WechatStatsOverview? = null,
    val albums: List<AlbumStatItem> = emptyList(),
    val loading: Boolean = false,
    val error: String? = null,
)

class StatsViewModel(
    private val repository: QuickSaveRepository,
) : ViewModel() {
    private val _state = MutableStateFlow(StatsUiState())
    val state: StateFlow<StatsUiState> = _state.asStateFlow()

    init {
        load(days = 7)
    }

    fun setDays(days: Int) {
        if (days == _state.value.days && _state.value.overview != null) return
        load(days = days)
    }

    fun refresh() {
        load(days = _state.value.days, refresh = true)
    }

    private fun load(days: Int, refresh: Boolean = false) {
        val current = _state.value
        if (current.loading) return
        _state.value = current.copy(days = days, loading = true, error = null)
        viewModelScope.launch {
            val overviewResult = runCatching { repository.wechatStatsOverview(days, refresh) }
            val overview = overviewResult.getOrNull()
            val albumsResult = if (overview != null) {
                runCatching {
                    repository.wechatAlbumStats(
                        dateFrom = overview.range.start.take(10),
                        dateTo = overview.range.end.take(10),
                    )
                }
            } else {
                Result.success(AlbumStatsResponse())
            }
            val failure = overviewResult.exceptionOrNull() ?: albumsResult.exceptionOrNull()
            _state.value = _state.value.copy(
                overview = overview ?: _state.value.overview,
                albums = albumsResult.getOrNull()?.items ?: _state.value.albums,
                loading = false,
                error = failure?.userMessage(),
            )
        }
    }
}
