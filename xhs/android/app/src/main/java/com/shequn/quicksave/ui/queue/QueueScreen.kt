package com.shequn.quicksave.ui.queue

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.CrawlJob
import com.shequn.quicksave.data.PlatformJob
import com.shequn.quicksave.data.TrashItem
import com.shequn.quicksave.data.platformLabel
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
import com.shequn.quicksave.ui.components.EmptyState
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
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary
import com.shequn.quicksave.ui.theme.Warning
import kotlinx.coroutines.delay



@Composable
fun QueueRoute(
    container: AppContainer,
    onOpenJob: (String, Long) -> Unit,
    onOpenNote: (Long) -> Unit,
) {
    val viewModel: QueueViewModel = viewModel(
        factory = containerFactory<QueueViewModel>(container) { QueueViewModel(it.repository) },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = androidx.compose.ui.platform.LocalContext.current

    LaunchedEffect(Unit) {
        while (true) {
            delay(3000)
            if (state.tab == 0) {
                viewModel.refresh(silent = true)
            }
        }
    }

    LaunchedEffect(state.items) {
        state.items.take(12).forEach { entry ->
            if (entry.job.coverUrl.isNotBlank()) {
                com.shequn.quicksave.ui.components.preloadThumbnail(
                    context,
                    entry.job.coverUrl,
                    ThumbKind.Small,
                )
            }
        }
    }

    QueueScreen(
        state = state,
        onRefresh = {
            if (state.tab == 0) viewModel.refresh() else viewModel.loadTrash()
        },
        onOpenJob = onOpenJob,
        onOpenNote = onOpenNote,
        onSelectTab = viewModel::selectTab,
        onSelectTrashKind = viewModel::selectTrashKind,
        onRestore = viewModel::restore,
        onPurge = viewModel::purge,
        onClearTrash = viewModel::clearTrash,
        onRetryJob = viewModel::retryJob,
        onRetryAllFailed = viewModel::retryAllFailed,
    )
}

@Composable
private fun QueueScreen(
    state: QueueUiState,
    onRefresh: () -> Unit,
    onOpenJob: (String, Long) -> Unit,
    onOpenNote: (Long) -> Unit,
    onSelectTab: (Int) -> Unit,
    onSelectTrashKind: (String) -> Unit,
    onRestore: (TrashItem) -> Unit,
    onPurge: (TrashItem) -> Unit,
    onClearTrash: () -> Unit,
    onRetryJob: (PlatformJob) -> Unit,
    onRetryAllFailed: () -> Unit = {},
) {
    var purgeTarget by remember { mutableStateOf<TrashItem?>(null) }
    var confirmClear by remember { mutableStateOf(false) }
    AppBackground {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (state.tab == 1) {
                        TextButton(
                            onClick = { confirmClear = true },
                            enabled = !state.clearing && state.trashItems.isNotEmpty(),
                            contentPadding = PaddingValues(0.dp),
                        ) {
                            Text(
                                text = if (state.clearing) "清空中" else "清空",
                                style = MaterialTheme.typography.labelLarge,
                                color = Danger,
                            )
                        }
                        Spacer(modifier = Modifier.size(14.dp))
                    }
                    TextButton(onClick = onRefresh, contentPadding = PaddingValues(0.dp)) {
                        Text("刷新", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                }
            }
            item {
                Column {
                    Text(
                        text = "TASK CENTER",
                        style = MaterialTheme.typography.labelSmall,
                        color = AccentMint,
                    )
                    Text(
                        text = "任务中心",
                        style = MaterialTheme.typography.headlineMedium,
                        color = TextPrimary,
                        modifier = Modifier.padding(top = 4.dp),
                    )
                    Text(
                        text = "集中查看采集进度，管理回收站里的内容与图片。",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary,
                        modifier = Modifier.padding(top = 6.dp),
                    )
                }
            }
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    SegmentTab(
                        label = "采集任务",
                        selected = state.tab == 0,
                        modifier = Modifier.weight(1f),
                    ) { onSelectTab(0) }
                    SegmentTab(
                        label = "回收站",
                        selected = state.tab == 1,
                        modifier = Modifier.weight(1f),
                    ) { onSelectTab(1) }
                }
            }

            if (state.tab == 0) {
                state.error?.let { message ->
                    item {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(Danger.copy(alpha = 0.1f))
                                .border(1.dp, Danger.copy(alpha = 0.25f), RoundedCornerShape(14.dp))
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(message, style = MaterialTheme.typography.bodySmall, color = Danger)
                        }
                    }
                }
                state.failedSummary?.let { summary ->
                    item(key = "failed-summary") {
                        FailedSummaryBar(
                            summary = summary,
                            retrying = state.batchRetrying,
                            onRetryAll = onRetryAllFailed,
                        )
                    }
                }
                state.message?.let { message ->
                    item(key = "queue-message") {
                        Text(
                            message,
                            style = MaterialTheme.typography.bodySmall,
                            color = AccentMint,
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(AccentMint.copy(alpha = 0.08f))
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                        )
                    }
                }
                if (state.loading && state.items.isEmpty()) {
                    item { CenterLoading() }
                } else if (state.items.isEmpty()) {
                    item {
                        EmptyState(
                            title = "队列还是空的",
                            description = "在链接速存里粘贴 X 或 Instagram 链接，提交后就会出现在这里。",
                        )
                    }
                } else {
                    items(state.items, key = { "${it.platform}-${it.job.id}" }) { entry ->
                        JobCard(
                            entry = entry,
                            retrying = state.retryingKey == "${entry.platform}-${entry.job.id}",
                            onClick = {
                                val noteId = entry.job.noteDbId
                                if (noteId != null && noteId > 0) {
                                    onOpenNote(noteId)
                                } else {
                                    onOpenJob(entry.platform, entry.job.id)
                                }
                            },
                            onRetry = { onRetryJob(entry) },
                        )
                    }
                }
            } else {
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        SegmentTab("动态", state.trashKind == "note") { onSelectTrashKind("note") }
                        SegmentTab("图片", state.trashKind == "asset") { onSelectTrashKind("asset") }
                    }
                }
                state.trashError?.let { message ->
                    item {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(Danger.copy(alpha = 0.1f))
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                        ) {
                            Text(message, style = MaterialTheme.typography.bodySmall, color = Danger)
                        }
                    }
                }
                if (state.trashLoading && state.trashItems.isEmpty()) {
                    item { CenterLoading() }
                } else if (state.trashItems.isEmpty()) {
                    item {
                        EmptyState(
                            title = "回收站是空的",
                            description = "管理员在内容详情里删除动态或图片后，会先进入这里，可随时恢复。",
                        )
                    }
                } else {
                    items(state.trashItems, key = { "${it.kind}-${it.id}" }) { item ->
                        TrashCard(
                            item = item,
                            restoring = state.restoringId == item.id,
                            purging = state.purgingId == item.id,
                            onRestore = { onRestore(item) },
                            onPurge = { purgeTarget = item },
                        )
                    }
                }
            }
        }
    }

    purgeTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { purgeTarget = null },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("彻底删除？") },
            text = { Text("删除后无法恢复，相关图片与本地文件会一并清理。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        val pending = target
                        purgeTarget = null
                        onPurge(pending)
                    },
                ) { Text("彻底删除", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { purgeTarget = null }) { Text("取消", color = TextMuted) }
            },
        )
    }

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("清空回收站？") },
            text = { Text("回收站中的全部动态与图片会被彻底删除，无法恢复。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmClear = false
                        onClearTrash()
                    },
                ) { Text("清空", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { confirmClear = false }) { Text("取消", color = TextMuted) }
            },
        )
    }
}

@Composable
private fun SegmentTab(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(if (selected) PrimaryBlue.copy(alpha = 0.2f) else Panel)
            .border(
                1.dp,
                if (selected) PrimaryBlue.copy(alpha = 0.55f) else Line,
                RoundedCornerShape(12.dp),
            )
            .clickable(onClick = onClick)
            .padding(vertical = 10.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelLarge,
            color = if (selected) TextPrimary else TextMuted,
        )
    }
}

@Composable
private fun TrashCard(
    item: TrashItem,
    restoring: Boolean,
    purging: Boolean,
    onRestore: () -> Unit,
    onPurge: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(Panel)
            .border(1.dp, Line, RoundedCornerShape(16.dp))
            .padding(12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (item.kind == "asset" && item.url.isNotBlank()) {
            NetworkImage(
                url = item.url,
                contentDescription = item.noteTitle,
                kind = ThumbKind.Small,
                modifier = Modifier
                    .size(58.dp)
                    .clip(RoundedCornerShape(10.dp)),
            )
        } else {
            Box(
                modifier = Modifier
                    .size(58.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(Color(0xFF17243A)),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = if (item.kind == "note") "动" else "图",
                    style = MaterialTheme.typography.titleMedium,
                    color = PrimaryBlue,
                )
            }
        }
        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                if (item.platform.isNotBlank()) {
                    PlatformBadge(item.platform, platformLabel(item.platform))
                }
                Text(
                    text = if (item.kind == "note") "${item.assetCount} 个媒体" else "图片",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                )
            }
            Text(
                text = if (item.kind == "note") {
                    item.title.ifBlank { "无标题动态" }
                } else {
                    item.noteTitle.ifBlank { "图片资产" }
                },
                style = MaterialTheme.typography.titleMedium,
                color = TextPrimary,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = "删除于 ${item.deletedAt.take(19).replace('T', ' ')}",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
            )
        }
        Column(horizontalAlignment = Alignment.End) {
            TextButton(onClick = onRestore, enabled = !restoring && !purging) {
                Text(
                    text = if (restoring) "恢复中" else "恢复",
                    style = MaterialTheme.typography.labelLarge,
                    color = AccentMint,
                )
            }
            TextButton(onClick = onPurge, enabled = !restoring && !purging) {
                Text(
                    text = if (purging) "删除中" else "彻底删除",
                    style = MaterialTheme.typography.labelSmall,
                    color = Danger,
                )
            }
        }
    }
}

@Composable
private fun JobCard(
    entry: PlatformJob,
    retrying: Boolean,
    onClick: () -> Unit,
    onRetry: () -> Unit,
) {
    val job = entry.job
    val color = jobStatusColor(job.status)
    val showRetry = canRetryJob(entry.platform, job, allowForce = false)
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, color.copy(alpha = 0.22f), RoundedCornerShape(18.dp))
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val displayPlatform = job.displayPlatform.ifBlank { entry.platform }
            PlatformBadge(displayPlatform, platformLabel(displayPlatform))
            StatusBadge(job.status, jobStatusText(job.status))
            Spacer(modifier = Modifier.weight(1f))
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    text = "#${job.id}",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                )
                formatJobTime(job.createdAt)?.let { time ->
                    Text(
                        text = time,
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (job.coverUrl.isNotBlank()) {
                NetworkImage(
                    url = job.coverUrl,
                    contentDescription = job.title.ifBlank { job.username },
                    kind = ThumbKind.Small,
                    modifier = Modifier
                        .size(44.dp)
                        .clip(RoundedCornerShape(10.dp)),
                )
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = job.username.ifBlank { "链接任务" },
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (job.imageCount > 0) {
                    Text(
                        text = "图文 · ${job.imageCount} 张图片",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
            }
        }
        LinearProgressIndicator(
            progress = { job.progress },
            modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(CircleShape),
            color = color,
            trackColor = Color(0xFF1B2A42),
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            ProgressStat("成功", job.succeeded, AccentMint)
            ProgressStat("失败", job.failed, Danger)
            ProgressStat("跳过", job.skipped, Warning)
            Spacer(modifier = Modifier.weight(1f))
            Text(
                text = "${job.processed}/${job.total}",
                style = MaterialTheme.typography.labelSmall,
                color = TextSecondary,
            )
        }
        if (job.error.isNotBlank()) {
            Text(
                text = job.error,
                style = MaterialTheme.typography.labelSmall,
                color = Danger,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (showRetry) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
            ) {
                TextButton(
                    onClick = onRetry,
                    enabled = !retrying,
                    contentPadding = PaddingValues(0.dp),
                ) {
                    Text(
                        text = when {
                            retrying -> "重试中"
                            job.status == "pending" || job.status == "running" -> "强制重试"
                            job.failed > 0 -> "重试失败"
                            else -> "重试"
                        },
                        style = MaterialTheme.typography.labelLarge,
                        color = PrimaryBlue,
                    )
                }
            }
        }
    }
}

private fun canRetryJob(platform: String, job: CrawlJob, allowForce: Boolean = false): Boolean {
    return when (platform) {
        "quick" -> job.status == "failed" || job.status == "cancelled" || job.status == "exhausted"
        else -> when {
            job.status == "completed" -> false
            job.status == "pending" || job.status == "running" -> allowForce
            else -> job.status == "failed" ||
                job.status == "cancelled" ||
                job.status == "partial" ||
                job.failed > 0
        }
    }
}

private fun formatJobTime(value: String?): String? {
    if (value.isNullOrBlank() || value.length < 16) return null
    return value.take(19).replace("T", " ").substring(5).replace("-", ".")
}

@Composable
private fun ProgressStat(label: String, value: Int, color: Color) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp),
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(color),
        )
        Text(
            text = "$label $value",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
        )
    }
}

@Composable
fun JobDetailRoute(
    container: AppContainer,
    platform: String,
    jobId: Long,
    onBack: () -> Unit,
    onOpenNote: (Long) -> Unit,
) {
    val viewModel: JobDetailViewModel = viewModel(
        factory = containerFactory<JobDetailViewModel>(container) {
            JobDetailViewModel(it.repository, platform, jobId)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) {
        while (true) {
            delay(3000)
            if (state.job?.active == true) {
                viewModel.refresh(silent = true)
            }
        }
    }

    JobDetailScreen(
        platform = platform,
        state = state,
        onBack = onBack,
        onRefresh = { viewModel.refresh() },
        onOpenNote = onOpenNote,
        onRetry = viewModel::retry,
    )
}

@Composable
private fun JobDetailScreen(
    platform: String,
    state: JobDetailUiState,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
    onOpenNote: (Long) -> Unit,
    onRetry: () -> Unit,
) {
    val job = state.job
    AppBackground {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (job != null && canRetryJob(platform, job, allowForce = true)) {
                        TextButton(
                            onClick = onRetry,
                            enabled = !state.retrying,
                            contentPadding = PaddingValues(0.dp),
                        ) {
                            Text(
                                text = when {
                                    state.retrying -> "重试中"
                                    job.status == "pending" || job.status == "running" -> "强制重试"
                                    job.failed > 0 -> "重试失败"
                                    else -> "重试"
                                },
                                style = MaterialTheme.typography.labelLarge,
                                color = PrimaryBlue,
                            )
                        }
                        Spacer(modifier = Modifier.size(14.dp))
                    }
                    TextButton(onClick = onRefresh, contentPadding = PaddingValues(0.dp)) {
                        Text("刷新", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                }
            }

            if (state.error != null) {
                item {
                    Text(
                        text = state.error,
                        style = MaterialTheme.typography.bodySmall,
                        color = Danger,
                    )
                }
            }

            if (job == null) {
                item { CenterLoading() }
            } else {
                val color = jobStatusColor(job.status)
                item {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(20.dp))
                            .background(Panel)
                            .border(1.dp, Line, RoundedCornerShape(20.dp))
                            .padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            val displayPlatform = job.displayPlatform.ifBlank { platform }
                            PlatformBadge(displayPlatform, platformLabel(displayPlatform))
                            StatusBadge(job.status, jobStatusText(job.status))
                            Spacer(modifier = Modifier.weight(1f))
                            Text("#${job.id}", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                        }
                        Text(
                            text = job.username.ifBlank { "链接任务" },
                            style = MaterialTheme.typography.headlineSmall,
                            color = TextPrimary,
                        )
                        LinearProgressIndicator(
                            progress = { job.progress },
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(8.dp)
                                .clip(CircleShape),
                            color = color,
                            trackColor = Color(0xFF1B2A42),
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            ProgressStat("成功", job.succeeded, AccentMint)
                            ProgressStat("失败", job.failed, Danger)
                            ProgressStat("跳过", job.skipped, Warning)
                            Spacer(modifier = Modifier.weight(1f))
                            Text(
                                text = "${job.processed}/${job.total}",
                                style = MaterialTheme.typography.labelLarge,
                                color = TextPrimary,
                                fontWeight = FontWeight.Bold,
                            )
                        }
                        if (job.error.isNotBlank()) {
                            Text(job.error, style = MaterialTheme.typography.bodySmall, color = Danger)
                        }
                        Text(
                            text = "创建 ${job.createdAt.orEmpty().replace('T', ' ')}",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                        )
                    }
                }

                if (job.items.isNullOrEmpty()) {
                    item {
                        Text(
                            text = if (job.active) "任务正在抓取，稍后会自动刷新。" else "该任务没有明细记录。",
                            style = MaterialTheme.typography.bodySmall,
                            color = TextMuted,
                        )
                    }
                } else {
                    items(job.items, key = { it.id }) { item ->
                        val openNote = item.noteId?.takeIf { it > 0 }
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(Color(0xFF101B2C))
                                .border(1.dp, Line, RoundedCornerShape(14.dp))
                                .then(
                                    if (openNote != null) {
                                        Modifier.clickable { onOpenNote(openNote) }
                                    } else {
                                        Modifier
                                    },
                                )
                                .padding(12.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                StatusBadge(item.status, itemStatusText(item.status))
                                Spacer(modifier = Modifier.weight(1f))
                                if (item.noteId != null && item.noteId > 0) {
                                    TextButton(
                                        onClick = { onOpenNote(item.noteId) },
                                        contentPadding = PaddingValues(0.dp),
                                    ) {
                                        Text("查看", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                                    }
                                }
                            }
                            Text(
                                text = item.url.ifBlank { "#${item.shortcode}" },
                                style = MaterialTheme.typography.labelSmall,
                                color = TextSecondary,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                            if (item.error.isNotBlank()) {
                                Text(
                                    text = item.error,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Danger,
                                    maxLines = 3,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun jobStatusText(status: String): String = when (status) {
    "pending" -> "排队中"
    "running" -> "抓取中"
    "completed" -> "已完成"
    "partial" -> "部分完成"
    "failed" -> "失败"
    "cancelled" -> "已取消"
    else -> status
}

private fun itemStatusText(status: String): String = when (status) {
    "pending" -> "等待"
    "running" -> "处理中"
    "success" -> "成功"
    "skipped" -> "已存在"
    "failed" -> "失败"
    else -> status
}

@Composable
private fun FailedSummaryBar(
    summary: com.shequn.quicksave.data.FailedJobsSummary,
    retrying: Boolean,
    onRetryAll: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(Danger.copy(alpha = 0.08f))
            .border(1.dp, Danger.copy(alpha = 0.25f), RoundedCornerShape(14.dp))
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "失败任务 " + summary.retryable + " 条",
                style = MaterialTheme.typography.titleSmall,
                color = Danger,
                modifier = Modifier.weight(1f),
            )
            TextButton(enabled = !retrying, onClick = onRetryAll) {
                Text(if (retrying) "重试中…" else "一键重试", color = PrimaryBlue)
            }
        }
        summary.groups.take(2).forEach { group ->
            Text(
                "· " + group.error.take(60) + " × " + group.count,
                style = MaterialTheme.typography.labelSmall,
                color = TextSecondary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (summary.total > 50) {
            Text(
                "单次最多重试 50 条，可多次点击继续",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
            )
        }
    }
}

private fun jobStatusColor(status: String): Color = when (status) {
    "completed" -> AccentMint
    "partial" -> Warning
    "failed", "cancelled" -> Danger
    "running", "pending" -> PrimaryBlue
    else -> statusColor(status)
}
