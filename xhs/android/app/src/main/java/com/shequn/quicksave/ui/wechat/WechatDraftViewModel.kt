package com.shequn.quicksave.ui.wechat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.WechatAccount
import com.shequn.quicksave.data.WechatDraft
import com.shequn.quicksave.data.WechatDraftArticlePayload
import com.shequn.quicksave.data.WechatDraftBlock
import com.shequn.quicksave.data.WechatDraftImage
import com.shequn.quicksave.data.WechatDraftPayload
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
    val editor: WechatDraftEditorState? = null,
    val picker: WechatImagePickerState? = null,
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

    fun openNewDraft() {
        val current = _state.value
        if (current.selectedAccountId <= 0L) {
            _state.value = current.copy(error = "请先选择公众号")
            return
        }
        val type = current.articleType
        _state.value = current.copy(
            editor = WechatDraftEditorState(
                accountId = current.selectedAccountId,
                accountName = current.selectedAccount?.name.orEmpty(),
                articleType = type,
                articles = if (type == "news") listOf(emptyDraftArticle()) else listOf(emptyDraftArticle()),
            ),
        )
    }

    fun openDraft(draft: WechatDraft) {
        val current = _state.value
        _state.value = current.copy(
            editor = WechatDraftEditorState(
                draftId = draft.id,
                accountId = draft.accountId,
                accountName = current.accounts.firstOrNull { it.id == draft.accountId }?.name.orEmpty(),
                articleType = draft.articleType,
                status = draft.status,
                publishedUrl = draft.publishedUrl,
                wxErrorMessage = draft.wxErrorMessage,
                loading = true,
            ),
        )
        viewModelScope.launch {
            try {
                val detail = repository.wechatDraft(draft.id)
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(
                        draftId = detail.id,
                        accountId = detail.accountId,
                        articleType = detail.articleType,
                        status = detail.status,
                        publishedUrl = detail.publishedUrl,
                        wxErrorMessage = detail.wxErrorMessage,
                        articles = detail.toArticleEdits(),
                        activeIndex = 0,
                        loading = false,
                    ),
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    editor = null,
                    error = error.userMessage(),
                )
            }
        }
    }

    fun closeEditor() {
        _state.value = _state.value.copy(editor = null, picker = null)
    }

    fun editorSelectArticle(index: Int) {
        mutateEditor { editor ->
            if (index in editor.articles.indices) editor.copy(activeIndex = index) else editor
        }
    }

    fun editorSetArticleType(type: String) {
        mutateEditor { editor ->
            val articles = if (type == "news") editor.articles.take(8) else editor.articles.take(1)
            editor.copy(
                articleType = type,
                articles = articles.ifEmpty { listOf(emptyDraftArticle()) },
                activeIndex = 0,
            )
        }
    }

    fun editorAddArticle() {
        mutateEditor { editor ->
            if (editor.articleType != "news" || editor.articles.size >= 8) editor
            else editor.copy(
                articles = editor.articles + emptyDraftArticle(),
                activeIndex = editor.articles.size,
            )
        }
    }

    fun editorRemoveArticle(index: Int) {
        mutateEditor { editor ->
            if (editor.articles.size <= 1 || index !in editor.articles.indices) {
                editor
            } else {
                val articles = editor.articles.toMutableList().also { it.removeAt(index) }
                editor.copy(
                    articles = articles,
                    activeIndex = editor.activeIndex.coerceIn(0, articles.lastIndex),
                )
            }
        }
    }

    fun editorUpdateArticle(transform: (WechatDraftArticleEdit) -> WechatDraftArticleEdit) {
        mutateEditor { editor ->
            val index = editor.activeIndex
            val article = editor.articles.getOrNull(index) ?: return@mutateEditor editor
            val articles = editor.articles.toMutableList().also { it[index] = transform(article) }
            editor.copy(articles = articles)
        }
    }

    fun editorAddBlock(type: String) {
        editorUpdateArticle { article ->
            article.copy(blocks = article.blocks + newDraftBlock(type))
        }
    }

    fun editorUpdateBlock(index: Int, transform: (WechatDraftBlock) -> WechatDraftBlock) {
        editorUpdateArticle { article ->
            val block = article.blocks.getOrNull(index) ?: return@editorUpdateArticle article
            val blocks = article.blocks.toMutableList().also { it[index] = transform(block) }
            article.copy(blocks = blocks)
        }
    }

    fun editorRemoveBlock(index: Int) {
        editorUpdateArticle { article ->
            if (index !in article.blocks.indices) article
            else article.copy(blocks = article.blocks.filterIndexed { position, _ -> position != index })
        }
    }

    fun editorMoveBlock(index: Int, offset: Int) {
        editorUpdateArticle { article ->
            val target = index + offset
            if (index !in article.blocks.indices || target !in article.blocks.indices) {
                article
            } else {
                val blocks = article.blocks.toMutableList()
                val item = blocks.removeAt(index)
                blocks.add(target, item)
                article.copy(blocks = blocks)
            }
        }
    }

    fun editorRemoveNewspicImage(index: Int) {
        editorUpdateArticle { article ->
            if (index !in article.imageMediaIds.indices) {
                article
            } else {
                article.copy(
                    imageMediaIds = article.imageMediaIds.filterIndexed { position, _ -> position != index },
                    imageUrls = article.imageUrls.filterIndexed { position, _ -> position != index },
                )
            }
        }
    }

    fun editorMoveNewspicImage(index: Int, offset: Int) {
        editorUpdateArticle { article ->
            val target = index + offset
            if (index !in article.imageMediaIds.indices || target !in article.imageMediaIds.indices) {
                article
            } else {
                val media = article.imageMediaIds.toMutableList()
                val urls = article.imageUrls.toMutableList()
                val mediaItem = media.removeAt(index)
                media.add(target, mediaItem)
                if (index in urls.indices && target in urls.indices) {
                    val urlItem = urls.removeAt(index)
                    urls.add(target, urlItem)
                }
                article.copy(imageMediaIds = media, imageUrls = urls)
            }
        }
    }

    fun openImagePicker(target: DraftPickTarget, blockIndex: Int = -1) {
        val editor = _state.value.editor ?: return
        if (editor.accountId <= 0L) return
        _state.value = _state.value.copy(
            picker = WechatImagePickerState(
                visible = true,
                target = target,
                blockIndex = blockIndex,
                loading = true,
            ),
        )
        loadPickerItems()
    }

    fun closeImagePicker() {
        _state.value = _state.value.copy(picker = null)
    }

    fun selectPickerSource(source: String) {
        val picker = _state.value.picker ?: return
        if (picker.source == source) return
        _state.value = _state.value.copy(
            picker = picker.copy(
                source = source,
                items = emptyList(),
                selectedKeys = emptySet(),
                albumId = "",
                loading = true,
                error = null,
            ),
        )
        loadPickerItems()
    }

    fun selectPickerAlbum(albumId: String) {
        val picker = _state.value.picker ?: return
        _state.value = _state.value.copy(
            picker = picker.copy(albumId = albumId, items = emptyList(), loading = true, error = null),
        )
        loadPickerItems()
    }

    fun setPickerKeyword(keyword: String) {
        val picker = _state.value.picker ?: return
        _state.value = _state.value.copy(picker = picker.copy(keyword = keyword))
    }

    fun searchPicker() {
        val picker = _state.value.picker ?: return
        _state.value = _state.value.copy(picker = picker.copy(loading = true, error = null))
        loadPickerItems()
    }

    fun togglePickerItem(key: String) {
        val picker = _state.value.picker ?: return
        val selected = when {
            !picker.multiple -> setOf(key)
            key in picker.selectedKeys -> picker.selectedKeys - key
            else -> picker.selectedKeys + key
        }
        _state.value = _state.value.copy(picker = picker.copy(selectedKeys = selected))
    }

    fun confirmPicks() {
        val picker = _state.value.picker ?: return
        val editor = _state.value.editor ?: return
        val picks = picker.selected
        if (picks.isEmpty()) {
            _state.value = _state.value.copy(picker = picker.copy(error = "请先选择图片"))
            return
        }
        val usage = when (picker.target) {
            DraftPickTarget.COVER -> "cover"
            DraftPickTarget.NEWSPIC -> "newspic"
            DraftPickTarget.BLOCK -> "content"
        }
        _state.value = _state.value.copy(picker = picker.copy(loading = true, error = null))
        viewModelScope.launch {
            try {
                val images = picks.mapNotNull { resolvePick(editor.accountId, it, usage) }
                if (images.isEmpty()) {
                    _state.value = _state.value.copy(
                        picker = _state.value.picker?.copy(loading = false, error = "图片处理失败，请重试"),
                    )
                    return@launch
                }
                applyPickedImages(picker, images)
                _state.value = _state.value.copy(picker = null)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    picker = _state.value.picker?.copy(loading = false, error = error.userMessage()),
                )
            }
        }
    }

    fun saveEditor(submit: Boolean = false) {
        val editor = _state.value.editor ?: return
        if (editor.saving || editor.submitting) return
        val problem = validateEditor(editor, submit)
        if (problem != null) {
            _state.value = _state.value.copy(error = problem)
            return
        }
        mutateEditor { it.copy(saving = !submit, submitting = submit) }
        viewModelScope.launch {
            try {
                val saved = repository.saveWechatDraft(
                    draftId = editor.draftId,
                    payload = WechatDraftPayload(
                        accountId = editor.accountId,
                        articleType = editor.articleType,
                        articles = editor.articles.map { it.toPayload() },
                        submit = submit,
                    ),
                )
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(
                        draftId = saved.id,
                        status = saved.status,
                        publishedUrl = saved.publishedUrl,
                        wxErrorMessage = saved.wxErrorMessage,
                        articles = saved.toArticleEdits().mapIndexed { index, item ->
                            val previous = editor.articles.getOrNull(index)
                            if (previous != null && previous.thumbMediaId == item.thumbMediaId) {
                                item.copy(coverUrl = previous.coverUrl)
                            } else {
                                item
                            }
                        },
                        activeIndex = 0,
                        saving = false,
                        submitting = false,
                    ),
                    notice = if (submit) "已提交到公众号草稿箱" else "草稿已保存",
                )
                loadDrafts()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(saving = false, submitting = false),
                    error = error.userMessage(),
                )
            }
        }
    }

    fun publishEditor() {
        val editor = _state.value.editor ?: return
        if (editor.draftId <= 0L) {
            _state.value = _state.value.copy(error = "请先保存并提交到微信草稿箱")
            return
        }
        if (editor.publishing) return
        mutateEditor { it.copy(publishing = true) }
        viewModelScope.launch {
            try {
                repository.publishWechatDraft(editor.draftId)
                val detail = repository.wechatDraft(editor.draftId)
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(
                        status = detail.status,
                        publishedUrl = detail.publishedUrl,
                        wxErrorMessage = detail.wxErrorMessage,
                        articles = detail.toArticleEdits(),
                        publishing = false,
                    ),
                    notice = "已提交发布，请稍后在公众号后台查看",
                )
                loadDrafts()
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(publishing = false),
                    error = error.userMessage(),
                )
            }
        }
    }

    fun openEditorPreview() {
        mutateEditor { it.copy(previewOpen = true) }
    }

    fun closeEditorPreview() {
        mutateEditor { it.copy(previewOpen = false) }
    }

    fun setPreviewOpenid(value: String) {
        mutateEditor { it.copy(previewOpenid = value) }
    }

    fun sendEditorPreview() {
        val editor = _state.value.editor ?: return
        if (editor.draftId <= 0L) {
            _state.value = _state.value.copy(error = "请先保存草稿，再发送微信预览")
            return
        }
        if (editor.previewOpenid.isBlank()) {
            _state.value = _state.value.copy(error = "请填写接收预览的 OpenID")
            return
        }
        mutateEditor { it.copy(previewSending = true) }
        viewModelScope.launch {
            try {
                repository.previewWechatDraft(editor.draftId, editor.previewOpenid)
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(previewSending = false),
                    notice = "已发送微信预览",
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    editor = _state.value.editor?.copy(previewSending = false),
                    error = error.userMessage(),
                )
            }
        }
    }

    private fun mutateEditor(transform: (WechatDraftEditorState) -> WechatDraftEditorState) {
        val current = _state.value
        val editor = current.editor ?: return
        _state.value = current.copy(editor = transform(editor))
    }

    private fun loadPickerItems() {
        val picker = _state.value.picker ?: return
        val editor = _state.value.editor ?: return
        viewModelScope.launch {
            try {
                var albums = picker.albums
                val items = when (picker.source) {
                    "platform" -> repository.wechatPlatformImages("", picker.keyword).map {
                        WechatPickImage(
                            key = "p-${it.id}",
                            url = it.url,
                            thumb = it.url,
                            assetId = it.id,
                            label = it.noteTitle.ifBlank { it.filename },
                        )
                    }
                    "stb" -> {
                        if (albums.isEmpty()) {
                            albums = repository.wechatStbAlbums().map { it.id to it.name.ifBlank { "未命名相册" } }
                        }
                        repository.wechatStbImages(picker.albumId).map {
                            WechatPickImage(
                                key = "s-${it.id}",
                                url = it.url,
                                thumb = it.thumb.ifBlank { it.url },
                                rawUrl = it.rawUrl.ifBlank { it.url },
                                label = it.filename,
                            )
                        }
                    }
                    else -> repository.wechatMaterials(editor.accountId).map {
                        WechatPickImage(
                            key = "m-${it.id}",
                            url = it.wxUrl,
                            thumb = it.wxUrl,
                            mediaId = it.mediaId,
                            label = it.filename,
                        )
                    }
                }
                _state.value = _state.value.copy(
                    picker = _state.value.picker?.copy(
                        items = items,
                        albums = albums,
                        loading = false,
                        error = null,
                    ),
                )
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    picker = _state.value.picker?.copy(loading = false, error = error.userMessage()),
                )
            }
        }
    }

    private suspend fun resolvePick(
        accountId: Long,
        pick: WechatPickImage,
        usage: String,
    ): WechatDraftImage? {
        if (pick.mediaId.isNotBlank()) {
            return WechatDraftImage(mediaId = pick.mediaId, url = pick.url)
        }
        if (pick.assetId > 0L) {
            val material = repository.wechatMaterialFromAsset(accountId, pick.assetId, usage)
            return WechatDraftImage(
                mediaId = material.mediaId,
                url = material.wxUrl.ifBlank { pick.url },
            )
        }
        val source = pick.rawUrl.ifBlank { pick.url }
        if (source.isBlank()) return null
        val material = repository.wechatMaterialFromUrl(accountId, source, usage, pick.label)
        return WechatDraftImage(
            mediaId = material.mediaId,
            url = material.wxUrl.ifBlank { pick.url },
        )
    }

    private fun applyPickedImages(picker: WechatImagePickerState, images: List<WechatDraftImage>) {
        editorUpdateArticle { article ->
            when (picker.target) {
                DraftPickTarget.COVER -> article.copy(
                    thumbMediaId = images.first().mediaId,
                    coverUrl = images.first().url,
                )
                DraftPickTarget.NEWSPIC -> article.copy(
                    imageMediaIds = article.imageMediaIds + images.map { it.mediaId },
                    imageUrls = article.imageUrls + images.map { it.url },
                )
                DraftPickTarget.BLOCK -> {
                    val blocks = article.blocks.toMutableList()
                    val block = blocks.getOrNull(picker.blockIndex)
                    if (block != null && block.type in setOf("image", "concatenated", "sliding", "grid", "big_multi")) {
                        blocks[picker.blockIndex] = block.copy(images = block.images + images)
                    } else {
                        images.forEach { image ->
                            blocks += WechatDraftBlock(
                                id = newDraftBlock("image").id,
                                type = "image",
                                images = listOf(image),
                            )
                        }
                    }
                    article.copy(blocks = blocks)
                }
            }
        }
    }

    private fun validateEditor(editor: WechatDraftEditorState, submit: Boolean): String? {
        val article = editor.articles.firstOrNull() ?: return "请先添加内容"
        if (article.title.isBlank()) return "请填写标题"
        if (editor.articleType == "news") {
            if (submit && article.thumbMediaId.isBlank()) return "图文消息需要先选择封面"
            val html = article.blocksToContent()
            if (submit && html.isBlank()) return "正文不能为空"
        } else {
            if (article.imageMediaIds.isEmpty()) return "请至少选择一张图片"
            if (article.imageMediaIds.size != article.imageUrls.size) return "图片素材与地址数量不一致，请重新选择图片"
        }
        return null
    }

    fun consumeNotice() {
        _state.value = _state.value.copy(notice = null)
    }

    fun consumeError() {
        _state.value = _state.value.copy(error = null)
    }
}

private fun WechatDraft.toArticleEdits(): List<WechatDraftArticleEdit> =
    articles.map { article ->
        WechatDraftArticleEdit(
            title = article.title,
            author = article.author,
            digest = article.digest,
            contentSourceUrl = article.contentSourceUrl,
            thumbMediaId = article.thumbMediaId,
            needOpenComment = article.needOpenComment,
            onlyFansCanComment = article.onlyFansCanComment,
            imageMediaIds = article.imageMediaIds,
            imageUrls = article.imageUrls,
            blocks = article.blocks.ifEmpty { htmlToBlocks(article.contentHtml) },
            fallbackHtml = article.contentHtml,
        )
    }.ifEmpty { listOf(emptyDraftArticle()) }

private fun WechatDraftArticleEdit.blocksToContent(): String =
    blocksToHtml(blocks).ifBlank { fallbackHtml }

private fun WechatDraftArticleEdit.toPayload(): WechatDraftArticlePayload =
    WechatDraftArticlePayload(
        title = title.trim(),
        author = author.trim(),
        digest = digest.trim(),
        contentHtml = blocksToContent(),
        thumbMediaId = thumbMediaId,
        contentSourceUrl = contentSourceUrl.trim(),
        needOpenComment = needOpenComment,
        onlyFansCanComment = onlyFansCanComment,
        imageMediaIds = imageMediaIds,
        imageUrls = imageUrls,
        blocks = blocks,
    )
