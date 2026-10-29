package com.shequn.quicksave.ui.library

import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.NoteAsset
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
import com.shequn.quicksave.ui.components.EmptyState
import com.shequn.quicksave.ui.components.NetworkImage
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

@Composable
fun QuickProcessRoute(
    container: AppContainer,
    noteId: Long,
    onBack: () -> Unit,
) {
    val viewModel: QuickProcessViewModel = viewModel(
        key = "process-$noteId",
        factory = containerFactory<QuickProcessViewModel>(container) {
            QuickProcessViewModel(it.repository, noteId)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    QuickProcessScreen(
        state = state,
        onBack = onBack,
        onRetry = viewModel::load,
        onKeep = viewModel::keepCurrent,
        onDelete = viewModel::deleteCurrent,
        onUndo = viewModel::undo,
        onCommit = viewModel::commit,
        onDeleteNote = viewModel::deleteNote,
        onConsumeMessage = viewModel::consumeMessage,
        onConsumeError = viewModel::consumeError,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun QuickProcessScreen(
    state: QuickProcessUiState,
    onBack: () -> Unit,
    onRetry: () -> Unit,
    onKeep: () -> Unit,
    onDelete: () -> Unit,
    onUndo: () -> Unit,
    onCommit: () -> Unit,
    onDeleteNote: () -> Unit,
    onConsumeMessage: () -> Unit,
    onConsumeError: () -> Unit,
) {
    val context = LocalContext.current
    var confirmNote by remember { mutableStateOf(false) }
    var confirmLeave by remember { mutableStateOf(false) }

    val requestBack = {
        if (state.deleteIds.isNotEmpty()) confirmLeave = true else onBack()
    }

    BackHandler(enabled = !state.finished) { requestBack() }

    LaunchedEffect(state.message) {
        state.message?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            onConsumeMessage()
        }
    }
    LaunchedEffect(state.error) {
        if (!state.error.isNullOrBlank()) {
            Toast.makeText(context, state.error, Toast.LENGTH_SHORT).show()
            onConsumeError()
        }
    }
    LaunchedEffect(state.finished) {
        if (state.finished) onBack()
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = {
                    Text("图片处理", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                },
                navigationIcon = {
                    TextButton(onClick = requestBack) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                actions = {
                    if (!state.loading && state.images.isNotEmpty()) {
                        TextButton(
                            onClick = { confirmNote = true },
                            enabled = !state.busy,
                        ) { Text("整篇删除", style = MaterialTheme.typography.labelLarge, color = Danger) }
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            when {
                state.loading -> CenterLoading(Modifier.padding(top = 70.dp))
                state.note == null -> EmptyState(
                    title = "笔记加载失败",
                    description = state.error ?: "请稍后重试",
                    modifier = Modifier.clickable(onClick = onRetry),
                )
                state.images.isEmpty() -> EmptyState(
                    title = "没有可处理的图片",
                    description = "这篇笔记还没有图片素材。",
                )
                else -> Column(modifier = Modifier.fillMaxSize()) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 20.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Text(
                            text = state.note?.title?.ifBlank { "无标题内容" } ?: "无标题内容",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Text(
                            text = "待处理 ${state.pending.size} · 已处理 ${state.processed} · 待删除 ${state.deleteIds.size}",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                        )
                    }

                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .weight(1f)
                            .padding(horizontal = 20.dp, vertical = 10.dp)
                            .clip(RoundedCornerShape(20.dp))
                            .background(PanelRaised)
                            .border(1.dp, Line.copy(alpha = 0.8f), RoundedCornerShape(20.dp)),
                    ) {
                        val current = state.current
                        if (current != null) {
                            NetworkImage(
                                url = current.url,
                                contentDescription = state.note?.title,
                                kind = ThumbKind.Detail,
                                modifier = Modifier.fillMaxSize(),
                            )
                            Text(
                                text = "第 ${state.images.indexOfFirst { it.id == current.id } + 1} / ${state.images.size} 张",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextPrimary,
                                modifier = Modifier
                                    .align(Alignment.TopEnd)
                                    .padding(10.dp)
                                    .clip(CircleShape)
                                    .background(Color(0xAA0A101C))
                                    .padding(horizontal = 8.dp, vertical = 3.dp),
                            )
                        } else {
                            Column(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(24.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.Center,
                            ) {
                                Text(
                                    text = "全部处理完成",
                                    style = MaterialTheme.typography.headlineSmall,
                                    color = TextPrimary,
                                )
                                Text(
                                    text = "待删除 ${state.deleteIds.size} 张 · 保留 ${state.keptCount} 张",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = TextMuted,
                                    modifier = Modifier.padding(top = 8.dp),
                                )
                                Text(
                                    text = if (state.deleteIds.isEmpty()) {
                                        "退出即可，未修改任何图片。"
                                    } else {
                                        "点下方「提交」后删除生效。"
                                    },
                                    style = MaterialTheme.typography.labelSmall,
                                    color = TextMuted,
                                    textAlign = TextAlign.Center,
                                    modifier = Modifier.padding(top = 4.dp),
                                )
                            }
                        }
                    }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState())
                            .padding(horizontal = 20.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        state.images.forEach { asset ->
                            ThumbCell(
                                asset = asset,
                                decision = state.decisions[asset.id],
                                current = asset.id == state.current?.id,
                            )
                        }
                    }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceEvenly,
                    ) {
                        RoundAction(
                            symbol = "撤",
                            label = "撤销",
                            color = Warning,
                            enabled = state.history.isNotEmpty() && !state.busy,
                            onClick = onUndo,
                        )
                        if (state.current != null) {
                            RoundAction(
                                symbol = "留",
                                label = "保留",
                                color = AccentMint,
                                enabled = !state.busy,
                                onClick = onKeep,
                            )
                            RoundAction(
                                symbol = "删",
                                label = "删除",
                                color = Danger,
                                enabled = !state.busy,
                                onClick = onDelete,
                            )
                        } else {
                            RoundAction(
                                symbol = "交",
                                label = "提交",
                                color = PrimaryBlue,
                                enabled = !state.busy,
                                onClick = onCommit,
                            )
                        }
                    }
                }
            }
        }
    }

    if (confirmNote) {
        AlertDialog(
            onDismissRequest = { if (!state.busy) confirmNote = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("删除整篇笔记？") },
            text = { Text("笔记及其全部图片会进入回收站，可在任务中心的回收站里恢复。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmNote = false
                        onDeleteNote()
                    },
                    enabled = !state.busy,
                ) { Text("删除", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { confirmNote = false }) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    if (confirmLeave) {
        AlertDialog(
            onDismissRequest = { confirmLeave = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("还有 ${state.deleteIds.size} 张待删除") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("提交后删除生效；放弃则本次标记全部作废。")
                    TextButton(
                        onClick = {
                            confirmLeave = false
                            onBack()
                        },
                        modifier = Modifier.padding(0.dp),
                    ) { Text("放弃修改并退出", color = TextMuted) }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmLeave = false
                        onCommit()
                    },
                    enabled = !state.busy,
                ) { Text("提交并退出", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { confirmLeave = false }) {
                    Text("继续处理", color = TextPrimary)
                }
            },
        )
    }
}

@Composable
private fun ThumbCell(
    asset: NoteAsset,
    decision: ProcessDecision?,
    current: Boolean,
) {
    Box(
        modifier = Modifier
            .size(60.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(Panel)
            .border(
                width = if (current) 2.dp else 1.dp,
                color = if (current) PrimaryBlue else Line.copy(alpha = 0.7f),
                shape = RoundedCornerShape(10.dp),
            ),
    ) {
        NetworkImage(
            url = asset.url,
            contentDescription = null,
            kind = ThumbKind.List,
            modifier = Modifier.fillMaxSize(),
        )
        if (decision != null) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color(0x550A101C)),
            )
            Text(
                text = if (decision == ProcessDecision.KEEP) "保留" else "删除",
                style = MaterialTheme.typography.labelSmall,
                color = Color(0xFF04101F),
                modifier = Modifier
                    .align(Alignment.Center)
                    .clip(RoundedCornerShape(6.dp))
                    .background(
                        if (decision == ProcessDecision.KEEP) AccentMint else Danger,
                    )
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            )
        }
    }
}

@Composable
private fun RoundAction(
    symbol: String,
    label: String,
    color: Color,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Box(
            modifier = Modifier
                .size(58.dp)
                .clip(CircleShape)
                .background(if (enabled) color else PanelRaised)
                .clickable(enabled = enabled, onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = symbol,
                style = MaterialTheme.typography.titleLarge,
                color = if (enabled) Color(0xFF04101F) else TextMuted,
            )
        }
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = if (enabled) TextSecondary else TextMuted,
        )
    }
}
