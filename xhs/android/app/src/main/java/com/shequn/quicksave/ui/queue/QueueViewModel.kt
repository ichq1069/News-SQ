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
    val retryingKey: String? = null,
    val failedSummary: com.shequn.quicksave.data.FailedJobsSummary? = null,
    val failedLoading: Boolean = false,
    val batchRetrying: Boolean = false,
    val message: String? = null,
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
        loadFailedSummary()
    }

    /** 失败任务汇总：随刷新静默拉取，不打断主列表。 */
    fun loadFailedSummary() {
        if (_state.value.failedLoading) return
        _state.value = _state.value.copy(failedLoading = true)
        viewModelScope.launch {
            try {
                val summary = repository.failedJobsSummary()
                _state.value = _state.value.copy(
                    failedSummary = summary.takeIf { it.total > 0 },
                    failedLoading = false,
                )
            } catch (_: Throwable) {
                _state.value = _state.value.copy(failedLoading = false)
            }
        }
    }

    /** 一键重试失败任务（每次最多 50 条），完成后刷新汇总与列表。 */
    fun retryAllFailed() {
        if (_state.value.batchRetrying) return
        _state.value = _state.value.copy(batchRetrying = true, error = null)
        viewModelScope.launch {
            try {
                val response = repository.retryFailedJobs(maxCount = 50)
                _state.value = _state.value.copy(
                    batchRetrying = false,
                    message = "已重新排队 " + response.retried + " 个失败任务",
                )
                loadFailedSummary()
                refresh(silent = true)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(batchRetrying = false, error = error.userMessage())
            }
        }
    }

    fun consumeMessage() {
        _state.value = _state.value.copy(message = null)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }

    fun retryJob(entry: PlatformJob) {
        val key = "${entry.platform}-${entry.job.id}"
        if (_state.value.retryingKey != null) return
        _state.value = _state.value.copy(retryingKey = key, error = null)
        val force = entry.job.status == "pending" || entry.job.status == "running"
        viewModelScope.launch {
            try {
                repository.retryJob(entry.platform, entry.job.id, force = force)
                _state.value = _state.value.copy(retryingKey = null)
                refresh(silent = true)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    retryingKey = null,
                    error = error.userMessage(),
                )
            }
        }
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
    val retrying: Boolean = false,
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

    fun retry() {
        if (_state.value.retrying || _state.value.loading) return
        val job = _state.value.job ?: return
        val force = job.status == "pending" || job.status == "running"
        _state.value = _state.value.copy(retrying = true, error = null)
        viewModelScope.launch {
            try {
                repository.retryJob(platform, jobId, force = force)
                _state.value = _state.value.copy(retrying = false)
                refresh()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(retrying = false, error = error.userMessage())
            }
        }
    }
}
