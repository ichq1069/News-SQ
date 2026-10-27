package com.shequn.quicksave.ui.library

import android.widget.Toast
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.PrivateAsset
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

@Composable
fun PrivateVaultRoute(container: AppContainer, onBack: () -> Unit, onOpenNote: (Long) -> Unit) {
    val viewModel: PrivateVaultViewModel = viewModel(
        factory = containerFactory<PrivateVaultViewModel>(container) {
            PrivateVaultViewModel(it.repository)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    PrivateVaultScreen(
        state = state,
        onBack = onBack,
        onOpenNote = onOpenNote,
        onLoadMore = viewModel::loadMore,
        onRetry = viewModel::retry,
        onRemove = viewModel::removeFromVault,
        onConsumeMessage = viewModel::consumeMessage,
        onConsumeError = viewModel::consumeError,
    )
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
private fun PrivateVaultScreen(
    state: PrivateVaultUiState,
    onBack: () -> Unit,
    onOpenNote: (Long) -> Unit,
    onLoadMore: () -> Unit,
    onRetry: () -> Unit,
    onRemove: (Long) -> Unit,
    onConsumeMessage: () -> Unit,
    onConsumeError: () -> Unit,
) {
    val context = LocalContext.current
    val gridState = rememberLazyGridState()
    var actionAsset by remember { mutableStateOf<PrivateAsset?>(null) }

    LaunchedEffect(state.message) {
        state.message?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            onConsumeMessage()
        }
    }
    LaunchedEffect(state.error) {
        if (!state.error.isNullOrBlank() && state.items.isNotEmpty()) {
            Toast.makeText(context, state.error, Toast.LENGTH_SHORT).show()
            onConsumeError()
        }
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = {
                    Text("私密库", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                },
                navigationIcon = {
                    TextButton(onClick = onBack) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                actions = {
                    Text(
                        text = "共 ${state.total} 张",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                        modifier = Modifier.padding(end = 16.dp),
                    )
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            Box(modifier = Modifier.fillMaxSize()) {
                when {
                    state.loading && state.items.isEmpty() -> CenterLoading(Modifier.padding(top = 70.dp))
                    state.items.isEmpty() && !state.error.isNullOrBlank() -> EmptyState(
                        title = "私密库加载失败",
                        description = state.error,
                        modifier = Modifier.clickable(onClick = onRetry),
                    )
                    state.items.isEmpty() -> EmptyState(
                        title = "私密库是空的",
                        description = "在图片墙长按图片，选择「加入私密库」即可收藏到这里。",
                    )
                    else -> LazyVerticalGrid(
                        columns = GridCells.Fixed(3),
                        state = gridState,
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 28.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        items(state.items, key = { it.id }) { asset ->
                            VaultTile(
                                asset = asset,
                                busy = state.busyId == asset.id,
                                onClick = { onOpenNote(asset.noteId) },
                                onLongClick = { actionAsset = asset },
                            )
                        }
                        if (state.items.size < state.total) {
                            item(span = { GridItemSpan(maxLineSpan) }) {
                                TextButton(onClick = onLoadMore, modifier = Modifier.fillMaxWidth()) {
                                    Text(
                                        if (state.loadingMore) "加载中…" else "加载更多",
                                        color = PrimaryBlue,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    actionAsset?.let { asset ->
        AlertDialog(
            onDismissRequest = { actionAsset = null },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextMuted,
            title = { Text("私密图片") },
            text = {
                Text(
                    text = asset.noteTitle.ifBlank { "无标题内容" },
                    style = MaterialTheme.typography.bodySmall,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        actionAsset = null
                        onRemove(asset.id)
                    },
                ) { Text("移出私密库", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { actionAsset = null }) { Text("取消", color = TextMuted) }
            },
        )
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun VaultTile(
    asset: PrivateAsset,
    busy: Boolean,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(1f)
            .clip(RoundedCornerShape(12.dp))
            .background(PanelRaised)
            .combinedClickable(onClick = onClick, onLongClick = onLongClick),
    ) {
        NetworkImage(
            url = asset.url,
            contentDescription = asset.noteTitle,
            kind = ThumbKind.List,
            modifier = Modifier.fillMaxSize(),
        )
        Text(
            text = if (busy) "处理中…" else "私密",
            style = MaterialTheme.typography.labelSmall,
            color = TextPrimary,
            modifier = Modifier
                .align(Alignment.TopStart)
                .padding(6.dp)
                .clip(CircleShape)
                .background(Color(0xAA0A101C))
                .padding(horizontal = 6.dp, vertical = 2.dp),
        )
        Box(
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(6.dp)
                .clip(CircleShape)
                .background(AccentMint.copy(alpha = 0.85f))
                .padding(horizontal = 6.dp, vertical = 2.dp),
        ) {
            Text("已收藏", style = MaterialTheme.typography.labelSmall, color = Color(0xFF04101F))
        }
    }
}
