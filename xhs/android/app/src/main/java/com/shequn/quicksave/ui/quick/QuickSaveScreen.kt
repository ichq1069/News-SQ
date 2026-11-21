package com.shequn.quicksave.ui.quick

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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.compose.currentStateAsState
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.QuickSaveResult
import com.shequn.quicksave.data.platformLabel
import com.shequn.quicksave.ui.QuickLaunchBus
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.ui.components.PlatformBadge
import com.shequn.quicksave.ui.components.StatusBadge
import com.shequn.quicksave.ui.components.statusColor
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
import com.shequn.quicksave.ui.theme.Warning

private val supportedPlatforms = listOf(
    "小红书" to "xhslink / xiaohongshu",
    "抖音" to "v.douyin.com",
    "微博" to "t.cn / weibo.com",
    "X" to "t.co / x.com",
    "Instagram" to "instagram.com",
)

@Composable
fun QuickSaveRoute(
    container: AppContainer,
    onOpenQueue: () -> Unit,
    onOpenJob: (String, Long) -> Unit,
) {
    val viewModel: QuickSaveViewModel = viewModel(
        factory = containerFactory<QuickSaveViewModel>(container) {
            QuickSaveViewModel(it.repository, it.accountPreferences)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    val floatingLaunch by QuickLaunchBus.floating.collectAsStateWithLifecycle()
    val scanRequest by QuickLaunchBus.scan.collectAsStateWithLifecycle()
    val clipboardPrompt by QuickLaunchBus.clipboard.collectAsStateWithLifecycle()
    val shareIntent by QuickLaunchBus.share.collectAsStateWithLifecycle()
    LaunchedEffect(shareIntent) {
        if (shareIntent.isNotBlank()) {
            viewModel.onShareIntent(shareIntent)
            QuickLaunchBus.consumeShare(shareIntent)
        }
    }
    LaunchedEffect(clipboardPrompt) {
        if (clipboardPrompt.isNotBlank()) {
            viewModel.onClipboardPrompt(clipboardPrompt)
            QuickLaunchBus.consumeClipboard(clipboardPrompt)
        }
    }
    QuickSaveScreen(
        state = state,
        floatingLaunch = floatingLaunch,
        scanRequest = scanRequest,
        onTextChange = viewModel::onTextChange,
        onAutoSaveChange = viewModel::setAutoSave,
        onPaste = viewModel::onClipboardPasted,
        onSave = viewModel::save,
        onClear = viewModel::clear,
        onOpenQueue = onOpenQueue,
        onOpenJob = onOpenJob,
        onClipboardDetected = viewModel::onClipboardDetected,
        onFloatingLink = viewModel::onFloatingLink,
        onScanClipboard = viewModel::onClipboardScan,
        onPromptTextChange = viewModel::onPromptTextChange,
        onSubmitPrompt = viewModel::submitPrompt,
        onDismissPrompt = viewModel::dismissPrompt,
    )
}

@Composable
private fun QuickSaveScreen(
    state: QuickSaveUiState,
    floatingLaunch: Long,
    scanRequest: Long,
    onTextChange: (String) -> Unit,
    onAutoSaveChange: (Boolean) -> Unit,
    onPaste: (String, Boolean) -> Unit,
    onSave: () -> Unit,
    onClear: () -> Unit,
    onOpenQueue: () -> Unit,
    onOpenJob: (String, Long) -> Unit,
    onClipboardDetected: (String) -> Boolean,
    onFloatingLink: (String) -> Unit,
    onScanClipboard: (String) -> Boolean,
    onPromptTextChange: (String) -> Unit,
    onSubmitPrompt: () -> Unit,
    onDismissPrompt: () -> Unit,
) {
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current
    val uriHandler = LocalUriHandler.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val lifecycleState by lifecycleOwner.lifecycle.currentStateAsState()
    val latestText by rememberUpdatedState(state.text)
    var pendingAction by remember { mutableStateOf("") }
    val latestPending by rememberUpdatedState(pendingAction)
    var handledFloating by rememberSaveable { mutableStateOf(0L) }
    var handledScan by rememberSaveable { mutableStateOf(0L) }
    var inputValue by remember {
        mutableStateOf(TextFieldValue(state.text, selection = TextRange(state.text.length)))
    }

    LaunchedEffect(state.text) {
        if (state.text != inputValue.text) {
            inputValue = TextFieldValue(state.text, selection = TextRange(state.text.length))
        }
    }


    LaunchedEffect(floatingLaunch) {
        if (floatingLaunch > handledFloating) {
            handledFloating = floatingLaunch
            pendingAction = "floating"
        }
    }

    LaunchedEffect(scanRequest) {
        if (scanRequest > handledScan) {
            handledScan = scanRequest
            pendingAction = "scan"
        }
    }

    LaunchedEffect(pendingAction, lifecycleState) {
        if (pendingAction.isBlank() || !lifecycleState.isAtLeast(Lifecycle.State.RESUMED)) {
            return@LaunchedEffect
        }
        val clip = clipboard.getText()?.text.orEmpty().trim()
        when (pendingAction) {
            "floating" -> {
                if (clip.contains("http://", true) || clip.contains("https://", true)) {
                    onFloatingLink(clip)
                } else {
                    Toast.makeText(context, "剪贴板里没有可保存的链接", Toast.LENGTH_SHORT).show()
                }
            }
            "scan" -> {
                if (!onScanClipboard(clip)) {
                    Toast.makeText(context, "剪贴板里没有可保存的链接", Toast.LENGTH_SHORT).show()
                }
            }
        }
        pendingAction = ""
    }


    AppBackground {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            item {
                Row(verticalAlignment = Alignment.Top) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "QUICK SAVE",
                            style = MaterialTheme.typography.labelSmall,
                            color = AccentMint,
                        )
                        Text(
                            text = "链接速存",
                            style = MaterialTheme.typography.headlineMedium,
                            color = TextPrimary,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                        Text(
                            text = "整段粘贴分享文本，自动提取平台链接并沉淀到内容库。",
                            style = MaterialTheme.typography.bodySmall,
                            color = TextSecondary,
                            modifier = Modifier.padding(top = 6.dp),
                        )
                    }
                    TextButton(onClick = onOpenQueue, contentPadding = PaddingValues(horizontal = 4.dp)) {
                        Text("任务中心", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                }
            }

            item {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(22.dp))
                        .background(Panel)
                        .border(1.dp, Line, RoundedCornerShape(22.dp))
                        .padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "粘贴分享内容",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                            modifier = Modifier.weight(1f),
                        )
                        Text(
                            text = "粘贴即保存",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                        )
                        Switch(
                            checked = state.autoSave,
                            onCheckedChange = onAutoSaveChange,
                            modifier = Modifier.padding(start = 6.dp),
                            colors = SwitchDefaults.colors(
                                checkedThumbColor = Color(0xFF07131F),
                                checkedTrackColor = AccentMint,
                                uncheckedThumbColor = TextMuted,
                                uncheckedTrackColor = PanelRaised,
                                uncheckedBorderColor = Line,
                            ),
                        )
                    }

                    OutlinedTextField(
                        value = inputValue,
                        onValueChange = { value ->
                            inputValue = value
                            onTextChange(value.text)
                        },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = {
                            Text(
                                "例如：\n多跑步，不烧心 https://xhslink.cn/o/4w5PMayTFDK 先复制一下文字，再到【小红书】打开看笔记。",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        },
                        minLines = 4,
                        maxLines = 8,
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedTextColor = TextPrimary,
                            unfocusedTextColor = TextPrimary,
                            focusedBorderColor = PrimaryBlue,
                            unfocusedBorderColor = Line,
                            cursorColor = AccentMint,
                            focusedContainerColor = PanelRaised,
                            unfocusedContainerColor = PanelRaised,
                            focusedPlaceholderColor = TextMuted,
                            unfocusedPlaceholderColor = TextMuted,
                        ),
                    )

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Button(
                            onClick = onSave,
                            modifier = Modifier
                                .weight(1f)
                                .height(48.dp),
                            enabled = !state.loading,
                            shape = RoundedCornerShape(13.dp),
                            contentPadding = PaddingValues(horizontal = 12.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = PrimaryBlue,
                                contentColor = Color(0xFF04101F),
                                disabledContainerColor = PrimaryBlue.copy(alpha = 0.35f),
                            ),
                        ) {
                            if (state.loading) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    strokeWidth = 2.dp,
                                    color = Color(0xFF04101F),
                                )
                            } else {
                                Text("保存链接", style = MaterialTheme.typography.labelLarge)
                            }
                        }
                        OutlinedButton(
                            onClick = {
                                val text = clipboard.getText()?.text.orEmpty()
                                if (text.isBlank()) {
                                    Toast.makeText(context, "剪贴板里没有文本", Toast.LENGTH_SHORT).show()
                                } else {
                                    onPaste(text, state.autoSave)
                                }
                            },
                            modifier = Modifier.height(48.dp),
                            shape = RoundedCornerShape(13.dp),
                            contentPadding = PaddingValues(horizontal = 14.dp),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = TextPrimary),
                            border = androidx.compose.foundation.BorderStroke(1.dp, Line),
                        ) {
                            Text("粘贴", style = MaterialTheme.typography.labelLarge)
                        }
                        if (state.text.isNotBlank() || state.results.isNotEmpty()) {
                            TextButton(onClick = onClear, shape = RoundedCornerShape(13.dp)) {
                                Text("清空", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                            }
                        }
                    }
                    Text(
                        text = "会自动忽略“先复制文字再到 App 打开”等非链接内容，短链与长链自动去重。",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
            }

            if (!state.error.isNullOrBlank()) {
                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(Danger.copy(alpha = 0.1f))
                            .border(1.dp, Danger.copy(alpha = 0.25f), RoundedCornerShape(14.dp))
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(
                            modifier = Modifier
                                .size(6.dp)
                                .clip(CircleShape)
                                .background(Danger),
                        )
                        Text(
                            text = state.error,
                            style = MaterialTheme.typography.bodySmall,
                            color = Danger,
                        )
                    }
                }
            }

            if (state.results.isNotEmpty()) {
                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "处理结果",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                            modifier = Modifier.weight(1f),
                        )
                        Text(
                            text = "共 ${state.total} 条",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                        )
                    }
                }
                item {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        CountChip("成功", state.saved, AccentMint, Modifier.weight(1f))
                        CountChip("已存在", state.skipped, Warning, Modifier.weight(1f))
                        CountChip("失败", state.failed, Danger, Modifier.weight(1f))
                    }
                }
                state.results.forEach { result ->
                    item(key = "${result.platform}-${result.originalUrl}-${result.status}") {
                        ResultCard(
                            result = result,
                            onOpen = { url -> runCatching { uriHandler.openUri(url) } },
                            onOpenJob = { jobId ->
                                onOpenJob(result.jobPlatform.ifBlank { result.platform }, jobId)
                            },
                        )
                    }
                }
            }

            item {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 6.dp)
                        .clip(RoundedCornerShape(18.dp))
                        .background(Color(0xFF101B2C))
                        .padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(
                        text = "支持的平台",
                        style = MaterialTheme.typography.labelLarge,
                        color = TextSecondary,
                    )
                    supportedPlatforms.forEach { (name, hint) ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = name,
                                style = MaterialTheme.typography.bodySmall,
                                color = TextPrimary,
                            )
                            Text(
                                text = hint,
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                            )
                        }
                    }
                    Text(
                        text = "小红书、抖音、微博会同步抓取入库；X 与 Instagram 会加入采集队列。账号登录失效时自动切换下一个可用账号。",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                        modifier = Modifier.padding(top = 2.dp),
                    )
                }
            }
        }
    }

    SavePromptDialog(
        state = state,
        onPromptTextChange = onPromptTextChange,
        onSubmit = onSubmitPrompt,
        onDismiss = onDismissPrompt,
        onOpenQueue = onOpenQueue,
    )
}

@Composable
private fun SavePromptDialog(
    state: QuickSaveUiState,
    onPromptTextChange: (String) -> Unit,
    onSubmit: () -> Unit,
    onDismiss: () -> Unit,
    onOpenQueue: () -> Unit,
) {
    if (!state.promptOpen) return
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("确认速存内容") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "识别到的链接（可直接修改）",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextSecondary,
                )
                OutlinedTextField(
                    value = state.promptText,
                    onValueChange = onPromptTextChange,
                    modifier = Modifier.fillMaxWidth(),
                    minLines = 2,
                    maxLines = 6,
                    shape = RoundedCornerShape(12.dp),
                    placeholder = { Text("可在这里补充或修改内容后再提交", style = MaterialTheme.typography.bodySmall) },
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedTextColor = TextPrimary,
                        unfocusedTextColor = TextPrimary,
                        focusedBorderColor = PrimaryBlue,
                        unfocusedBorderColor = Line,
                        focusedContainerColor = PanelRaised,
                        unfocusedContainerColor = PanelRaised,
                    ),
                )
                when {
                    state.loading -> Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = PrimaryBlue,
                        )
                        Text("正在提交到后台...", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                    }
                    !state.error.isNullOrBlank() -> Text(
                        text = state.error,
                        style = MaterialTheme.typography.labelSmall,
                        color = Danger,
                    )
                    state.results.isNotEmpty() -> {
                        Text(
                            text = "已提交 ${state.total} 条，后台会按顺序保存。",
                            style = MaterialTheme.typography.labelSmall,
                            color = AccentMint,
                        )
                        state.results.take(4).forEach { result ->
                            Text(
                                text = "· ${platformLabel(result.platform)}  ${statusText(result.status)}",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            if (state.results.isNotEmpty()) {
                TextButton(
                    onClick = {
                        onDismiss()
                        onOpenQueue()
                    },
                ) { Text("查看任务") }
            } else {
                TextButton(onClick = onSubmit, enabled = !state.loading) {
                    Text(if (state.loading) "提交中" else "提交")
                }
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("关闭") }
        },
    )
}

@Composable
private fun CountChip(label: String, value: Int, color: Color, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(color.copy(alpha = 0.09f))
            .border(1.dp, color.copy(alpha = 0.18f), RoundedCornerShape(12.dp))
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            text = value.toString(),
            style = MaterialTheme.typography.titleMedium,
            color = color,
            fontWeight = FontWeight.Bold,
        )
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
        )
    }
}

@Composable
private fun ResultCard(
    result: QuickSaveResult,
    onOpen: (String) -> Unit,
    onOpenJob: (Long) -> Unit,
) {
    val openUrl = result.resolvedUrl.ifBlank { result.originalUrl }
    val color = statusColor(result.status)
    val queuedJob = result.jobId?.takeIf { result.status == "queued" }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, color.copy(alpha = 0.26f), RoundedCornerShape(18.dp))
            .clickable(enabled = queuedJob != null || openUrl.isNotBlank()) {
                if (queuedJob != null) onOpenJob(queuedJob) else onOpen(openUrl)
            }
            .padding(14.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        NetworkImage(
            url = result.coverUrl,
            contentDescription = result.title,
            kind = ThumbKind.Small,
            modifier = Modifier
                .width(66.dp)
                .height(86.dp)
                .clip(RoundedCornerShape(10.dp)),
        )
        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                StatusBadge(result.status, statusText(result.status))
                PlatformBadge(result.platform, result.platformLabel.ifBlank { platformLabel(result.platform) })
                Spacer(modifier = Modifier.weight(1f))
                Column(horizontalAlignment = Alignment.End) {
                    formatResultTime(result.createdAt)?.let { time ->
                        Text(
                            text = time,
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                        )
                    }
                    result.account?.nickname?.takeIf { it.isNotBlank() }?.let {
                        Text(
                            text = it,
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
            Text(
                text = result.title.ifBlank {
                    when {
                        result.authorName.isNotBlank() -> "${result.authorName} 的笔记"
                        result.noteId.isNotBlank() -> "笔记 ${result.noteId}"
                        else -> "已识别链接"
                    }
                },
                style = MaterialTheme.typography.titleMedium,
                color = TextPrimary,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (result.authorName.isNotBlank()) {
                Text(
                    text = "作者 · ${result.authorName}",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextSecondary,
                )
            }
            Text(
                text = if (queuedJob != null) {
                    if (result.progress in 1..99) "处理中 ${result.progress}%" else "已入队 · 点击查看采集进度"
                } else {
                    result.message.ifBlank { statusText(result.status) }
                },
                style = MaterialTheme.typography.labelSmall,
                color = color,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (queuedJob != null && result.progress in 1..99) {
                androidx.compose.material3.LinearProgressIndicator(
                    progress = { result.progress / 100f },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(4.dp)
                        .clip(CircleShape),
                    color = color,
                    trackColor = Color(0xFF1B2A42),
                )
            }
            if (openUrl.isNotBlank() && queuedJob == null) {
                Text(
                    text = openUrl,
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

private fun formatResultTime(value: String): String? {
    if (value.length < 16) return null
    return value.take(16).replace("T", " ").substring(5).replace("-", ".")
}

private fun statusText(status: String): String = when (status) {
    "saved" -> "已保存"
    "exists" -> "已存在"
    "queued" -> "已入队"
    "resolved" -> "已解析"
    "unsupported" -> "不支持"
    "error" -> "失败"
    else -> status
}
