package com.shequn.quicksave.ui.quick

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.AccountPreferences
import com.shequn.quicksave.data.AppLogService
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.QuickSaveResponse
import com.shequn.quicksave.data.QuickSaveResult
import com.shequn.quicksave.data.isSupportedShareLink
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.time.LocalDateTime

data class QuickSaveUiState(
    val text: String = "",
    val autoSave: Boolean = true,
    val loading: Boolean = false,
    val results: List<QuickSaveResult> = emptyList(),
    val total: Int = 0,
    val saved: Int = 0,
    val skipped: Int = 0,
    val failed: Int = 0,
    val error: String? = null,
    val accountSelection: Map<String, Long> = emptyMap(),
    val promptOpen: Boolean = false,
    val promptText: String = "",
)

/** 新识别到的剪贴板内容：清掉上一轮提交结果，弹窗按钮回到「提交」 */
private fun QuickSaveUiState.freshPrompt(): QuickSaveUiState = copy(
    results = emptyList(),
    total = 0,
    saved = 0,
    skipped = 0,
    failed = 0,
)

class QuickSaveViewModel(
    private val repository: QuickSaveRepository,
    private val accountPreferences: AccountPreferences,
) : ViewModel() {
    private val _state = MutableStateFlow(
        QuickSaveUiState(accountSelection = accountPreferences.selected()),
    )
    val state: StateFlow<QuickSaveUiState> = _state.asStateFlow()
    private var lastClipboard = ""
    private var pollJob: Job? = null

    fun onTextChange(value: String) {
        _state.value = _state.value.copy(text = value, error = null)
    }

    fun onClipboardDetected(value: String): Boolean {
        val current = _state.value
        val text = value.trim()
        if (text.isBlank() || text == lastClipboard) return false
        if (!text.contains("http://", ignoreCase = true) &&
            !text.contains("https://", ignoreCase = true)
        ) {
            return false
        }
        if (current.text.isNotBlank() || current.loading) return false
        lastClipboard = text
        _state.value = current.copy(text = formatLinks(text), error = null)
        return true
    }

    /** 浮窗点击：剪贴板有链接则直接保存，不再弹二次确认 */
    fun onFloatingLink(value: String) {
        val text = value.trim()
        if (!isSupportedShareLink(text)) return
        lastClipboard = text
        _state.value = _state.value.copy(
            text = formatLinks(text),
            promptOpen = false,
            promptText = "",
            error = null,
        )
        save()
    }

    /** 系统分享进入：直接解析并保存，无需再确认 */
    fun onShareIntent(value: String) {
        val text = value.trim()
        if (!isSupportedShareLink(text)) return
        lastClipboard = text
        _state.value = _state.value.copy(
            text = formatLinks(text),
            promptOpen = false,
            promptText = "",
            error = null,
        )
        save()
    }

    fun onClipboardPrompt(value: String) {
        val text = value.trim()
        if (!isSupportedShareLink(text)) return
        val formatted = formatLinks(text)
        lastClipboard = text
        _state.value = _state.value.copy(
            text = formatted,
            promptOpen = true,
            promptText = formatted,
            error = null,
        ).freshPrompt()
    }

    fun onClipboardScan(value: String): Boolean {
        val text = value.trim()
        if (!containsLink(text)) return false
        lastClipboard = text
        _state.value = _state.value.copy(
            text = formatLinks(text),
            promptOpen = true,
            promptText = formatLinks(text),
            error = null,
        ).freshPrompt()
        return true
    }

    fun onPromptTextChange(value: String) {
        _state.value = _state.value.copy(
            promptText = value,
            text = value,
            error = null,
        )
    }

    fun submitPrompt() {
        val current = _state.value
        val text = current.promptText.trim()
        if (text.isBlank()) {
            _state.value = current.copy(error = "内容不能为空")
            return
        }
        _state.value = current.copy(text = text, error = null)
        save()
    }

    fun dismissPrompt() {
        _state.value = _state.value.copy(promptOpen = false, promptText = "")
    }

    private fun formatLinks(value: String): String =
        Regex("(?<=[^\\n])(https?://)").replace(value) { match ->
            "\n${match.value}"
        }

    private fun containsLink(value: String): Boolean =
        value.contains("http://", ignoreCase = true) || value.contains("https://", ignoreCase = true)

    fun setAutoSave(value: Boolean) {
        _state.value = _state.value.copy(autoSave = value)
    }

    fun clear() {
        pollJob?.cancel()
        _state.value = _state.value.copy(
            text = "",
            results = emptyList(),
            total = 0,
            saved = 0,
            skipped = 0,
            failed = 0,
            error = null,
            promptOpen = false,
            promptText = "",
        )
    }

    fun onClipboardPasted(value: String, autoSave: Boolean) {
        _state.value = _state.value.copy(text = formatLinks(value), error = null)
        if (autoSave && containsLink(value)) {
            save()
        }
    }

    fun save() {
        val current = _state.value
        if (current.loading) return
        val text = current.text.trim()
        if (text.isBlank()) {
            _state.value = current.copy(error = "先粘贴分享文本或链接")
            return
        }
        viewModelScope.launch {
            AppLogService.collectOperation("operation", "速存链接入库：${text.take(20)}")
            _state.value = current.copy(loading = true, error = null)
            pollJob?.cancel()
            try {
                val response: QuickSaveResponse = repository.quickSave(text, current.accountSelection)
                val now = LocalDateTime.now().toString()
                val results = response.results.map { result ->
                    if (result.createdAt.isBlank()) result.copy(createdAt = now) else result
                }
                _state.value = _state.value.copy(
                    loading = false,
                    results = results,
                    total = response.total,
                    saved = response.saved,
                    skipped = response.skipped,
                    failed = response.failed,
                    error = when {
                        results.isEmpty() && response.message.isNotBlank() -> response.message
                        results.isNotEmpty() && response.saved == 0 && response.skipped > 0 &&
                            response.failed == 0 -> "内容库已有该作品，未重复提交"
                        else -> null
                    },
                )
                pollQueuedResults()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loading = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    private fun pollQueuedResults() {
        if (_state.value.results.none { it.status == "queued" && it.jobPlatform == "quick" && it.jobId != null }) {
            return
        }
        pollJob?.cancel()
        pollJob = viewModelScope.launch {
            repeat(120) {
                delay(2000)
                val current = _state.value
                val pending = current.results.filter {
                    it.status == "queued" && it.jobPlatform == "quick" && it.jobId != null
                }
                if (pending.isEmpty()) return@launch
                var changed = false
                val updated = current.results.map { result ->
                    if (result.status != "queued" || result.jobPlatform != "quick" || result.jobId == null) {
                        result
                    } else {
                        try {
                            val job = repository.job("quick", result.jobId)
                            val refreshed = applyJob(result, job)
                            if (refreshed != result) changed = true
                            refreshed
                        } catch (_: Throwable) {
                            result
                        }
                    }
                }
                if (changed) {
                    val saved = updated.count { it.status == "saved" }
                    val skipped = updated.count { it.status == "exists" }
                    val failed = updated.count { it.status == "error" || it.status == "unsupported" }
                    _state.value = current.copy(
                        results = updated,
                        saved = saved,
                        skipped = skipped,
                        failed = failed,
                    )
                }
            }
        }
    }

    private fun applyJob(result: QuickSaveResult, job: com.shequn.quicksave.data.CrawlJob): QuickSaveResult {
        if (job.active) {
            val serverProgress = (job.serverProgress ?: 0).coerceIn(0, 100)
            return if (serverProgress > result.progress) {
                result.copy(progress = serverProgress, message = "处理中 ${serverProgress}%")
            } else {
                result
            }
        }
        val status = when {
            job.status == "cancelled" -> "error"
            job.failed > 0 || job.status == "failed" -> "error"
            job.succeeded > 0 -> "saved"
            job.skipped > 0 -> "exists"
            else -> "error"
        }
        return result.copy(
            status = status,
            progress = 100,
            title = job.title.ifBlank { result.title },
            coverUrl = job.coverUrl.ifBlank { result.coverUrl },
            authorName = job.authorName.ifBlank { result.authorName },
            noteId = job.items?.firstOrNull()?.shortcode?.ifBlank { result.noteId } ?: result.noteId,
            noteDbId = job.noteDbId ?: result.noteDbId,
            message = when {
                status == "error" -> job.error.ifBlank { result.message }
                status == "saved" -> job.resultStatus.ifBlank { "已保存到内容库" }
                else -> "内容库已有该内容"
            },
        )
    }
}
