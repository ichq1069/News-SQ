package com.shequn.quicksave.ui.library

import android.net.Uri
import android.widget.MediaController
import android.widget.Toast
import android.widget.VideoView
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.NoteAsset
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.platformLabel
import com.shequn.quicksave.data.sourceUrl
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
import com.shequn.quicksave.ui.components.EmptyState
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.ui.components.PlatformBadge
import com.shequn.quicksave.ui.components.resolveMediaUrl
import kotlinx.coroutines.launch
import com.shequn.quicksave.ui.containerFactory
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PanelRaised
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary

@Composable
fun NoteDetailRoute(
    container: AppContainer,
    noteId: Long,
    isAdmin: Boolean,
    onBack: () -> Unit,
    onOpenProcess: () -> Unit,
) {
    val viewModel: NoteDetailViewModel = viewModel(
        key = "note-$noteId",
        factory = containerFactory<NoteDetailViewModel>(container) {
            NoteDetailViewModel(it.repository, it.stbPreferences, noteId)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    NoteDetailScreen(
        state = state,
        isAdmin = isAdmin,
        onBack = onBack,
        onOpenProcess = onOpenProcess,
        onRetry = viewModel::load,
        onDeleteNote = { viewModel.deleteNote(onBack) },
        onDeleteAsset = viewModel::deleteAsset,
        onPushToStb = viewModel::pushToStb,
        onClearPushMessage = viewModel::clearPushMessage,
        onSyncTelegram = viewModel::syncVideosToTelegram,
        onClearTelegramMessage = viewModel::clearTelegramMessage,
        onResolveR2 = viewModel::resolveR2Url,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun NoteDetailScreen(
    state: NoteDetailUiState,
    isAdmin: Boolean,
    onBack: () -> Unit,
    onOpenProcess: () -> Unit,
    onRetry: () -> Unit,
    onDeleteNote: () -> Unit,
    onDeleteAsset: (Long) -> Unit,
    onPushToStb: (String, String) -> Unit,
    onClearPushMessage: () -> Unit,
    onSyncTelegram: (String) -> Unit,
    onClearTelegramMessage: () -> Unit,
    onResolveR2: suspend (Long) -> String?,
) {
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current
    val uriHandler = LocalUriHandler.current
    var confirmNote by remember { mutableStateOf(false) }
    var confirmAsset by remember { mutableStateOf<Long?>(null) }
    var pushDialog by remember { mutableStateOf(false) }
    var albumName by remember { mutableStateOf("") }
    var telegramDialog by remember { mutableStateOf(false) }
    var telegramDelivery by remember { mutableStateOf("server") }

    LaunchedEffect(state.pushMessage) {
        val message = state.pushMessage
        if (!message.isNullOrBlank()) {
            Toast.makeText(context, message, Toast.LENGTH_SHORT).show()
            onClearPushMessage()
        }
    }

    LaunchedEffect(state.telegramMessage) {
        val message = state.telegramMessage
        if (!message.isNullOrBlank()) {
            Toast.makeText(context, message, Toast.LENGTH_SHORT).show()
            onClearTelegramMessage()
        }
    }

    LaunchedEffect(state.noteDeleted) {
        if (state.noteDeleted) {
            Toast.makeText(context, "图片已删空，笔记已移入回收站", Toast.LENGTH_SHORT).show()
            onBack()
        }
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = {
                    Text(
                        text = "内容详情",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                    )
                },
                navigationIcon = {
                    TextButton(onClick = onBack) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                actions = {
                    if (!state.loading && state.note != null) {
                        TextButton(onClick = onOpenProcess) {
                            Text(
                                "快速处理",
                                style = MaterialTheme.typography.labelLarge,
                                color = PrimaryBlue,
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(
                    containerColor = Color.Transparent,
                ),
            )

            when {
                state.loading -> CenterLoading(Modifier.padding(top = 80.dp))
                state.note == null -> Column(
                    modifier = Modifier.fillMaxSize(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    EmptyState(
                        title = "内容加载失败",
                        description = state.error ?: "请稍后重试",
                    )
                    TextButton(onClick = onRetry) {
                        Text("重新加载", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                }
                else -> NoteDetailContent(
                    note = state.note,
                    images = state.images,
                    videos = state.videos,
                    assets = state.assets,
                    isAdmin = isAdmin,
                    deleting = state.deleting,
                    onCopy = { text ->
                        clipboard.setText(AnnotatedString(text))
                        Toast.makeText(context, "已复制到剪贴板", Toast.LENGTH_SHORT).show()
                    },
                    pushing = state.pushing,
                    hasVideo = state.videos.isNotEmpty(),
                    telegramBusy = state.telegramBusy,
                    onRequestDeleteNote = { confirmNote = true },
                    onRequestDeleteAsset = { confirmAsset = it },
                    onRequestPush = {
                        albumName = state.defaultAlbum?.name.orEmpty()
                        pushDialog = true
                    },
                    onRequestTelegram = { telegramDialog = true },
                    onResolveR2 = onResolveR2,
                )
            }
        }
    }

    if (confirmNote) {
        AlertDialog(
            onDismissRequest = { confirmNote = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("移入回收站？") },
            text = { Text("动态及其图片会进入回收站，可在任务中心的回收站里恢复。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmNote = false
                        if (isAdmin) {
                            onDeleteNote()
                            Toast.makeText(context, "已移入回收站", Toast.LENGTH_SHORT).show()
                        }
                    },
                    enabled = !state.deleting,
                ) {
                    Text("删除", color = Danger)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmNote = false }) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    if (telegramDialog) {
        AlertDialog(
            onDismissRequest = { if (!state.telegramBusy) telegramDialog = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("同步视频到 Telegram") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("选择视频的传输方式，提交后由服务器后台按批次发送。")
                    TelegramDeliveryRow(
                        title = "下载到服务器后上传",
                        description = "服务器先下载视频，再上传到 Telegram，适合链接只对服务器可达的情况。",
                        selected = telegramDelivery == "server",
                        onClick = { telegramDelivery = "server" },
                    )
                    TelegramDeliveryRow(
                        title = "直传 Telegram",
                        description = "把公网视频地址交给 Telegram 拉取，速度更快，要求链接可被 Telegram 访问。",
                        selected = telegramDelivery == "direct",
                        onClick = { telegramDelivery = "direct" },
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        onSyncTelegram(telegramDelivery)
                        telegramDialog = false
                    },
                    enabled = !state.telegramBusy,
                ) { Text(if (state.telegramBusy) "提交中…" else "开始同步") }
            },
            dismissButton = {
                TextButton(onClick = { telegramDialog = false }, enabled = !state.telegramBusy) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    if (pushDialog) {
        AlertDialog(
            onDismissRequest = { if (!state.pushing) pushDialog = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("推送 STB 相册") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = state.defaultAlbum?.let { "默认相册：${it.name}，可修改名称；清空后使用作者名。" }
                            ?: "把这条内容的图片按原图画质推送到 STB，留空时使用作者名作为相册名。",
                    )
                    OutlinedTextField(
                        value = albumName,
                        onValueChange = { albumName = it.take(40) },
                        enabled = !state.pushing,
                        singleLine = true,
                        label = { Text("相册名称（可选）") },
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val chosen = state.defaultAlbum
                        val albumId = chosen?.id?.takeIf {
                            it.isNotBlank() && albumName.trim() == chosen.name
                        }.orEmpty()
                        onPushToStb(albumName, albumId)
                        pushDialog = false
                    },
                    enabled = !state.pushing,
                ) { Text(if (state.pushing) "推送中…" else "开始推送") }
            },
            dismissButton = {
                TextButton(onClick = { pushDialog = false }, enabled = !state.pushing) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    confirmAsset?.let { assetId ->
        AlertDialog(
            onDismissRequest = { confirmAsset = null },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("删除这张图片？") },
            text = { Text("图片会移入回收站，动态正文与其他图片保持不变。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmAsset = null
                        onDeleteAsset(assetId)
                        Toast.makeText(context, "图片已移入回收站", Toast.LENGTH_SHORT).show()
                    },
                    enabled = !state.deleting,
                ) {
                    Text("删除", color = Danger)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmAsset = null }) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }
}

@Composable
private fun NoteDetailContent(
    note: SavedNote,
    images: List<String>,
    videos: List<NoteAsset>,
    assets: List<NoteAsset>,
    isAdmin: Boolean,
    deleting: Boolean,
    pushing: Boolean,
    hasVideo: Boolean,
    telegramBusy: Boolean,
    onCopy: (String) -> Unit,
    onRequestDeleteNote: () -> Unit,
    onRequestDeleteAsset: (Long) -> Unit,
    onRequestPush: () -> Unit,
    onRequestTelegram: () -> Unit,
    onResolveR2: suspend (Long) -> String?,
) {
    val context = LocalContext.current
    val source = sourceUrl(note.platform, note.noteId)
    val videoEntries = (videos.map { resolveMediaUrl(it.url) to it.id } +
        listOfNotNull(note.videoUrl?.let { resolveMediaUrl(it) to null }))
        .filter { it.first.isNotBlank() }
        .distinctBy { it.first }
    val videoUrls = videoEntries.map { it.first }
    val pagerState = rememberPagerState(pageCount = { images.size })
    LaunchedEffect(images.size) {
        if (images.isNotEmpty() && pagerState.currentPage > images.lastIndex) {
            pagerState.scrollToPage(images.lastIndex)
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 36.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            if (images.isEmpty()) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .aspectRatio(0.82f)
                        .clip(RoundedCornerShape(22.dp))
                        .background(
                            Brush.verticalGradient(
                                listOf(PanelRaised, Color(0xFF0D1727)),
                            ),
                        )
                        .border(1.dp, Line, RoundedCornerShape(22.dp)),
                ) {
                    Column(
                        modifier = Modifier.fillMaxSize(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center,
                    ) {
                        Text(
                            text = platformLabel(note.platform),
                            style = MaterialTheme.typography.headlineSmall,
                            color = TextMuted,
                        )
                        Text(
                            text = "暂无预览图",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 6.dp),
                        )
                    }
                }
            } else {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(22.dp))
                        .background(PanelRaised)
                        .border(1.dp, Line, RoundedCornerShape(22.dp))
                        .padding(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "图片 ${images.size} 张",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextSecondary,
                            modifier = Modifier.weight(1f),
                        )
                        if (isAdmin && assets.isNotEmpty()) {
                            Text(
                                text = "点图片右上角可删除",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                            )
                        }
                    }
                    if (images.size == 1) {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .aspectRatio(0.82f)
                                .clip(RoundedCornerShape(14.dp)),
                        ) {
                            NetworkImage(
                                url = images.first(),
                                contentDescription = note.title,
                                kind = ThumbKind.Detail,
                                modifier = Modifier.fillMaxSize(),
                                contentScale = ContentScale.Crop,
                            )
                            assets.firstOrNull()?.let { asset ->
                                if (isAdmin) {
                                    Box(
                                        modifier = Modifier
                                            .align(Alignment.TopEnd)
                                            .padding(6.dp)
                                            .size(24.dp)
                                            .clip(CircleShape)
                                            .background(Color(0xCC0A101C))
                                            .clickable(enabled = !deleting) { onRequestDeleteAsset(asset.id) },
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Text("×", style = MaterialTheme.typography.titleSmall, color = Danger)
                                    }
                                }
                            }
                        }
                    } else {
                        images.chunked(3).forEachIndexed { rowIndex, rowImages ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                rowImages.forEachIndexed { colIndex, url ->
                                    val index = rowIndex * 3 + colIndex
                                    Box(
                                        modifier = Modifier
                                            .weight(1f)
                                            .aspectRatio(1f)
                                            .clip(RoundedCornerShape(12.dp))
                                            .background(Panel),
                                    ) {
                                        NetworkImage(
                                            url = url,
                                            contentDescription = note.title,
                                            kind = ThumbKind.Cover,
                                            modifier = Modifier.fillMaxSize(),
                                            contentScale = ContentScale.Crop,
                                        )
                                        val asset = assets.getOrNull(index)
                                        if (isAdmin && asset != null) {
                                            Box(
                                                modifier = Modifier
                                                    .align(Alignment.TopEnd)
                                                    .padding(4.dp)
                                                    .size(22.dp)
                                                    .clip(CircleShape)
                                                    .background(Color(0xCC0A101C))
                                                    .clickable(enabled = !deleting) { onRequestDeleteAsset(asset.id) },
                                                contentAlignment = Alignment.Center,
                                            ) {
                                                Text("×", style = MaterialTheme.typography.labelSmall, color = Danger)
                                            }
                                        }
                                    }
                                }
                                repeat(3 - rowImages.size) {
                                    Spacer(modifier = Modifier.weight(1f))
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
                    .background(Panel)
                    .border(1.dp, Line.copy(alpha = 0.8f), RoundedCornerShape(20.dp))
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(9.dp),
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    PlatformBadge(note.platform, platformLabel(note.platform))
                    Text(
                        text = formatDateTime(note.createdAt),
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
                Text(
                    text = note.title.ifBlank { "无标题内容" },
                    style = MaterialTheme.typography.headlineSmall,
                    color = TextPrimary,
                )
                Text(
                    text = if (note.authorName.isBlank()) "未知作者" else "作者 · ${note.authorName}",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextSecondary,
                )
                if (!note.tags.isNullOrEmpty()) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        note.tags.take(5).forEach { tag ->
                            Text(
                                text = "#${tag.name}",
                                style = MaterialTheme.typography.labelSmall,
                                color = AccentMint,
                                modifier = Modifier
                                    .clip(CircleShape)
                                    .background(AccentMint.copy(alpha = 0.08f))
                                    .padding(horizontal = 9.dp, vertical = 4.dp),
                            )
                        }
                    }
                }
                Text(
                    text = "笔记 ID · ${note.noteId}",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                )
                if (note.stbPushed) {
                    Text(
                        text = "已推送 STB 相册",
                        style = MaterialTheme.typography.labelSmall,
                        color = AccentMint,
                    )
                }
            }
        }

        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (source.isNotBlank()) {
                    Button(
                        onClick = { openSourceApp(context, note.platform, note.noteId, source) },
                        modifier = Modifier
                            .weight(1f)
                            .height(48.dp),
                        shape = RoundedCornerShape(13.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = PrimaryBlue,
                            contentColor = Color(0xFF04101F),
                        ),
                    ) {
                        Text("打开原帖", style = MaterialTheme.typography.labelLarge)
                    }
                }
                OutlinedButton(
                    onClick = { onCopy(note.content) },
                    modifier = Modifier
                        .weight(1f)
                        .height(48.dp),
                    enabled = note.content.isNotBlank(),
                    shape = RoundedCornerShape(13.dp),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Line),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = TextPrimary),
                ) {
                    Text("复制正文", style = MaterialTheme.typography.labelLarge)
                }
            }
        }

        if (hasVideo) {
            item {
                OutlinedButton(
                    onClick = onRequestTelegram,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp),
                    enabled = !telegramBusy,
                    shape = RoundedCornerShape(13.dp),
                    border = androidx.compose.foundation.BorderStroke(1.dp, AccentMint.copy(alpha = 0.45f)),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = AccentMint),
                ) {
                    Text(
                        text = if (telegramBusy) "正在提交 Telegram…" else "同步视频到 Telegram",
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
        }

        item {
            OutlinedButton(
                onClick = onRequestPush,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(48.dp),
                enabled = !pushing && images.isNotEmpty(),
                shape = RoundedCornerShape(13.dp),
                border = androidx.compose.foundation.BorderStroke(1.dp, PrimaryBlue.copy(alpha = 0.45f)),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = PrimaryBlue),
            ) {
                Text(
                    text = if (pushing) "正在推送 STB…" else "推送 STB 相册",
                    style = MaterialTheme.typography.labelLarge,
                )
            }
        }

        if (isAdmin) {
            item {
                OutlinedButton(
                    onClick = onRequestDeleteNote,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp),
                    enabled = !deleting,
                    shape = RoundedCornerShape(13.dp),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Danger.copy(alpha = 0.45f)),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = Danger),
                ) {
                    Text(
                        text = if (deleting) "处理中…" else "将动态移入回收站",
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
        }

        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
                    .background(Color(0xFF101B2C))
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "正文",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                        modifier = Modifier.weight(1f),
                    )
                    Text(
                        text = "${note.content.length} 字",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
                if (note.content.isBlank()) {
                    Text(
                        text = "这条内容没有正文。",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextMuted,
                    )
                } else {
                    SelectionContainer {
                        Text(
                            text = note.content,
                            style = MaterialTheme.typography.bodyMedium,
                            color = TextSecondary,
                        )
                    }
                }
            }
        }

        if (videoUrls.isNotEmpty()) {
            item {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(20.dp))
                        .background(Panel)
                        .border(1.dp, Line.copy(alpha = 0.8f), RoundedCornerShape(20.dp))
                        .padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(
                        text = "视频内容 · ${videoUrls.size}",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                    )
                    val poster = note.coverUrl.takeIf { it.isNotBlank() }?.let(::resolveMediaUrl)
                        ?: videoUrls.firstOrNull()
                    videoEntries.forEachIndexed { index, (url, assetId) ->
                        NoteVideoPlayer(
                            url = url,
                            label = "视频 ${index + 1}",
                            poster = poster?.takeIf { it != url },
                            assetId = assetId,
                            onResolveR2 = onResolveR2,
                        )
                    }
                }
            }
        }

        item {
            Text(
                text = "内容由平台抓取入库，图片版权归原作者所有。",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp),
            )
        }
    }
}

@Composable
private fun TelegramDeliveryRow(
    title: String,
    description: String,
    selected: Boolean,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(vertical = 6.dp),
        verticalAlignment = Alignment.Top,
    ) {
        RadioButton(selected = selected, onClick = onClick)
        Column(modifier = Modifier.padding(start = 4.dp)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, color = TextPrimary)
            Text(description, style = MaterialTheme.typography.labelSmall, color = TextMuted)
        }
    }
}

private fun formatDateTime(value: String): String {
    if (value.length < 16) return value
    return value.take(16).replace("T", " ").replace("-", ".")
}


@Composable
private fun NoteVideoPlayer(
    url: String,
    label: String,
    poster: String? = null,
    assetId: Long? = null,
    onResolveR2: suspend (Long) -> String? = { null },
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var started by remember(url) { mutableStateOf(false) }
    var resolving by remember(url) { mutableStateOf(false) }
    var resolvedUrl by remember(url) { mutableStateOf<String?>(null) }
    var view by remember(url) { mutableStateOf<VideoView?>(null) }
    var playerError by remember(url) { mutableStateOf(false) }
    val playable = resolvedUrl ?: url

    fun playSource(target: String) {
        resolvedUrl = target
        view?.setVideoURI(Uri.parse(target))
        started = true
        view?.start()
    }

    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
        )
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(220.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(Color.Black),
        ) {
            AndroidView(
                factory = { ctx ->
                    VideoView(ctx).apply {
                        val controller = MediaController(ctx)
                        controller.setAnchorView(this)
                        setMediaController(controller)
                        setVideoURI(Uri.parse(url))
                        setOnErrorListener { _, _, _ ->
                            playerError = true
                            true
                        }
                        view = this
                    }
                },
                update = { player ->
                    if (player.tag != playable) {
                        player.tag = playable
                        player.setVideoURI(Uri.parse(playable))
                    }
                },
                modifier = Modifier.fillMaxSize(),
            )
            if (!started && poster != null) {
                NetworkImage(
                    url = poster,
                    contentDescription = label,
                    kind = ThumbKind.Cover,
                    modifier = Modifier.fillMaxSize(),
                )
            }
            if (!started && (playerError || poster == null)) {
                Text(
                    text = if (playerError) "视频加载失败，点此重试" else "视频暂无封面",
                    style = MaterialTheme.typography.labelMedium,
                    color = TextMuted,
                    modifier = Modifier
                        .align(Alignment.Center)
                        .clip(CircleShape)
                        .background(Color(0xAA0A101C))
                        .padding(horizontal = 14.dp, vertical = 7.dp),
                )
            }
            if (!started) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .clickable(enabled = !resolving) {
                            if (playerError) {
                                playerError = false
                                view?.setVideoURI(Uri.parse(playable))
                            }
                            if (assetId != null && resolvedUrl == null) {
                                scope.launch {
                                    resolving = true
                                    val r2 = runCatching { onResolveR2(assetId) }.getOrNull()
                                    resolving = false
                                    playSource(r2?.takeIf { it.isNotBlank() } ?: url)
                                }
                            } else {
                                started = true
                                view?.start()
                            }
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = if (resolving) "正在读取 R2 视频..." else "点击播放视频",
                        style = MaterialTheme.typography.labelLarge,
                        color = Color.White,
                        modifier = Modifier
                            .clip(CircleShape)
                            .background(Color(0xAA0A101C))
                            .padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
            }
        }
    }
}
