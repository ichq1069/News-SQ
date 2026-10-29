package com.shequn.quicksave.ui.wechat

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.WechatDraft
import com.shequn.quicksave.data.WechatDraftBlock
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.ui.containerFactory
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary
import com.shequn.quicksave.ui.theme.Warning

@Composable
fun WechatDraftRoute(container: AppContainer, onBack: () -> Unit) {
    val viewModel: WechatDraftViewModel = viewModel(
        factory = containerFactory<WechatDraftViewModel>(container) {
            WechatDraftViewModel(it.repository)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    WechatDraftScreen(
        state = state,
        onBack = onBack,
        onSelectAccount = viewModel::selectAccount,
        onSetArticleType = viewModel::setArticleType,
        onToggleNote = viewModel::toggleNote,
        onLoadMore = { viewModel.loadNotes(reset = false) },
        onGenerate = viewModel::generateDraft,
        onSubmit = viewModel::submitDraft,
        onDelete = viewModel::deleteDraft,
        onRetry = {
            viewModel.loadAccounts()
            viewModel.loadNotes(reset = true)
            viewModel.loadDrafts()
        },
        onConsumeNotice = viewModel::consumeNotice,
        onConsumeError = viewModel::consumeError,
        onOpenNewDraft = viewModel::openNewDraft,
        onOpenDraft = viewModel::openDraft,
        onCloseEditor = viewModel::closeEditor,
        onEditorSelectArticle = viewModel::editorSelectArticle,
        onEditorSetArticleType = viewModel::editorSetArticleType,
        onEditorAddArticle = viewModel::editorAddArticle,
        onEditorRemoveArticle = viewModel::editorRemoveArticle,
        onEditorUpdateArticle = viewModel::editorUpdateArticle,
        onEditorAddBlock = viewModel::editorAddBlock,
        onEditorUpdateBlock = viewModel::editorUpdateBlock,
        onEditorRemoveBlock = viewModel::editorRemoveBlock,
        onEditorMoveBlock = viewModel::editorMoveBlock,
        onEditorRemoveNewspicImage = viewModel::editorRemoveNewspicImage,
        onEditorMoveNewspicImage = viewModel::editorMoveNewspicImage,
        onSaveEditor = { viewModel.saveEditor() },
        onSubmitEditor = { viewModel.saveEditor(submit = true) },
        onPublishEditor = viewModel::publishEditor,
        onOpenPreview = viewModel::openEditorPreview,
        onClosePreview = viewModel::closeEditorPreview,
        onPreviewOpenidChange = viewModel::setPreviewOpenid,
        onSendPreview = viewModel::sendEditorPreview,
        onOpenImagePicker = viewModel::openImagePicker,
        onClosePicker = viewModel::closeImagePicker,
        onPickerSource = viewModel::selectPickerSource,
        onPickerAlbum = viewModel::selectPickerAlbum,
        onPickerKeyword = viewModel::setPickerKeyword,
        onPickerSearch = viewModel::searchPicker,
        onPickerToggle = viewModel::togglePickerItem,
        onPickerConfirm = viewModel::confirmPicks,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun WechatDraftScreen(
    state: WechatDraftUiState,
    onBack: () -> Unit,
    onSelectAccount: (Long) -> Unit,
    onSetArticleType: (String) -> Unit,
    onToggleNote: (Long) -> Unit,
    onLoadMore: () -> Unit,
    onGenerate: () -> Unit,
    onSubmit: (WechatDraft) -> Unit,
    onDelete: (WechatDraft) -> Unit,
    onRetry: () -> Unit,
    onConsumeNotice: () -> Unit,
    onConsumeError: () -> Unit,
    onOpenNewDraft: () -> Unit,
    onOpenDraft: (WechatDraft) -> Unit,
    onCloseEditor: () -> Unit,
    onEditorSelectArticle: (Int) -> Unit,
    onEditorSetArticleType: (String) -> Unit,
    onEditorAddArticle: () -> Unit,
    onEditorRemoveArticle: (Int) -> Unit,
    onEditorUpdateArticle: ((WechatDraftArticleEdit) -> WechatDraftArticleEdit) -> Unit,
    onEditorAddBlock: (String) -> Unit,
    onEditorUpdateBlock: (Int, (WechatDraftBlock) -> WechatDraftBlock) -> Unit,
    onEditorRemoveBlock: (Int) -> Unit,
    onEditorMoveBlock: (Int, Int) -> Unit,
    onEditorRemoveNewspicImage: (Int) -> Unit,
    onEditorMoveNewspicImage: (Int, Int) -> Unit,
    onSaveEditor: () -> Unit,
    onSubmitEditor: () -> Unit,
    onPublishEditor: () -> Unit,
    onOpenPreview: () -> Unit,
    onClosePreview: () -> Unit,
    onPreviewOpenidChange: (String) -> Unit,
    onSendPreview: () -> Unit,
    onOpenImagePicker: (DraftPickTarget, Int) -> Unit,
    onClosePicker: () -> Unit,
    onPickerSource: (String) -> Unit,
    onPickerAlbum: (String) -> Unit,
    onPickerKeyword: (String) -> Unit,
    onPickerSearch: () -> Unit,
    onPickerToggle: (String) -> Unit,
    onPickerConfirm: () -> Unit,
) {
    val context = LocalContext.current
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var submitTarget by remember { mutableStateOf<WechatDraft?>(null) }
    var deleteTarget by remember { mutableStateOf<WechatDraft?>(null) }

    LaunchedEffect(state.notice) {
        state.notice?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            onConsumeNotice()
        }
    }
    LaunchedEffect(state.error) {
        state.error?.let {
            Toast.makeText(context, it, Toast.LENGTH_LONG).show()
            onConsumeError()
        }
    }

    val editor = state.editor
    if (editor != null) {
        AppBackground {
            WechatDraftEditorScreen(
                editor = editor,
                onClose = onCloseEditor,
                onSelectArticle = onEditorSelectArticle,
                onSetArticleType = onEditorSetArticleType,
                onAddArticle = onEditorAddArticle,
                onRemoveArticle = onEditorRemoveArticle,
                onUpdateArticle = onEditorUpdateArticle,
                onAddBlock = onEditorAddBlock,
                onUpdateBlock = onEditorUpdateBlock,
                onRemoveBlock = onEditorRemoveBlock,
                onMoveBlock = onEditorMoveBlock,
                onRemoveNewspicImage = onEditorRemoveNewspicImage,
                onMoveNewspicImage = onEditorMoveNewspicImage,
                onSave = onSaveEditor,
                onSubmit = onSubmitEditor,
                onPublish = onPublishEditor,
                onPreview = onOpenPreview,
                onPickCover = { onOpenImagePicker(DraftPickTarget.COVER, -1) },
                onAddImages = { onOpenImagePicker(DraftPickTarget.NEWSPIC, -1) },
                onAddBlockImage = { index -> onOpenImagePicker(DraftPickTarget.BLOCK, index) },
            )
        }
        if (editor.previewOpen) {
            WechatDraftPreviewDialog(
                editor = editor,
                onDismiss = onClosePreview,
                onOpenidChange = onPreviewOpenidChange,
                onSend = onSendPreview,
            )
        }
        state.picker?.let { picker ->
            WechatImagePickerDialog(
                picker = picker,
                onDismiss = onClosePicker,
                onSource = onPickerSource,
                onAlbum = onPickerAlbum,
                onKeyword = onPickerKeyword,
                onSearch = onPickerSearch,
                onToggle = onPickerToggle,
                onConfirm = onPickerConfirm,
            )
        }
        return
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = { Text("公众号草稿", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
                navigationIcon = {
                    TextButton(onClick = onBack) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                actions = {
                    TextButton(onClick = onRetry) {
                        Text("刷新", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            TabRow(
                selectedTabIndex = tab,
                containerColor = Color.Transparent,
                contentColor = PrimaryBlue,
            ) {
                Tab(
                    selected = tab == 0,
                    onClick = { tab = 0 },
                    text = { Text("从内容库生成", style = MaterialTheme.typography.labelLarge) },
                )
                Tab(
                    selected = tab == 1,
                    onClick = { tab = 1 },
                    text = { Text("草稿记录 (${state.drafts.size})", style = MaterialTheme.typography.labelLarge) },
                )
            }

            if (tab == 0) {
                ComposeTab(
                    state = state,
                    onSelectAccount = onSelectAccount,
                    onSetArticleType = onSetArticleType,
                    onToggleNote = onToggleNote,
                    onLoadMore = onLoadMore,
                    onGenerate = onGenerate,
                )
            } else {
                DraftListTab(
                    state = state,
                    onCreateBlank = onOpenNewDraft,
                    onOpen = onOpenDraft,
                    onSubmit = { submitTarget = it },
                    onDelete = { deleteTarget = it },
                )
            }
        }
    }

    submitTarget?.let { draft ->
        AlertDialog(
            onDismissRequest = { submitTarget = null },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("提交到公众号草稿箱") },
            text = { Text("草稿「${draft.title.ifBlank { "未命名" }}」将提交到微信草稿箱，之后可在公众号后台预览与发布。") },
            confirmButton = {
                TextButton(onClick = {
                    submitTarget = null
                    onSubmit(draft)
                }) { Text("提交", color = PrimaryBlue) }
            },
            dismissButton = {
                TextButton(onClick = { submitTarget = null }) { Text("取消", color = TextMuted) }
            },
        )
    }

    deleteTarget?.let { draft ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("删除草稿") },
            text = { Text("确认删除本地草稿「${draft.title.ifBlank { "未命名" }}」？已提交到微信的草稿会同步尝试删除。") },
            confirmButton = {
                TextButton(onClick = {
                    deleteTarget = null
                    onDelete(draft)
                }) { Text("删除", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { deleteTarget = null }) { Text("取消", color = TextMuted) }
            },
        )
    }
}

@Composable
private fun ComposeTab(
    state: WechatDraftUiState,
    onSelectAccount: (Long) -> Unit,
    onSetArticleType: (String) -> Unit,
    onToggleNote: (Long) -> Unit,
    onLoadMore: () -> Unit,
    onGenerate: () -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 12.dp, bottom = 32.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Text("WECHAT DRAFT", style = MaterialTheme.typography.labelSmall, color = AccentMint)
                Text(
                    "选择内容生成草稿",
                    style = MaterialTheme.typography.headlineSmall,
                    color = TextPrimary,
                    modifier = Modifier.padding(top = 4.dp),
                )
                Text(
                    "从内容库选择笔记，自动上传图片并生成公众号草稿。",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextMuted,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }
        }

        item { AccountSelector(state, onSelectAccount) }

        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(
                    selected = state.articleType == "news",
                    onClick = { onSetArticleType("news") },
                    label = { Text("图文消息", style = MaterialTheme.typography.labelSmall) },
                    colors = chipColors(state.articleType == "news"),
                    border = chipBorder(state.articleType == "news"),
                )
                FilterChip(
                    selected = state.articleType == "newspic",
                    onClick = { onSetArticleType("newspic") },
                    label = { Text("小多图", style = MaterialTheme.typography.labelSmall) },
                    colors = chipColors(state.articleType == "newspic"),
                    border = chipBorder(state.articleType == "newspic"),
                )
                Spacer(modifier = Modifier.weight(1f))
                Text(
                    "已选 ${state.selectedNoteIds.size} 篇",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (state.selectedNoteIds.isEmpty()) TextMuted else AccentMint,
                    modifier = Modifier.padding(top = 12.dp),
                )
            }
        }

        if (state.loadingNotes && state.notes.isEmpty()) {
            item {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = PrimaryBlue, strokeWidth = 2.dp, modifier = Modifier.size(26.dp))
                }
            }
        } else if (state.notes.isEmpty()) {
            item {
                EmptyCard("内容库暂无笔记", "先在「链接速存」保存内容，再回来生成草稿。")
            }
        } else {
            items(state.notes, key = { it.id }) { note ->
                NoteSelectRow(
                    note = note,
                    selected = note.id in state.selectedNoteIds,
                    order = state.selectedNoteIds.indexOf(note.id) + 1,
                    onClick = { onToggleNote(note.id) },
                )
            }
            item {
                if (state.hasMoreNotes) {
                    OutlinedButton(
                        onClick = onLoadMore,
                        enabled = !state.loadingMoreNotes,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                    ) {
                        if (state.loadingMoreNotes) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = PrimaryBlue)
                        } else {
                            Text("加载更多笔记", color = PrimaryBlue)
                        }
                    }
                }
            }
        }

        item {
            Button(
                onClick = onGenerate,
                enabled = !state.generating && state.selectedNoteIds.isNotEmpty() && state.selectedAccountId > 0,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp),
                shape = RoundedCornerShape(16.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = PrimaryBlue,
                    contentColor = Color(0xFF04101F),
                    disabledContainerColor = Line,
                    disabledContentColor = TextMuted,
                ),
            ) {
                if (state.generating) {
                    CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = Color(0xFF04101F))
                    Text(" 正在上传素材并生成草稿…", style = MaterialTheme.typography.labelLarge)
                } else {
                    Text("生成草稿", style = MaterialTheme.typography.labelLarge)
                }
            }
            Text(
                "生成后会先保存为本地草稿，可在「草稿记录」中提交到微信。",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                modifier = Modifier.padding(top = 8.dp),
            )
        }
    }
}

@Composable
private fun AccountSelector(state: WechatDraftUiState, onSelectAccount: (Long) -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text("公众号账号", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                Text(
                    "选择草稿要生成到哪个公众号",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.padding(top = 3.dp),
                )
            }
            if (state.loadingAccounts) {
                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = PrimaryBlue)
            }
        }
        if (state.accounts.isEmpty()) {
            Text(
                "还没有可用的公众号，请先在网页端「账号绑定」中配置服务号。",
                style = MaterialTheme.typography.bodySmall,
                color = Warning,
            )
        } else {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                state.accounts.forEach { account ->
                    val selected = account.id == state.selectedAccountId
                    FilterChip(
                        selected = selected,
                        onClick = { onSelectAccount(account.id) },
                        label = {
                            Text(
                                text = account.name.ifBlank { account.appId },
                                style = MaterialTheme.typography.labelSmall,
                                maxLines = 1,
                            )
                        },
                        colors = chipColors(selected),
                        border = chipBorder(selected),
                    )
                }
            }
        }
    }
}

@Composable
private fun NoteSelectRow(note: SavedNote, selected: Boolean, order: Int, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(if (selected) PrimaryBlue.copy(alpha = 0.12f) else Panel)
            .border(
                1.dp,
                if (selected) PrimaryBlue.copy(alpha = 0.55f) else Line.copy(alpha = 0.65f),
                RoundedCornerShape(16.dp),
            )
            .clickable(onClick = onClick)
            .padding(10.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        NetworkImage(
            url = note.coverUrl,
            contentDescription = note.title,
            modifier = Modifier
                .size(60.dp)
                .clip(RoundedCornerShape(10.dp)),
        )
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = note.title.ifBlank { "未命名笔记" },
                style = MaterialTheme.typography.bodyMedium,
                color = TextPrimary,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = listOf(note.authorName, note.platform).filter { it.isNotBlank() }.joinToString(" · "),
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                modifier = Modifier.padding(top = 4.dp),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (selected) {
            Box(
                modifier = Modifier
                    .size(26.dp)
                    .clip(CircleShape)
                    .background(PrimaryBlue),
                contentAlignment = Alignment.Center,
            ) {
                Text("$order", style = MaterialTheme.typography.labelSmall, color = Color(0xFF04101F))
            }
        } else {
            Checkbox(checked = false, onCheckedChange = { onClick() })
        }
    }
}

@Composable
private fun DraftListTab(
    state: WechatDraftUiState,
    onCreateBlank: () -> Unit,
    onOpen: (WechatDraft) -> Unit,
    onSubmit: (WechatDraft) -> Unit,
    onDelete: (WechatDraft) -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 16.dp, bottom = 32.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            OutlinedButton(
                onClick = onCreateBlank,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
            ) {
                Text("新建空白草稿", color = PrimaryBlue)
            }
        }
        if (state.loadingDrafts && state.drafts.isEmpty()) {
            item {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = PrimaryBlue, strokeWidth = 2.dp, modifier = Modifier.size(26.dp))
                }
            }
        } else if (state.drafts.isEmpty()) {
            item {
                EmptyCard("还没有公众号草稿", "切到「从内容库生成」，选择笔记后生成第一份草稿。")
            }
        } else {
            items(state.drafts, key = { it.id }) { draft ->
                DraftCard(
                    draft = draft,
                    submitting = state.submittingId == draft.id,
                    deleting = state.deletingId == draft.id,
                    onOpen = { onOpen(draft) },
                    onSubmit = { onSubmit(draft) },
                    onDelete = { onDelete(draft) },
                )
            }
        }
    }
}

@Composable
private fun DraftCard(
    draft: WechatDraft,
    submitting: Boolean,
    deleting: Boolean,
    onOpen: () -> Unit,
    onSubmit: () -> Unit,
    onDelete: () -> Unit,
) {
    val meta = statusMeta(draft.status)
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(18.dp))
            .clickable(enabled = !submitting && !deleting, onClick = onOpen)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = draft.title.ifBlank { "未命名草稿" },
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = "${if (draft.articleType == "newspic") "小多图" else "图文"} · ${draft.articleCount} 篇 · ${draft.createdAt.orEmpty().replace("T", " ").take(16)}",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }
            Text(
                text = meta.first,
                style = MaterialTheme.typography.labelSmall,
                color = meta.second,
                modifier = Modifier
                    .clip(CircleShape)
                    .background(meta.second.copy(alpha = 0.12f))
                    .padding(horizontal = 10.dp, vertical = 4.dp),
            )
        }
        if (draft.wxErrorMessage.isNotBlank()) {
            Text(draft.wxErrorMessage, style = MaterialTheme.typography.bodySmall, color = Danger, maxLines = 3)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (draft.status == "local" || draft.status == "failed") {
                Button(
                    onClick = onSubmit,
                    enabled = !submitting && !deleting,
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = PrimaryBlue, contentColor = Color(0xFF04101F)),
                ) {
                    if (submitting) {
                        CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = Color(0xFF04101F))
                        Text(" 提交中", style = MaterialTheme.typography.labelSmall)
                    } else {
                        Text(if (draft.status == "failed") "重试提交" else "提交到微信", style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
            OutlinedButton(
                onClick = onDelete,
                enabled = !submitting && !deleting,
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Danger),
                border = androidx.compose.foundation.BorderStroke(1.dp, Danger.copy(alpha = 0.45f)),
            ) {
                Text(if (deleting) "删除中" else "删除", style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}

@Composable
private fun EmptyCard(title: String, description: String) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(18.dp))
            .padding(22.dp),
    ) {
        Text(title, style = MaterialTheme.typography.titleMedium, color = TextPrimary)
        Text(
            description,
            style = MaterialTheme.typography.bodySmall,
            color = TextMuted,
            modifier = Modifier.padding(top = 6.dp),
        )
    }
}

private fun statusMeta(status: String): Pair<String, Color> = when (status) {
    "published" -> "已发布" to AccentMint
    "submitted" -> "已提交" to PrimaryBlue
    "failed" -> "失败" to Danger
    else -> "本地草稿" to Warning
}

@Composable
private fun chipColors(selected: Boolean) = FilterChipDefaults.filterChipColors(
    containerColor = Color(0xFF101A2A),
    labelColor = TextMuted,
    selectedContainerColor = PrimaryBlue.copy(alpha = 0.18f),
    selectedLabelColor = TextPrimary,
)

@Composable
private fun chipBorder(selected: Boolean) = FilterChipDefaults.filterChipBorder(
    enabled = true,
    selected = selected,
    borderColor = Line,
    selectedBorderColor = PrimaryBlue.copy(alpha = 0.5f),
)
