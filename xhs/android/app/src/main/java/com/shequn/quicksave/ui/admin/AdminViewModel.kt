package com.shequn.quicksave.ui.admin

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.AdminAppAnalytics
import com.shequn.quicksave.data.AdminDuplicateItem
import com.shequn.quicksave.data.AdminIntermediateItem
import com.shequn.quicksave.data.AdminIntermediatePlan
import com.shequn.quicksave.data.AdminIntermediateSettings
import com.shequn.quicksave.data.AdminInviteCodeItem
import com.shequn.quicksave.data.AdminLogItem
import com.shequn.quicksave.data.AdminReviewAlbumOption
import com.shequn.quicksave.data.AdminReviewItem
import com.shequn.quicksave.data.AdminReviewKey
import com.shequn.quicksave.data.AdminReviewStats
import com.shequn.quicksave.data.AdminStatItem
import com.shequn.quicksave.data.AdminUserItem
import com.shequn.quicksave.data.AlbumBindingDetail
import com.shequn.quicksave.data.AlbumBindingItem
import com.shequn.quicksave.data.AlbumImageItem
import com.shequn.quicksave.data.AlbumBindingUpdateRequest
import com.shequn.quicksave.data.AlbumSettingsUpdateRequest
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class AdminUiState(
    val overview: List<AdminStatItem> = emptyList(),
    val overviewLoading: Boolean = false,
    val overviewError: String? = null,
    val reviewStats: AdminReviewStats = AdminReviewStats(),
    val reviewStatus: String = "pending",
    val reviewItems: List<AdminReviewItem> = emptyList(),
    val reviewAlbums: List<AdminReviewAlbumOption> = emptyList(),
    val reviewAlbumId: String = "",
    val reviewKeyword: String = "",
    val reviewDateFrom: String = "",
    val reviewDateTo: String = "",
    val reviewTotal: Int = 0,
    val reviewPage: Int = 1,
    val reviewLoading: Boolean = false,
    val reviewError: String? = null,
    val reviewBusy: String = "",
    val selected: Set<String> = emptySet(),
    val users: List<AdminUserItem> = emptyList(),
    val usersTotal: Int = 0,
    val usersPage: Int = 1,
    val usersKeyword: String = "",
    val usersLoading: Boolean = false,
    val usersError: String? = null,
    val codes: List<AdminInviteCodeItem> = emptyList(),
    val codesTotal: Int = 0,
    val codesPage: Int = 1,
    val codesLoading: Boolean = false,
    val codesError: String? = null,
    val logs: List<AdminLogItem> = emptyList(),
    val logsTotal: Int = 0,
    val logsPage: Int = 1,
    val logsKeyword: String = "",
    val logsDateFrom: String = "",
    val logsDateTo: String = "",
    val logsLoading: Boolean = false,
    val logsError: String? = null,
    val bindings: List<AlbumBindingItem> = emptyList(),
    val bindingsLoading: Boolean = false,
    val bindingsError: String? = null,
    val bindingKeyword: String = "",
    val binding: AlbumBindingDetail? = null,
    val bindingLoading: Boolean = false,
    val bindingSaving: Boolean = false,
    val bindingError: String? = null,
    val bindingMessage: String? = null,
    val imagesVisible: Boolean = false,
    val images: List<AlbumImageItem> = emptyList(),
    val imagesTotal: Int = 0,
    val imagesPage: Int = 1,
    val imagesLoading: Boolean = false,
    val imagesError: String? = null,
    val imageBusy: String = "",
    val imageMessage: String? = null,
    val duplicateStatus: String = "pending",
    val duplicateItems: List<AdminDuplicateItem> = emptyList(),
    val duplicateTotal: Int = 0,
    val duplicatePage: Int = 1,
    val duplicateLoading: Boolean = false,
    val duplicateError: String? = null,
    val duplicateBusy: String = "",
    val intermediate: List<AdminIntermediateItem> = emptyList(),
    val intermediateTotal: Int = 0,
    val intermediatePage: Int = 1,
    val intermediateStatus: String = "",
    val intermediateLoading: Boolean = false,
    val intermediateError: String? = null,
    val intermediateBusy: Boolean = false,
    val intermediateSettings: AdminIntermediateSettings? = null,
    val intermediateSettingsSaving: Boolean = false,
    val intermediateSupplementing: Boolean = false,
    val intermediateMessage: String? = null,
    val intermediatePlan: AdminIntermediatePlan? = null,
    val intermediatePlanLoading: Boolean = false,
    val intermediatePlanBusy: Boolean = false,
    val intermediatePlanDay: String = "",
    val intermediatePlanPool: List<AdminIntermediateItem> = emptyList(),
    val intermediatePlanPoolTotal: Int = 0,
    val intermediatePlanSwapTarget: AdminIntermediateItem? = null,
)

class AdminViewModel(
    private val repository: QuickSaveRepository,
) : ViewModel() {
    private val _state = MutableStateFlow(AdminUiState())
    val state: StateFlow<AdminUiState> = _state.asStateFlow()

    fun loadOverview() {
        if (_state.value.overviewLoading) return
        _state.update { it.copy(overviewLoading = true, overviewError = null) }
        viewModelScope.launch {
            runCatching { repository.adminStats() }
                .onSuccess { stats ->
                    _state.update { it.copy(overview = stats, overviewLoading = false) }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(overviewLoading = false, overviewError = error.userMessage())
                    }
                }
        }
    }

    fun loadReviews(reset: Boolean = true) {
        val current = _state.value
        if (current.reviewLoading) return
        val page = if (reset) 1 else current.reviewPage + 1
        _state.update { it.copy(reviewLoading = true, reviewError = null) }
        viewModelScope.launch {
            val statsResult = runCatching { repository.adminReviewStats() }
            val pageResult = runCatching {
                repository.adminReviews(
                    status = current.reviewStatus,
                    page = page,
                    albumId = current.reviewAlbumId,
                    keyword = current.reviewKeyword,
                    dateFrom = current.reviewDateFrom,
                    dateTo = current.reviewDateTo,
                )
            }
            val data = pageResult.getOrNull()
            _state.update { state ->
                state.copy(
                    reviewStats = statsResult.getOrNull() ?: state.reviewStats,
                    reviewItems = if (reset) {
                        data?.items ?: state.reviewItems
                    } else {
                        state.reviewItems + (data?.items ?: emptyList())
                    },
                    reviewAlbums = data?.albums ?: state.reviewAlbums,
                    reviewTotal = data?.total ?: state.reviewTotal,
                    reviewPage = page,
                    reviewLoading = false,
                    reviewError = pageResult.exceptionOrNull()?.userMessage(),
                )
            }
        }
    }

    fun setReviewStatus(status: String) {
        if (status == _state.value.reviewStatus) return
        _state.update { it.copy(reviewStatus = status, selected = emptySet()) }
        loadReviews(reset = true)
    }

    fun setReviewFilters(albumId: String, keyword: String, dateFrom: String, dateTo: String) {
        _state.update {
            it.copy(
                reviewAlbumId = albumId,
                reviewKeyword = keyword,
                reviewDateFrom = dateFrom,
                reviewDateTo = dateTo,
                selected = emptySet(),
            )
        }
        loadReviews(reset = true)
    }

    fun toggleSelect(key: String) {
        _state.update { state ->
            val next = if (state.selected.contains(key)) {
                state.selected - key
            } else {
                state.selected + key
            }
            state.copy(selected = next)
        }
    }

    fun selectAllVisible() {
        _state.update { state ->
            state.copy(selected = state.reviewItems.map { it.key }.toSet())
        }
    }

    fun clearSelection() {
        _state.update { it.copy(selected = emptySet()) }
    }

    fun reviewOne(item: AdminReviewItem, action: String) {
        if (_state.value.reviewBusy.isNotBlank()) return
        _state.update { it.copy(reviewBusy = item.key) }
        viewModelScope.launch {
            runCatching { repository.adminReview(item.albumId, item.imageId, action) }
                .onSuccess {
                    AdminAppAnalytics.track(
                        "review_publish",
                        mapOf("action" to action, "album_id" to item.albumId),
                    )
                    _state.update { it.copy(reviewBusy = "") }
                    loadReviews(reset = true)
                }
                .onFailure { error ->
                    _state.update { it.copy(reviewBusy = item.key, reviewError = error.userMessage()) }
                    _state.update { it.copy(reviewBusy = "") }
                }
        }
    }

    fun batchReview(action: String) {
        val current = _state.value
        if (current.reviewBusy.isNotBlank() || current.selected.isEmpty()) return
        val keys = current.selected
        val items = current.reviewItems
            .filter { keys.contains(it.key) }
            .map { AdminReviewKey(albumId = it.albumId, imageId = it.imageId) }
        if (items.isEmpty()) return
        _state.update { it.copy(reviewBusy = "batch") }
        viewModelScope.launch {
            runCatching { repository.adminReviewBatch(items, action) }
                .onSuccess {
                    AdminAppAnalytics.track(
                        "review_publish",
                        mapOf("action" to action, "batch" to items.size),
                    )
                    _state.update { it.copy(reviewBusy = "", selected = emptySet()) }
                    loadReviews(reset = true)
                }
                .onFailure { error ->
                    _state.update { it.copy(reviewBusy = "", reviewError = error.userMessage()) }
                }
        }
    }

    fun loadDuplicates(reset: Boolean = true) {
        val current = _state.value
        if (current.duplicateLoading) return
        if (!reset && current.duplicateItems.size >= current.duplicateTotal) return
        val page = if (reset) 1 else current.duplicatePage + 1
        _state.update { it.copy(duplicateLoading = true, duplicateError = null) }
        viewModelScope.launch {
            runCatching {
                repository.adminDuplicateUploads(status = current.duplicateStatus, page = page)
            }
                .onSuccess { data ->
                    _state.update { state ->
                        state.copy(
                            duplicateItems = if (reset) {
                                data.items
                            } else {
                                state.duplicateItems + data.items
                            },
                            duplicateTotal = data.total,
                            duplicatePage = page,
                            duplicateLoading = false,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(duplicateLoading = false, duplicateError = error.userMessage())
                    }
                }
        }
    }

    fun setDuplicateStatus(status: String) {
        if (status == _state.value.duplicateStatus) return
        _state.update { it.copy(duplicateStatus = status, duplicatePage = 1) }
        loadDuplicates(reset = true)
    }

    fun decideDuplicate(item: AdminDuplicateItem, action: String) {
        if (_state.value.duplicateBusy.isNotBlank()) return
        _state.update { it.copy(duplicateBusy = item.id) }
        viewModelScope.launch {
            runCatching { repository.adminDuplicateDecision(item.id, action) }
                .onSuccess {
                    _state.update { state ->
                        state.copy(
                            duplicateBusy = "",
                            duplicateItems = state.duplicateItems.filterNot { row -> row.id == item.id },
                            duplicateTotal = (state.duplicateTotal - 1).coerceAtLeast(0),
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(duplicateBusy = "", duplicateError = error.userMessage())
                    }
                }
        }
    }

    fun loadUsers(reset: Boolean = true) {
        val current = _state.value
        if (current.usersLoading) return
        val page = if (reset) 1 else current.usersPage + 1
        _state.update { it.copy(usersLoading = true, usersError = null) }
        viewModelScope.launch {
            runCatching { repository.adminUsers(page = page, keyword = current.usersKeyword) }
                .onSuccess { data ->
                    _state.update { state ->
                        state.copy(
                            users = if (reset) data.items else state.users + data.items,
                            usersTotal = data.total,
                            usersPage = page,
                            usersLoading = false,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update { it.copy(usersLoading = false, usersError = error.userMessage()) }
                }
        }
    }

    fun setUsersKeyword(keyword: String) {
        _state.update { it.copy(usersKeyword = keyword) }
    }

    fun loadCodes(reset: Boolean = true) {
        val current = _state.value
        if (current.codesLoading) return
        val page = if (reset) 1 else current.codesPage + 1
        _state.update { it.copy(codesLoading = true, codesError = null) }
        viewModelScope.launch {
            runCatching { repository.adminInviteCodes(page = page) }
                .onSuccess { data ->
                    _state.update { state ->
                        state.copy(
                            codes = if (reset) data.items else state.codes + data.items,
                            codesTotal = data.total,
                            codesPage = page,
                            codesLoading = false,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update { it.copy(codesLoading = false, codesError = error.userMessage()) }
                }
        }
    }

    fun loadLogs(reset: Boolean = true) {
        val current = _state.value
        if (current.logsLoading) return
        val page = if (reset) 1 else current.logsPage + 1
        _state.update { it.copy(logsLoading = true, logsError = null) }
        viewModelScope.launch {
            runCatching {
                repository.adminLogs(
                    page = page,
                    keyword = current.logsKeyword,
                    dateFrom = current.logsDateFrom,
                    dateTo = current.logsDateTo,
                )
            }
                .onSuccess { data ->
                    _state.update { state ->
                        state.copy(
                            logs = if (reset) data.items else state.logs + data.items,
                            logsTotal = data.total,
                            logsPage = page,
                            logsLoading = false,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update { it.copy(logsLoading = false, logsError = error.userMessage()) }
                }
        }
    }

    fun setLogsKeyword(keyword: String) {
        _state.update { it.copy(logsKeyword = keyword) }
    }

    fun setLogsDates(from: String, to: String) {
        _state.update { it.copy(logsDateFrom = from, logsDateTo = to) }
    }

    fun loadBindings(keyword: String = _state.value.bindingKeyword) {
        if (_state.value.bindingsLoading) return
        _state.update { it.copy(bindingKeyword = keyword, bindingsLoading = true, bindingsError = null) }
        viewModelScope.launch {
            runCatching { repository.albumBindings(keyword) }
                .onSuccess { items ->
                    _state.update { it.copy(bindings = items, bindingsLoading = false) }
                }
                .onFailure { error ->
                    _state.update { it.copy(bindingsLoading = false, bindingsError = error.userMessage()) }
                }
        }
    }

    fun openBinding(bindingId: Long) {
        _state.update { it.copy(bindingLoading = true, bindingError = null, bindingMessage = null) }
        viewModelScope.launch {
            runCatching { repository.albumBinding(bindingId) }
                .onSuccess { detail ->
                    _state.update { it.copy(binding = detail, bindingLoading = false) }
                }
                .onFailure { error ->
                    _state.update { it.copy(bindingLoading = false, bindingError = error.userMessage()) }
                }
        }
    }

    fun closeBinding() {
        _state.update {
            it.copy(
                binding = null,
                bindingError = null,
                bindingMessage = null,
                imagesVisible = false,
                images = emptyList(),
                imagesTotal = 0,
                imagesPage = 1,
                imageMessage = null,
            )
        }
    }

    fun openImages() {
        _state.update { it.copy(imagesVisible = true, imageMessage = null) }
        loadImages(reset = true)
    }

    fun closeImages() {
        _state.update { it.copy(imagesVisible = false, imageMessage = null) }
    }

    fun loadImages(reset: Boolean = true) {
        val current = _state.value
        val detail = current.binding ?: return
        if (current.imagesLoading) return
        val page = if (reset) 1 else current.imagesPage + 1
        _state.update { it.copy(imagesLoading = true, imagesError = null) }
        viewModelScope.launch {
            runCatching { repository.albumImages(detail.id, page) }
                .onSuccess { data ->
                    _state.update { state ->
                        state.copy(
                            images = if (reset) data.items else state.images + data.items,
                            imagesTotal = data.total,
                            imagesPage = page,
                            imagesLoading = false,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update { it.copy(imagesLoading = false, imagesError = error.userMessage()) }
                }
        }
    }

    fun saveImageNote(imageId: String, text: String) {
        val detail = _state.value.binding ?: return
        if (_state.value.imageBusy.isNotBlank()) return
        _state.update { it.copy(imageBusy = imageId, imagesError = null) }
        viewModelScope.launch {
            runCatching { repository.mergeAlbumNote(detail.id, imageId, text) }
                .onSuccess {
                    _state.update { it.copy(imageBusy = "", imageMessage = "手记已保存") }
                    loadImages(reset = true)
                }
                .onFailure { error ->
                    _state.update { it.copy(imageBusy = "", imagesError = error.userMessage()) }
                }
        }
    }

    fun deleteImage(imageId: String) {
        val detail = _state.value.binding ?: return
        if (_state.value.imageBusy.isNotBlank()) return
        _state.update { it.copy(imageBusy = imageId, imagesError = null) }
        viewModelScope.launch {
            runCatching { repository.deleteAlbumImage(detail.id, imageId) }
                .onSuccess {
                    _state.update { it.copy(imageBusy = "", imageMessage = "图片已删除") }
                    loadImages(reset = true)
                }
                .onFailure { error ->
                    _state.update { it.copy(imageBusy = "", imagesError = error.userMessage()) }
                }
        }
    }

    fun saveBinding(body: AlbumBindingUpdateRequest) {
        val detail = _state.value.binding ?: return
        if (_state.value.bindingSaving) return
        _state.update { it.copy(bindingSaving = true, bindingError = null, bindingMessage = null) }
        viewModelScope.launch {
            runCatching { repository.updateAlbumBinding(detail.id, body) }
                .onSuccess { updated ->
                    AdminAppAnalytics.track(
                        "binding_update",
                        mapOf("binding_id" to detail.id, "album_name" to updated.albumName),
                    )
                    _state.update {
                        it.copy(binding = updated, bindingSaving = false, bindingMessage = "绑定设置已保存")
                    }
                    loadBindings()
                }
                .onFailure { error ->
                    _state.update { it.copy(bindingSaving = false, bindingError = error.userMessage()) }
                }
        }
    }

    fun saveAlbumSettings(body: AlbumSettingsUpdateRequest) {
        val detail = _state.value.binding ?: return
        if (_state.value.bindingSaving) return
        _state.update { it.copy(bindingSaving = true, bindingError = null, bindingMessage = null) }
        viewModelScope.launch {
            runCatching { repository.updateAlbumSettings(detail.id, body) }
                .onSuccess { updated ->
                    _state.update {
                        it.copy(binding = updated, bindingSaving = false, bindingMessage = "相册设置已保存")
                    }
                    loadBindings()
                }
                .onFailure { error ->
                    _state.update { it.copy(bindingSaving = false, bindingError = error.userMessage()) }
                }
        }
    }

    fun loadIntermediate(reset: Boolean = true) {
        val current = _state.value
        if (current.intermediateLoading) return
        if (!reset && current.intermediate.size >= current.intermediateTotal) return
        val page = if (reset) 1 else current.intermediatePage + 1
        _state.update {
            it.copy(intermediateLoading = true, intermediateError = null)
        }
        viewModelScope.launch {
            runCatching {
                repository.adminIntermediate(status = current.intermediateStatus, page = page)
            }
                .onSuccess { data ->
                    _state.update { state ->
                        state.copy(
                            intermediate = if (reset) {
                                data.items
                            } else {
                                state.intermediate + data.items
                            },
                            intermediateTotal = data.total,
                            intermediatePage = page,
                            intermediateLoading = false,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediateLoading = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun setIntermediateStatus(status: String) {
        if (status == _state.value.intermediateStatus) return
        _state.update { it.copy(intermediateStatus = status) }
        loadIntermediate(reset = true)
    }

    fun loadIntermediateSettings() {
        viewModelScope.launch {
            runCatching { repository.adminIntermediateSettings() }
                .onSuccess { settings ->
                    _state.update { it.copy(intermediateSettings = settings) }
                }
                .onFailure { error ->
                    _state.update { it.copy(intermediateError = error.userMessage()) }
                }
        }
    }

    fun supplementIntermediate() {
        if (_state.value.intermediateSupplementing) return
        _state.update {
            it.copy(intermediateSupplementing = true, intermediateError = null, intermediateMessage = null)
        }
        viewModelScope.launch {
            runCatching { repository.supplementAdminIntermediate() }
                .onSuccess { result ->
                    val message = when {
                        result.errors.isNotEmpty() ->
                            "已补入 ${result.published} 张，失败 ${result.failed} 张：${result.errors[0]}"
                        !result.ok && result.error.isNotBlank() -> result.error
                        else -> "已补入 ${result.published} 张，失败 ${result.failed} 张"
                    }
                    _state.update {
                        it.copy(intermediateSupplementing = false, intermediateMessage = message)
                    }
                    loadIntermediate(reset = true)
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediateSupplementing = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun loadIntermediatePlan() {
        if (_state.value.intermediatePlanLoading) return
        _state.update { it.copy(intermediatePlanLoading = true, intermediateError = null) }
        viewModelScope.launch {
            runCatching { repository.adminIntermediatePlan() }
                .onSuccess { plan ->
                    val selectedDay = _state.value.intermediatePlanDay
                        .takeIf { d -> plan.days.any { it.day == d } }
                        ?: plan.days.firstOrNull()?.day
                        ?: ""
                    _state.update {
                        it.copy(
                            intermediatePlan = plan,
                            intermediatePlanLoading = false,
                            intermediatePlanDay = selectedDay,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediatePlanLoading = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun setIntermediatePlanDay(day: String) {
        _state.update { it.copy(intermediatePlanDay = day) }
    }

    fun autoPlanIntermediate() {
        if (_state.value.intermediatePlanBusy) return
        _state.update {
            it.copy(intermediatePlanBusy = true, intermediateError = null, intermediateMessage = null)
        }
        viewModelScope.launch {
            runCatching { repository.adminIntermediatePlanAuto() }
                .onSuccess { result ->
                    _state.update {
                        it.copy(
                            intermediatePlanBusy = false,
                            intermediateMessage = "已规划 ${result.assigned} 张到未来 7 天",
                        )
                    }
                    loadIntermediatePlan()
                    loadIntermediate(reset = true)
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediatePlanBusy = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun openIntermediatePlanSwap(item: AdminIntermediateItem) {
        _state.update {
            it.copy(
                intermediatePlanSwapTarget = item,
                intermediatePlanPool = emptyList(),
                intermediatePlanPoolTotal = 0,
                intermediateError = null,
            )
        }
        viewModelScope.launch {
            runCatching { repository.adminIntermediatePlanPool(page = 1, limit = 40) }
                .onSuccess { page ->
                    _state.update {
                        it.copy(
                            intermediatePlanPool = page.items,
                            intermediatePlanPoolTotal = page.total,
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(
                            intermediatePlanSwapTarget = null,
                            intermediateError = error.userMessage(),
                        )
                    }
                }
        }
    }

    fun closeIntermediatePlanSwap() {
        _state.update {
            it.copy(
                intermediatePlanSwapTarget = null,
                intermediatePlanPool = emptyList(),
                intermediatePlanPoolTotal = 0,
            )
        }
    }

    fun swapIntermediatePlanItem(replacementId: Int) {
        val target = _state.value.intermediatePlanSwapTarget ?: return
        if (_state.value.intermediatePlanBusy) return
        _state.update { it.copy(intermediatePlanBusy = true, intermediateError = null, intermediateMessage = null) }
        viewModelScope.launch {
            runCatching { repository.adminIntermediatePlanSwap(target.id, replacementId) }
                .onSuccess { result ->
                    _state.update {
                        it.copy(
                            intermediatePlanBusy = false,
                            intermediatePlanSwapTarget = null,
                            intermediatePlanPool = emptyList(),
                            intermediateMessage = "已更换到 ${result.day}",
                        )
                    }
                    loadIntermediatePlan()
                    loadIntermediate(reset = true)
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediatePlanBusy = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun unscheduleIntermediatePlanItem(item: AdminIntermediateItem) {
        if (_state.value.intermediatePlanBusy) return
        _state.update { it.copy(intermediatePlanBusy = true, intermediateError = null, intermediateMessage = null) }
        viewModelScope.launch {
            runCatching { repository.adminIntermediatePlanUnschedule(item.id) }
                .onSuccess {
                    _state.update {
                        it.copy(intermediatePlanBusy = false, intermediateMessage = "已移出规划")
                    }
                    loadIntermediatePlan()
                    loadIntermediate(reset = true)
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediatePlanBusy = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun saveIntermediateSettings(publishHour: Int, publishMinute: Int, batchSize: Int, autoPlanEnabled: Int? = null) {
        if (_state.value.intermediateSettingsSaving) return
        _state.update {
            it.copy(intermediateSettingsSaving = true, intermediateError = null, intermediateMessage = null)
        }
        viewModelScope.launch {
            runCatching {
                repository.saveAdminIntermediateSettings(
                    publishHour,
                    publishMinute,
                    batchSize,
                    autoPlanEnabled,
                )
            }
                .onSuccess { settings ->
                    _state.update {
                        it.copy(
                            intermediateSettings = settings,
                            intermediateSettingsSaving = false,
                            intermediateMessage = "中间库抽取设置已保存",
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediateSettingsSaving = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun deleteIntermediate(item: AdminIntermediateItem) {
        if (_state.value.intermediateBusy) return
        _state.update {
            it.copy(intermediateBusy = true, intermediateError = null, intermediateMessage = null)
        }
        viewModelScope.launch {
            runCatching { repository.deleteAdminIntermediate(item.id) }
                .onSuccess {
                    _state.update { state ->
                        state.copy(
                            intermediateBusy = false,
                            intermediateMessage = "已删除",
                            intermediate = state.intermediate.filterNot { row -> row.id == item.id },
                            intermediateTotal = (state.intermediateTotal - 1).coerceAtLeast(0),
                        )
                    }
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediateBusy = false, intermediateError = error.userMessage())
                    }
                }
        }
    }

    fun retryIntermediate(item: AdminIntermediateItem) {
        if (_state.value.intermediateBusy) return
        _state.update {
            it.copy(intermediateBusy = true, intermediateError = null, intermediateMessage = null)
        }
        viewModelScope.launch {
            runCatching { repository.retryAdminIntermediate(listOf(item.id)) }
                .onSuccess {
                    _state.update { it.copy(intermediateBusy = false, intermediateMessage = "已重新加入待补入") }
                    loadIntermediate(reset = true)
                }
                .onFailure { error ->
                    _state.update {
                        it.copy(intermediateBusy = false, intermediateError = error.userMessage())
                    }
                }
        }
    }
}
