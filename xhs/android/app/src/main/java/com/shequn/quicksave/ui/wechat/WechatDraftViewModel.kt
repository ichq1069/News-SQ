package com.shequn.quicksave.ui.wechat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.WechatAccount
import com.shequn.quicksave.data.WechatDraft
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class WechatDraftUiState(
    val accounts: List<WechatAccount> = emptyList(),
    val selectedAccountId: Long = 0L,
    val articleType: String = "news",
    val notes: List<SavedNote> = emptyList(),
    val notePage: Int = 1,
    val noteTotal: Int = 0,
    val selectedNoteIds: List<Long> = emptyList(),
    val drafts: List<WechatDraft> = emptyList(),
    val loadingAccounts: Boolean = false,
    val loadingNotes: Boolean = false,
    val loadingMoreNotes: Boolean = false,
    val loadingDrafts: Boolean = false,
    val generating: Boolean = false,
    val submittingId: Long = 0L,
    val deletingId: Long = 0L,
    val error: String? = null,
    val notice: String? = null,
) {
    val selectedAccount: WechatAccount?
        get() = accounts.firstOrNull { it.id == selectedAccountId }

    val hasMoreNotes: Boolean
        get() = notes.size < noteTotal
}

class WechatDraftViewModel(
    private val repository: QuickSaveRepository,
) : ViewModel() {
    private val _state = MutableStateFlow(WechatDraftUiState())
    val state: StateFlow<WechatDraftUiState> = _state.asStateFlow()

    init {
        loadAccounts()
        loadNotes(reset = true)
        loadDrafts()
    }

    fun loadAccounts() {
        _state.value = _state.value.copy(loadingAccounts = true, error = null)
        viewModelScope.launch {
            try {
                val accounts = repository.wechatAccounts().filter { it.enabled }
                val current = _state.value.selectedAccountId
                val selected = accounts.firstOrNull { it.id == current }?.id
                    ?: accounts.firstOrNull()?.id
                    ?: 0L
                _state.value = _state.value.copy(
                    accounts = accounts,
                    selectedAccountId = selected,
                    loadingAccounts = false,
                )
                loadDrafts()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loadingAccounts = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun selectAccount(accountId: Long) {
        if (_state.value.selectedAccountId == accountId) return
        _state.value = _state.value.copy(selectedAccountId = accountId)
        loadDrafts()
    }

    fun setArticleType(type: String) {
        if (_state.value.articleType == type) return
        val limit = if (type == "news") 8 else 20
        _state.value = _state.value.copy(
            articleType = type,
            selectedNoteIds = _state.value.selectedNoteIds.take(limit),
        )
    }

    fun toggleNote(noteId: Long) {
        val current = _state.value
        val selected = current.selectedNoteIds
        if (noteId in selected) {
            _state.value = current.copy(selectedNoteIds = selected - noteId)
            return
        }
        val limit = if (current.articleType == "news") 8 else 20
        if (selected.size >= limit) {
            _state.value = current.copy(error = "最多选择 $limit 篇笔记")
            return
        }
        _state.value = current.copy(selectedNoteIds = selected + noteId, error = null)
    }

    fun loadNotes(reset: Boolean = true) {
        val current = _state.value
        if (current.loadingNotes || current.loadingMoreNotes) return
        if (!reset && current.notes.size >= current.noteTotal) return
        val nextPage = if (reset) 1 else current.notePage + 1
        _state.value = current.copy(
            loadingNotes = reset,
            loadingMoreNotes = !reset,
            error = if (reset) null else current.error,
        )
        viewModelScope.launch {
            try {
                val response = repository.notes(page = nextPage, pageSize = 40)
                val merged = if (reset) response.items else _state.value.notes + response.items
                _state.value = _state.value.copy(
                    notes = merged,
                    notePage = nextPage,
                    noteTotal = response.total,
                    loadingNotes = false,
                    loadingMoreNotes = false,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loadingNotes = false,
                    loadingMoreNotes = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun loadDrafts() {
        val accountId = _state.value.selectedAccountId
        _state.value = _state.value.copy(loadingDrafts = true)
        viewModelScope.launch {
            try {
                val response = repository.wechatDrafts(
                    accountId = accountId.takeIf { it > 0 },
                )
                _state.value = _state.value.copy(
                    drafts = response.items,
                    loadingDrafts = false,
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loadingDrafts = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun generateDraft() {
        val current = _state.value
        if (current.generating) return
        if (current.selectedAccountId <= 0L) {
            _state.value = current.copy(error = "请先选择公众号")
            return
        }
        if (current.selectedNoteIds.isEmpty()) {
            _state.value = current.copy(error = "请先选择要生成草稿的笔记")
            return
        }
        val limit = if (current.articleType == "news") 8 else 20
        _state.value = current.copy(generating = true, error = null, notice = null)
        viewModelScope.launch {
            try {
                val draft = repository.createWechatDraft(
                    accountId = current.selectedAccountId,
                    noteIds = current.selectedNoteIds,
                    articleType = current.articleType,
                    limit = limit,
                )
                _state.value = _state.value.copy(
                    generating = false,
                    selectedNoteIds = emptyList(),
                    notice = "草稿已生成：${draft.title.ifBlank { "未命名" }}",
                )
                loadDrafts()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    generating = false,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun submitDraft(draft: WechatDraft) {
        if (_state.value.submittingId != 0L) return
        _state.value = _state.value.copy(submittingId = draft.id, error = null)
        viewModelScope.launch {
            try {
                repository.submitWechatDraft(draft.id)
                _state.value = _state.value.copy(
                    submittingId = 0L,
                    notice = "已提交到公众号草稿箱",
                )
                loadDrafts()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    submittingId = 0L,
                    error = error.userMessage(),
                )
                loadDrafts()
            }
        }
    }

    fun deleteDraft(draft: WechatDraft) {
        if (_state.value.deletingId != 0L) return
        _state.value = _state.value.copy(deletingId = draft.id, error = null)
        viewModelScope.launch {
            try {
                repository.deleteWechatDraft(draft.id)
                _state.value = _state.value.copy(
                    deletingId = 0L,
                    notice = "草稿已删除",
                )
                loadDrafts()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    deletingId = 0L,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun consumeNotice() {
        _state.value = _state.value.copy(notice = null)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }
}
