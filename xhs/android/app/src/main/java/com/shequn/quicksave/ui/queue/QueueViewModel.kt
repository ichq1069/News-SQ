package com.shequn.quicksave.ui.queue

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.CrawlJob
import com.shequn.quicksave.data.PlatformJob
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.TrashItem
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.launch

data class QueueUiState(
    val items: List<PlatformJob> = emptyList(),
    val loading: Boolean = false,
    val error: String? = null,
    val tab: Int = 0,
    val trashKind: String = "note",
    val trashItems: List<TrashItem> = emptyList(),
    val trashLoading: Boolean = false,
    val trashError: String? = null,
    val restoringId: Long? = null,
    val purgingId: Long? = null,
    val clearing: Boolean = false,
)

class QueueViewModel(
    private val repository: QuickSaveRepository,
) : ViewModel() {
    private val _state = kotlinx.coroutines.flow.MutableStateFlow(QueueUiState())
    val state: kotlinx.coroutines.flow.StateFlow<QueueUiState> = _state

    init {
        refresh()
    }

    fun refresh(silent: Boolean = false) {
        if (_state.value.loading) return
        if (!silent) {
            _state.value = _state.value.copy(loading = true, error = null)
        }
        viewModelScope.launch {
            try {
                val xJobs = repository.jobs("x", page = 1, pageSize = 30).items
                val insJobs = repository.jobs("ins", page = 1, pageSize = 30).items
                val quickJobs = repository.quickJobs(pageSize = 30).items
                val merged = (
                    xJobs.map { PlatformJob("x", it) } +
                        insJobs.map { PlatformJob("ins", it) } +
                        quickJobs.map { PlatformJob("quick", it) }
                    ).sortedWith(
                    compareByDescending<PlatformJob> { it.job.createdAt.orEmpty() }
                        .thenByDescending { it.job.id },
                )
                _state.value = _state.value.copy(items = merged, loading = false, error = null)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(loading = false, error = error.userMessage())
            }
        }
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }

    fun selectTab(index: Int) {
        if (_state.value.tab == index) return
        _state.value = _state.value.copy(tab = index)
        if (index == 1) {
            loadTrash()
        } else {
            refresh()
        }
    }

    fun selectTrashKind(kind: String) {
        if (_state.value.trashKind == kind) return
        _state.value = _state.value.copy(trashKind = kind)
        loadTrash()
    }

    fun loadTrash() {
        if (_state.value.trashLoading) return
        val kind = _state.value.trashKind
        _state.value = _state.value.copy(trashLoading = true, trashError = null)
        viewModelScope.launch {
            try {
                val response = repository.trash(kind)
                _state.value = _state.value.copy(
                    trashItems = response.items,
                    trashLoading = false,
                    trashError = null,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    trashLoading = false,
                    trashError = error.userMessage(),
                )
            }
        }
    }

    fun restore(item: TrashItem) {
        if (_state.value.restoringId != null || _state.value.purgingId != null) return
        _state.value = _state.value.copy(restoringId = item.id)
        viewModelScope.launch {
            try {
                if (item.kind == "note") {
                    repository.restoreNote(item.id)
                } else {
                    repository.restoreAsset(item.id)
                }
                _state.value = _state.value.copy(restoringId = null)
                loadTrash()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    restoringId = null,
                    trashError = error.userMessage(),
                )
            }
        }
    }
    fun purge(item: TrashItem) {
        if (_state.value.purgingId != null || _state.value.restoringId != null) return
        _state.value = _state.value.copy(purgingId = item.id, trashError = null)
        viewModelScope.launch {
            try {
                if (item.kind == "note") {
                    repository.purgeNote(item.id)
                } else {
                    repository.purgeAsset(item.id)
                }
                _state.value = _state.value.copy(purgingId = null)
                loadTrash()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    purgingId = null,
                    trashError = error.userMessage(),
                )
            }
        }
    }

    fun clearTrash() {
        if (_state.value.clearing || _state.value.purgingId != null) return
        _state.value = _state.value.copy(clearing = true, trashError = null)
        viewModelScope.launch {
            try {
                repository.clearTrash()
                _state.value = _state.value.copy(clearing = false)
                loadTrash()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    clearing = false,
                    trashError = error.userMessage(),
                )
            }
        }
    }
}

data class JobDetailUiState(
    val job: CrawlJob? = null,
    val loading: Boolean = true,
    val error: String? = null,
)

class JobDetailViewModel(
    private val repository: QuickSaveRepository,
    private val platform: String,
    private val jobId: Long,
) : ViewModel() {
    private val _state = kotlinx.coroutines.flow.MutableStateFlow(JobDetailUiState())
    val state: kotlinx.coroutines.flow.StateFlow<JobDetailUiState> = _state

    init {
        refresh()
    }

    private var inFlight = false

    fun refresh(silent: Boolean = false) {
        if (inFlight) return
        inFlight = true
        if (!silent) {
            _state.value = _state.value.copy(loading = true, error = null)
        }
        viewModelScope.launch {
            try {
                val job = repository.job(platform, jobId)
                _state.value = JobDetailUiState(job = job, loading = false, error = null)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(loading = false, error = error.userMessage())
            } finally {
                inFlight = false
            }
        }
    }
}
