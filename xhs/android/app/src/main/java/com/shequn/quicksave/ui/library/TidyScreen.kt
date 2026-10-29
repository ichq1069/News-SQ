package com.shequn.quicksave.ui.library

import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.data.WallAsset
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
import com.shequn.quicksave.ui.components.EmptyState
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.ui.components.preloadThumbnail
import com.shequn.quicksave.ui.containerFactory
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.PanelRaised
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary
import com.shequn.quicksave.ui.theme.Warning
import kotlinx.coroutines.delay

@Composable
fun TidyRoute(
    container: AppContainer,
    onBack: () -> Unit,
) {
    val viewModel: TidyViewModel = viewModel(
        factory = containerFactory<TidyViewModel>(container) {
            TidyViewModel(it.repository, it.tidyPreferences)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    TidyScreen(
        state = state,
        onBack = onBack,
        onSkip = viewModel::skip,
        onQueueDelete = viewModel::queueCurrent,
        onUndo = viewModel::undo,
        onRemovePending = viewModel::removePending,
        onClearPending = viewModel::clearPending,
        onCommitPending = viewModel::commitPending,
        onResetSkipped = viewModel::resetSkipped,
        onRetry = { viewModel.load(reset = true) },
        onConsumeMessage = viewModel::consumeMessage,
        onConsumeError = viewModel::consumeError,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TidyScreen(
    state: TidyUiState,
    onBack: () -> Unit,
    onSkip: () -> Unit,
    onQueueDelete: () -> Unit,
    onUndo: () -> Unit,
    onRemovePending: (Long) -> Unit,
    onClearPending: () -> Unit,
    onCommitPending: () -> Unit,
    onResetSkipped: () -> Unit,
    onRetry: () -> Unit,
    onConsumeMessage: () -> Unit,
    onConsumeError: () -> Unit,
) {
    val context = LocalContext.current
    var exitConfirm by remember { mutableStateOf(false) }
    val requestExit = {
        if (state.pending.isNotEmpty()) {
            exitConfirm = true
        } else {
            onBack()
        }
    }

    BackHandler { requestExit() }

    LaunchedEffect(state.message) {
        state.message?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            onConsumeMessage()
        }
    }
    LaunchedEffect(state.error, state.pending.isNotEmpty(), state.items.isNotEmpty()) {
        val error = state.error
        if (!error.isNullOrBlank() && (state.items.isNotEmpty() || state.pending.isNotEmpty())) {
            Toast.makeText(context, error, Toast.LENGTH_SHORT).show()
            onConsumeError()
        }
    }
    LaunchedEffect(state.current?.id, state.upcoming.joinToString(",") { it.id.toString() }) {
        state.current?.let { preloadThumbnail(context, it.url, ThumbKind.Cover) }
        state.upcoming.forEach { preloadThumbnail(context, it.url, ThumbKind.List) }
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = { Text("整理", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
                navigationIcon = {
                    TextButton(onClick = requestExit) {
                        Text("返回", style = MaterialTheme.typography.labelLarge, color = TextSecondary)
                    }
                },
                actions = {
                    TextButton(
                        onClick = onUndo,
                        enabled = state.pending.isNotEmpty() && !state.busy,
                    ) {
                        Text(
                            "撤销",
                            style = MaterialTheme.typography.labelLarge,
                            color = if (state.pending.isNotEmpty() && !state.busy) Warning else TextMuted,
                        )
                    }
                    TextButton(
                        onClick = onQueueDelete,
                        enabled = state.current != null && !state.busy,
                    ) {
                        Text(
                            "删除",
                            style = MaterialTheme.typography.labelLarge,
                            color = if (state.current != null && !state.busy) Danger else TextMuted,
                        )
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            when {
                state.loading -> CenterLoading(Modifier.padding(top = 70.dp))
                state.items.isEmpty() && !state.error.isNullOrBlank() -> EmptyState(
                    title = "整理加载失败",
                    description = state.error,
                    modifier = Modifier
                        .padding(horizontal = 20.dp)
                        .clickable(onClick = onRetry),
                )
                state.items.isEmpty() && !state.hasMore -> Column(
                    modifier = Modifier.fillMaxSize(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    EmptyState(
                        title = "没有可整理的图片",
                        description = "保存内容后，笔记里的图片会出现在这里。跳过过的图片已自动隐藏。",
                    )
                    if (state.skippedCount > 0) {
                        TextButton(onClick = onResetSkipped) {
                            Text("恢复已跳过（${state.skippedCount}）", color = PrimaryBlue)
                        }
                    }
                }
                state.finished -> FinishedView(
                    state = state,
                    onRemovePending = onRemovePending,
                    onClearPending = onClearPending,
                    onCommitPending = onCommitPending,
                    onResetSkipped = onResetSkipped,
                    onBack = onBack,
                )
                state.current == null -> CenterLoading(Modifier.padding(top = 70.dp))
                else -> {
                    val current = state.current
                    if (current != null) {
                        Column(
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(horizontal = 20.dp),
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(bottom = 6.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                Text(
                                    text = "第 ${state.reviewed + 1} 张 · 已处理 ${state.reviewed}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = TextMuted,
                                )
                                Text(
                                    text = "待删除 ${state.pending.size}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (state.pending.isNotEmpty()) Danger else TextMuted,
                                )
                            }
                            Text(
                                text = current.title.ifBlank { "无标题内容" },
                                style = MaterialTheme.typography.bodySmall,
                                color = TextSecondary,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.padding(bottom = 10.dp),
                            )
                            SwipeCard(
                                assetId = current.id,
                                url = current.url,
                                title = current.title,
                                onSkip = onSkip,
                                onQueueDelete = onQueueDelete,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .weight(1f),
                            )
                            UpcomingPreview(upcoming = state.upcoming)
                            Text(
                                text = "左滑跳过 · 右上滑入待删除",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                                textAlign = TextAlign.Center,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(top = 4.dp, bottom = 12.dp),
                            )
                        }
                    }
                }
            }
        }
    }

    if (exitConfirm) {
        AlertDialog(
            onDismissRequest = { exitConfirm = false },
            title = { Text("放弃待删除？") },
            text = { Text("还有 ${state.pending.size} 张图片待在待删除区，退出后不会删除。") },
            confirmButton = {
                TextButton(onClick = {
                    exitConfirm = false
                    onBack()
                }) { Text("放弃并退出", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { exitConfirm = false }) { Text("继续整理") }
            },
        )
    }
}

@Composable
private fun UpcomingPreview(upcoming: List<WallAsset>) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = if (upcoming.isEmpty()) "没有下一张了" else "接下来",
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            modifier = Modifier.width(64.dp),
        )
        if (upcoming.isEmpty()) {
            Text(
                text = "当前是本组最后一张",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
            )
        } else {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                upcoming.forEach { asset ->
                    Box(
                        modifier = Modifier
                            .size(52.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(PanelRaised)
                            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(10.dp)),
                    ) {
                        NetworkImage(
                            url = asset.url,
                            contentDescription = asset.title,
                            kind = ThumbKind.Small,
                            modifier = Modifier.fillMaxSize(),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun SwipeCard(
    assetId: Long,
    url: String,
    title: String,
    onSkip: () -> Unit,
    onQueueDelete: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val threshold = with(LocalDensity.current) { 56.dp.toPx() }
    val haptic = LocalHapticFeedback.current
    val shape = RoundedCornerShape(20.dp)
    var dragX by remember(assetId) { mutableStateOf(0f) }
    var dragY by remember(assetId) { mutableStateOf(0f) }
    var dragging by remember(assetId) { mutableStateOf(false) }
    var exitDirection by remember(assetId) { mutableStateOf(0) }
    var size by remember(assetId) { mutableStateOf(IntSize.Zero) }

    val width = size.width.coerceAtLeast(1).toFloat()
    val height = size.height.coerceAtLeast(1).toFloat()
    val targetX = when {
        exitDirection < 0 -> -width * 1.3f
        exitDirection > 0 -> width * 1.3f
        dragging -> dragX
        else -> 0f
    }
    val targetY = when {
        exitDirection < 0 -> -height * 0.1f
        exitDirection > 0 -> -height * 0.2f
        dragging -> dragY
        else -> 0f
    }
    val offsetX by animateFloatAsState(
        targetValue = targetX,
        animationSpec = when {
            dragging -> snap()
            exitDirection != 0 -> tween(170)
            else -> spring(stiffness = Spring.StiffnessMediumLow)
        },
        label = "tidyOffsetX",
    )
    val offsetY by animateFloatAsState(
        targetValue = targetY,
        animationSpec = when {
            dragging -> snap()
            exitDirection != 0 -> tween(170)
            else -> spring(stiffness = Spring.StiffnessMediumLow)
        },
        label = "tidyOffsetY",
    )
    val skipProgress = (-offsetX / threshold).coerceIn(0f, 1f)
    val deleteProgress = (offsetX / threshold).coerceIn(0f, 1f)

    LaunchedEffect(exitDirection) {
        if (exitDirection != 0) {
            delay(150)
            if (exitDirection < 0) onSkip() else onQueueDelete()
        }
    }

    Box(modifier = modifier.padding(bottom = 4.dp)) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .clip(shape)
                .background(Color(0xFF0E1728)),
            contentAlignment = Alignment.CenterStart,
        ) {
            Text(
                text = "← 跳过",
                style = MaterialTheme.typography.titleMedium,
                color = Color.White.copy(alpha = 0.35f + skipProgress * 0.65f),
                modifier = Modifier.padding(start = 28.dp),
            )
            Text(
                text = "放入待删除 →",
                style = MaterialTheme.typography.titleMedium,
                color = Color.White.copy(alpha = 0.35f + deleteProgress * 0.65f),
                modifier = Modifier
                    .align(Alignment.CenterEnd)
                    .padding(end = 28.dp),
            )
        }
        Box(
            modifier = Modifier
                .fillMaxSize()
                .onSizeChanged { size = it }
                .graphicsLayer {
                    translationX = offsetX
                    translationY = offsetY
                    rotationZ = (offsetX / (width / 12f)).coerceIn(-10f, 10f)
                }
                .clip(shape)
                .background(PanelRaised)
                .border(1.dp, Line.copy(alpha = 0.8f), shape)
                .pointerInput(assetId) {
                    var armedDirection = 0
                    detectDragGestures(
                        onDragStart = { dragging = true },
                        onDragCancel = {
                            dragging = false
                            dragX = 0f
                            dragY = 0f
                        },
                        onDragEnd = {
                            dragging = false
                            val x = dragX
                            val y = dragY
                            when {
                                x <= -threshold -> exitDirection = -1
                                x >= threshold ||
                                    (x >= threshold * 0.6f && y <= -height * 0.12f) -> exitDirection = 1
                            }
                            if (exitDirection == 0) {
                                dragX = 0f
                                dragY = 0f
                            }
                        },
                        onDrag = { change, dragAmount ->
                            change.consume()
                            dragX = (dragX + dragAmount.x).coerceIn(-width, width)
                            dragY = (dragY + dragAmount.y).coerceIn(-height * 0.6f, height * 0.6f)
                            val direction = when {
                                dragX <= -threshold -> 1
                                dragX >= threshold ||
                                    (dragX >= threshold * 0.6f && dragY <= -height * 0.12f) -> 2
                                else -> 0
                            }
                            if (direction != 0 && direction != armedDirection) {
                                armedDirection = direction
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            } else if (direction == 0) {
                                armedDirection = 0
                            }
                        },
                    )
                },
        ) {
            NetworkImage(
                url = url,
                contentDescription = title,
                kind = ThumbKind.Cover,
                modifier = Modifier.fillMaxSize(),
            )
            if (skipProgress >= 0.7f) {
                Text(
                    text = "松开跳过",
                    style = MaterialTheme.typography.labelLarge,
                    color = TextPrimary,
                    modifier = Modifier
                        .align(Alignment.Center)
                        .clip(RoundedCornerShape(10.dp))
                        .background(Color(0xAA0A101C))
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                )
            } else if (deleteProgress >= 0.7f) {
                Text(
                    text = "松开放入待删除",
                    style = MaterialTheme.typography.labelLarge,
                    color = Color.White,
                    modifier = Modifier
                        .align(Alignment.Center)
                        .clip(RoundedCornerShape(10.dp))
                        .background(Color(0xCCB3263A))
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                )
            }
        }
    }
}

@Composable
private fun FinishedView(
    state: TidyUiState,
    onRemovePending: (Long) -> Unit,
    onClearPending: () -> Unit,
    onCommitPending: () -> Unit,
    onResetSkipped: () -> Unit,
    onBack: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text(
            text = "本组整理完成",
            style = MaterialTheme.typography.headlineSmall,
            color = TextPrimary,
        )
        Text(
            text = "已跳过 ${state.skippedCount} 张 · 已删除 ${state.deletedCount} 张",
            style = MaterialTheme.typography.bodyMedium,
            color = TextMuted,
            modifier = Modifier.padding(top = 8.dp),
        )

        if (state.pending.isNotEmpty()) {
            Text(
                text = "待删除 ${state.pending.size} 张",
                style = MaterialTheme.typography.titleSmall,
                color = Danger,
                modifier = Modifier.padding(top = 20.dp, bottom = 10.dp),
            )
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.horizontalScroll(rememberScrollState()),
            ) {
                state.pending.forEach { asset ->
                    Box(
                        modifier = Modifier
                            .size(56.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(PanelRaised)
                            .border(1.dp, Line, RoundedCornerShape(10.dp))
                            .clickable { onRemovePending(asset.id) },
                    ) {
                        NetworkImage(
                            url = asset.url,
                            contentDescription = asset.title,
                            kind = ThumbKind.List,
                            modifier = Modifier.fillMaxSize(),
                        )
                        Text(
                            text = "移除",
                            style = MaterialTheme.typography.labelSmall,
                            color = Color.White,
                            modifier = Modifier
                                .align(Alignment.BottomCenter)
                                .fillMaxWidth()
                                .background(Color(0xAA0A101C))
                                .padding(vertical = 1.dp),
                            textAlign = TextAlign.Center,
                        )
                    }
                }
            }
            if (state.pending.size > 5) {
                Text(
                    text = "左右滑动查看全部，点击缩略图可移除",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
            Row(
                modifier = Modifier.padding(top = 20.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                TextButton(onClick = onClearPending, enabled = !state.busy) {
                    Text("清空待删除", color = TextSecondary)
                }
                TextButton(onClick = onCommitPending, enabled = !state.busy) {
                    Text(
                        if (state.busy) "删除中…" else "确认删除 ${state.pending.size} 张",
                        color = Danger,
                    )
                }
            }
        } else {
            Spacer(Modifier.height(16.dp))
            Text(
                text = if (state.deletedCount > 0) "删除的图片已进入回收站，可随时恢复。" else "没有待删除的图片。",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                textAlign = TextAlign.Center,
            )
            Row(
                modifier = Modifier.padding(top = 20.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (state.skippedCount > 0) {
                    TextButton(onClick = onResetSkipped) {
                        Text("恢复已跳过", color = Warning)
                    }
                }
                TextButton(onClick = onBack) { Text("返回图片库", color = PrimaryBlue) }
            }
        }
    }
}
