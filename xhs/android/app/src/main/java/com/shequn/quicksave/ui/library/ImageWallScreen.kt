package com.shequn.quicksave.ui.library

import android.widget.Toast
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import android.widget.MediaController
import android.widget.VideoView
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items as lazyItems
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridLayoutInfo
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items as gridItems
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.lazy.staggeredgrid.LazyStaggeredGridLayoutInfo
import androidx.compose.foundation.lazy.staggeredgrid.LazyVerticalStaggeredGrid
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridCells
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridItemSpan
import androidx.compose.foundation.lazy.staggeredgrid.items
import androidx.compose.foundation.lazy.staggeredgrid.rememberLazyStaggeredGridState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.changedToUpIgnoreConsumed
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.WallAsset
import com.shequn.quicksave.data.platformLabel
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
import com.shequn.quicksave.ui.components.EmptyState
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.ui.components.preloadThumbnail
import com.shequn.quicksave.data.ThumbKind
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

private data class WallPlatformFilter(val value: String?, val label: String)

private val wallPlatforms = listOf(
    WallPlatformFilter(null, "全部"),
    WallPlatformFilter("xhs", "小红书"),
    WallPlatformFilter("douyin", "抖音"),
    WallPlatformFilter("weibo", "微博"),
    WallPlatformFilter("x", "X"),
    WallPlatformFilter("instagram", "Instagram"),
)

@Composable
fun ImageWallRoute(
    container: AppContainer,
    onBack: () -> Unit,
    onOpenNote: (Long) -> Unit,
    onOpenProcess: (Long) -> Unit,
    onOpenTidy: () -> Unit,
) {
    val viewModel: ImageWallViewModel = viewModel(
        factory = containerFactory<ImageWallViewModel>(container) { ImageWallViewModel(it.repository, it.stbPreferences) },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    ImageWallScreen(
        state = state,
        onBack = onBack,
        onOpenNote = onOpenNote,
        onOpenProcess = onOpenProcess,
        onOpenTidy = onOpenTidy,
        onPlatformChange = viewModel::togglePlatform,
        onCloudChange = viewModel::setCloudMarked,
        onTelegramChange = viewModel::setTelegramSynced,
        onStbChange = viewModel::setStbPushed,
        onMediaChange = viewModel::setMedia,
        onTidiedFilterChange = viewModel::setTidiedFilter,
        onSortChange = viewModel::setSortOrder,
        onToggleSelected = viewModel::toggleSelected,
        onSwipeSelect = viewModel::applySwipeSelection,
        isSwipeSelected = viewModel::isSelectedDuringSwipe,
        onSelectNote = viewModel::selectNote,
        onEnterSelectionMode = viewModel::enterSelectionMode,
        onClearSelection = viewModel::clearSelection,
        onAddToVault = viewModel::addToVault,
        onAddSelectedToVault = viewModel::addSelectedToVault,
        onDeleteSelected = viewModel::deleteAssets,
        onTidySelected = viewModel::tidySelected,
        onPushSelected = viewModel::pushAssets,
        onLoadAlbums = viewModel::loadAlbums,
        onSelectPushAlbum = viewModel::selectPushAlbum,
        onRefreshDefaultAlbum = viewModel::refreshDefaultAlbum,
        onLoadMore = viewModel::loadMore,
        onRetry = viewModel::retry,
        onOpenExpiredScan = viewModel::openExpiredScan,
        onScanExpired = viewModel::scanExpired,
        onRepairExpired = viewModel::repairExpired,
        onCloseExpiredScan = viewModel::closeExpiredScan,
        onConsumeMessage = viewModel::consumeMessage,
        onConsumeError = viewModel::consumeError,
    )
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
private fun ImageWallScreen(
    state: ImageWallUiState,
    onBack: () -> Unit,
    onOpenNote: (Long) -> Unit,
    onOpenProcess: (Long) -> Unit,
    onOpenTidy: () -> Unit,
    onPlatformChange: (String?) -> Unit,
    onCloudChange: (Boolean?) -> Unit,
    onTelegramChange: (Boolean?) -> Unit,
    onStbChange: (Boolean?) -> Unit,
    onMediaChange: (String?) -> Unit,
    onTidiedFilterChange: (Boolean?) -> Unit,
    onSortChange: (String) -> Unit,
    onToggleSelected: (Long) -> Unit,
    onSwipeSelect: (Long, Boolean) -> Unit,
    isSwipeSelected: (Long) -> Boolean,
    onSelectNote: (Long, Set<Long>) -> Unit,
    onEnterSelectionMode: () -> Unit,
    onClearSelection: () -> Unit,
    onAddToVault: (Long) -> Unit,
    onAddSelectedToVault: () -> Unit,
    onDeleteSelected: (Set<Long>) -> Unit,
    onTidySelected: (Set<Long>) -> Unit,
    onPushSelected: (Set<Long>, String, String) -> Unit,
    onLoadAlbums: () -> Unit,
    onSelectPushAlbum: (com.shequn.quicksave.data.StbAlbum?) -> Unit,
    onRefreshDefaultAlbum: () -> Unit,
    onLoadMore: () -> Unit,
    onRetry: () -> Unit,
    onOpenExpiredScan: () -> Unit,
    onScanExpired: () -> Unit,
    onRepairExpired: () -> Unit,
    onCloseExpiredScan: () -> Unit,
    onConsumeMessage: () -> Unit,
    onConsumeError: () -> Unit,
) {
    val context = LocalContext.current
    val gridState = rememberLazyStaggeredGridState()
    val fixedGridState = rememberLazyGridState()
    var gridMode by remember { mutableStateOf(false) }
    var filtersExpanded by remember { mutableStateOf(true) }
    var actionAsset by remember { mutableStateOf<WallAsset?>(null) }
    var playingVideo by remember { mutableStateOf<WallAsset?>(null) }
    var deleteIds by remember { mutableStateOf<Set<Long>>(emptySet()) }
    var pushIds by remember { mutableStateOf<Set<Long>>(emptySet()) }
    var albumName by remember { mutableStateOf(state.pushAlbum?.name.orEmpty()) }
    var albumQuery by remember { mutableStateOf("") }

    val shouldLoadMore by remember(gridMode) {
        derivedStateOf {
            val (last, count) = if (gridMode) {
                val info = fixedGridState.layoutInfo
                (info.visibleItemsInfo.lastOrNull()?.index ?: -1) to info.totalItemsCount
            } else {
                val info = gridState.layoutInfo
                (info.visibleItemsInfo.lastOrNull()?.index ?: -1) to info.totalItemsCount
            }
            count > 0 && last >= count - 4
        }
    }
    LaunchedEffect(shouldLoadMore, state.items.size) {
        if (shouldLoadMore && state.items.isNotEmpty()) onLoadMore()
    }
    var preloadedFirstId by remember { mutableStateOf<Long?>(null) }
    var preloadedCount by remember { mutableStateOf(0) }
    LaunchedEffect(state.items.firstOrNull()?.id, state.items.size) {
        val firstId = state.items.firstOrNull()?.id
        if (firstId != preloadedFirstId) {
            preloadedFirstId = firstId
            preloadedCount = 0
        }
        // 只预取首屏附近 18 张，分页追加时不再重复预加载前 20 张
        val target = minOf(state.items.size, 18)
        while (preloadedCount < target) {
            val asset = state.items[preloadedCount]
            if (asset.url.isNotBlank()) {
                preloadThumbnail(context, asset.url, ThumbKind.List)
            }
            preloadedCount += 1
        }
    }
    LaunchedEffect(pushIds) {
        if (pushIds.isNotEmpty()) {
            onRefreshDefaultAlbum()
            albumQuery = ""
            onLoadAlbums()
        }
    }
    LaunchedEffect(pushIds, state.pushAlbum) {
        if (pushIds.isNotEmpty()) albumName = state.pushAlbum?.name.orEmpty()
    }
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

    val scrollIndex by remember(gridMode) {
        derivedStateOf {
            if (gridMode) fixedGridState.firstVisibleItemIndex else gridState.firstVisibleItemIndex
        }
    }
    LaunchedEffect(scrollIndex) {
        if (scrollIndex >= 2) filtersExpanded = false
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = { Text("图片墙", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
                navigationIcon = {
                    TextButton(onClick = onBack) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                actions = {
                    TextButton(onClick = onOpenTidy) {
                        Text("整理", style = MaterialTheme.typography.labelLarge, color = AccentMint)
                    }
                    Text(
                        text = if (state.loading && state.items.isEmpty()) "加载中…" else "共 ${state.total} 张",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                        modifier = Modifier.padding(end = 16.dp),
                    )
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            if (state.loading && state.items.isNotEmpty()) {
                LinearProgressIndicator(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 20.dp)
                        .height(2.dp),
                    color = PrimaryBlue,
                    trackColor = Color.Transparent,
                )
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                WallChip(
                    label = if (filtersExpanded) "收起筛选" else "筛选",
                    selected = filtersExpanded,
                    onClick = { filtersExpanded = !filtersExpanded },
                )
                WallChip("最新", state.sortOrder == "newest") { onSortChange("newest") }
                WallChip("最早", state.sortOrder == "oldest") { onSortChange("oldest") }
                WallChip(label = "网格", selected = gridMode, onClick = { gridMode = true })
                WallChip(label = "瀑布流", selected = !gridMode, onClick = { gridMode = false })
                WallChip(label = "失效检测", selected = state.expiredOpen, onClick = onOpenExpiredScan)
            }

            AnimatedVisibility(visible = filtersExpanded) {
                Column {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                wallPlatforms.forEach { filter ->
                    WallChip(
                        label = filter.label,
                        selected = if (filter.value == null) state.platforms.isEmpty() else filter.value in state.platforms,
                        onClick = { onPlatformChange(filter.value) },
                    )
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                WallChip("全部", state.media == null) { onMediaChange(null) }
                WallChip("图文", state.media == "image") { onMediaChange("image") }
                WallChip("视频", state.media == "video") { onMediaChange("video") }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                WallChip("全部", state.tidiedFilter == null) { onTidiedFilterChange(null) }
                WallChip("未整理", state.tidiedFilter == false) { onTidiedFilterChange(if (state.tidiedFilter == false) null else false) }
                WallChip("已整理", state.tidiedFilter == true) { onTidiedFilterChange(if (state.tidiedFilter == true) null else true) }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                WallChip("云存", state.cloudMarked == true) { onCloudChange(if (state.cloudMarked == true) null else true) }
                WallChip("未云存", state.cloudMarked == false) { onCloudChange(if (state.cloudMarked == false) null else false) }
                WallChip("已推STB", state.stbPushed == true) { onStbChange(if (state.stbPushed == true) null else true) }
                WallChip("未推STB", state.stbPushed == false) { onStbChange(if (state.stbPushed == false) null else false) }
                WallChip("已推TG", state.telegramSynced == true) { onTelegramChange(if (state.telegramSynced == true) null else true) }
                WallChip("未推TG", state.telegramSynced == false) { onTelegramChange(if (state.telegramSynced == false) null else false) }
            }
                }
            }

            if (state.selectionMode) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(PanelRaised)
                        .padding(horizontal = 20.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        text = "已选 ${state.selected.size} 张",
                        style = MaterialTheme.typography.labelLarge,
                        color = TextPrimary,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(
                        onClick = onAddSelectedToVault,
                        enabled = !state.busy,
                    ) { Text("私密库", color = PrimaryBlue) }
                    TextButton(
                        onClick = {
                            onRefreshDefaultAlbum()
                            pushIds = state.selected
                        },
                        enabled = !state.busy,
                    ) { Text("推送 STB", color = AccentMint) }
                    TextButton(
                        onClick = { onTidySelected(state.selected) },
                        enabled = !state.busy,
                    ) { Text("整理", color = AccentMint) }
                    TextButton(
                        onClick = { deleteIds = state.selected },
                        enabled = !state.busy,
                    ) { Text("删除", color = Danger) }
                    TextButton(onClick = onClearSelection, enabled = !state.busy) {
                        Text("取消", color = TextMuted)
                    }
                }
            }

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .pointerInput(gridMode, fixedGridState, gridState, onSwipeSelect, isSwipeSelected) {
                        val touchSlop = viewConfiguration.touchSlop
                        awaitPointerEventScope {
                            while (true) {
                                val down = awaitFirstDown(requireUnconsumed = false)
                                var dragging = false
                                var intentLocked = false
                                var consumedSwipe = false
                                var selectMode = true
                                val start = down.position
                                while (true) {
                                    val event = awaitPointerEvent()
                                    if (event.changes.size > 1) {
                                        if (consumedSwipe) {
                                            event.changes.forEach { it.consume() }
                                        }
                                        break
                                    }
                                    val change = event.changes.firstOrNull { it.id == down.id } ?: break
                                    if (change.changedToUpIgnoreConsumed()) {
                                        if (consumedSwipe) change.consume()
                                        break
                                    }
                                    if (!change.previousPressed && !change.pressed) break
                                    val delta = change.position - change.previousPosition
                                    val total = change.position - start
                                    if (!intentLocked && total.getDistance() > touchSlop) {
                                        intentLocked = true
                                        val absX = kotlin.math.abs(total.x)
                                        val absY = kotlin.math.abs(total.y)
                                        // 竖向/斜上滑以滚动为主：不进多选、不消费，交给列表滚动
                                        if (absY >= absX) {
                                            break
                                        }
                                        val hit = hitWallAssetId(
                                            gridMode = gridMode,
                                            fixedGridState = fixedGridState,
                                            staggeredGridState = gridState,
                                            pointer = start,
                                        )
                                        if (hit != null) {
                                            dragging = true
                                            consumedSwipe = true
                                            selectMode = !isSwipeSelected(hit)
                                            onSwipeSelect(hit, selectMode)
                                        }
                                    }
                                    if (dragging) {
                                        change.consume()
                                        val hit = hitWallAssetId(
                                            gridMode = gridMode,
                                            fixedGridState = fixedGridState,
                                            staggeredGridState = gridState,
                                            pointer = change.position,
                                        )
                                        if (hit != null) onSwipeSelect(hit, selectMode)
                                    } else if (intentLocked) {
                                        break
                                    }
                                    if (delta == Offset.Zero && !change.pressed) break
                                }
                            }
                        }
                    },
            ) {
                when {
                    state.loading && state.items.isEmpty() -> WallLoadingGrid()
                    state.items.isEmpty() && !state.error.isNullOrBlank() -> Column(
                        modifier = Modifier.fillMaxSize(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        EmptyState(
                            title = "图片墙加载失败",
                            description = state.error,
                            modifier = Modifier.clickable(onClick = onRetry),
                        )
                        TextButton(onClick = onRetry) {
                            Text("重新加载", color = PrimaryBlue)
                        }
                    }
                    state.items.isEmpty() -> EmptyState(
                        title = "还没有图片",
                        description = "保存内容后，笔记里的所有图片会在这里展示。",
                    )
                    gridMode -> LazyVerticalGrid(
                        columns = GridCells.Fixed(3),
                        state = fixedGridState,
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 28.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        gridItems(state.items, key = { it.id }) { asset ->
                            WallTile(
                                asset = asset,
                                selected = asset.id in state.selected,
                                selectionMode = state.selectionMode,
                                square = true,
                                onClick = {
                                    if (!state.selectionMode && asset.isVideo && asset.videoUrl.isNotBlank()) {
                                        playingVideo = asset
                                    } else {
                                        onToggleSelected(asset.id)
                                    }
                                },
                                onLongClick = { actionAsset = asset },
                            )
                        }
                        item(span = { GridItemSpan(maxLineSpan) }) {
                            WallFooter(
                                loadingMore = state.loadingMore,
                                reachedEnd = state.items.size >= state.total,
                                onLoadMore = onLoadMore,
                            )
                        }
                    }
                    else -> LazyVerticalStaggeredGrid(
                        columns = StaggeredGridCells.Fixed(2),
                        state = gridState,
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 28.dp),
                        verticalItemSpacing = 10.dp,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        items(state.items, key = { it.id }) { asset ->
                            WallTile(
                                asset = asset,
                                selected = asset.id in state.selected,
                                selectionMode = state.selectionMode,
                                onClick = {
                                    if (!state.selectionMode && asset.isVideo && asset.videoUrl.isNotBlank()) {
                                        playingVideo = asset
                                    } else {
                                        onToggleSelected(asset.id)
                                    }
                                },
                                onLongClick = { actionAsset = asset },
                            )
                        }
                        item(span = StaggeredGridItemSpan.FullLine) {
                            WallFooter(
                                loadingMore = state.loadingMore,
                                reachedEnd = state.items.size >= state.total,
                                onLoadMore = onLoadMore,
                            )
                        }
                    }
                }
            }
        }
    }

    playingVideo?.let { video ->
        androidx.compose.ui.window.Dialog(
            onDismissRequest = { playingVideo = null },
            properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color(0xEE05080D)),
            ) {
                WallVideoPlayer(url = video.videoUrl)
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .align(Alignment.TopStart)
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = video.title.ifBlank { "视频预览" },
                        style = MaterialTheme.typography.titleSmall,
                        color = TextPrimary,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(onClick = { playingVideo = null }) {
                        Text("关闭", color = PrimaryBlue)
                    }
                }
            }
        }
    }

    actionAsset?.let { asset ->
        AlertDialog(    actionAsset?.let { asset ->
        AlertDialog(
            onDismissRequest = { actionAsset = null },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("图片操作") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = asset.title.ifBlank { "无标题内容" },
                        style = MaterialTheme.typography.bodySmall,
                        color = TextMuted,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                    TextButton(
                        onClick = {
                            onOpenNote(asset.noteDbId)
                            actionAsset = null
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("打开笔记", color = TextPrimary) }
                    TextButton(
                        onClick = {
                            val noteIds = state.items
                                .filter { it.noteDbId == asset.noteDbId }
                                .map { it.id }
                                .toSet()
                            onSelectNote(asset.id, noteIds)
                            actionAsset = null
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("多选这篇笔记", color = TextPrimary) }
                    TextButton(
                        onClick = {
                            onEnterSelectionMode()
                            actionAsset = null
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("单独多选", color = TextPrimary) }
                    TextButton(
                        onClick = {
                            val noteDbId = asset.noteDbId
                            actionAsset = null
                            onOpenProcess(noteDbId)
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("快速处理这篇笔记", color = TextPrimary) }
                    TextButton(
                        onClick = {
                            onAddToVault(asset.id)
                            actionAsset = null
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("加入私密库", color = PrimaryBlue) }
                    TextButton(
                        onClick = {
                            onRefreshDefaultAlbum()
                            pushIds = setOf(asset.id)
                            actionAsset = null
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("推送到 STB", color = AccentMint) }
                    TextButton(
                        onClick = {
                            deleteIds = setOf(asset.id)
                            actionAsset = null
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("删除这张图片", color = Danger) }
                }
            },
            confirmButton = {
                TextButton(onClick = { actionAsset = null }) { Text("取消", color = TextMuted) }
            },
        )
    }

    if (pushIds.isNotEmpty()) {
        AlertDialog(
            onDismissRequest = { if (!state.busy) pushIds = emptySet() },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("推送 ${pushIds.size} 张图片到 STB") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(
                        value = albumName,
                        onValueChange = { albumName = it.take(60) },
                        enabled = !state.busy,
                        singleLine = true,
                        label = { Text("相册名称（可选）") },
                    )
                    OutlinedTextField(
                        value = albumQuery,
                        onValueChange = { albumQuery = it },
                        enabled = !state.busy,
                        singleLine = true,
                        label = { Text("搜索相册，或从下方下拉选择") },
                    )
                    Text(
                        text = state.pushAlbum?.let { "已选：${it.name}" } ?: "使用作者名作为默认相册",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                    when {
                        state.albumsLoading -> Text("相册加载中…", color = TextMuted)
                        !state.albumsError.isNullOrBlank() -> TextButton(
                            onClick = onLoadAlbums,
                            enabled = !state.busy,
                        ) { Text("相册加载失败，点击重试", color = Danger) }
                        else -> {
                            val filtered = state.albums.filter {
                                albumQuery.isBlank() ||
                                    it.name.contains(albumQuery.trim(), ignoreCase = true)
                            }
                            if (filtered.isEmpty()) {
                                Text("没有匹配的相册", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                            } else {
                                LazyColumn(modifier = Modifier.heightIn(max = 180.dp)) {
                                    lazyItems(filtered, key = { it.id.ifBlank { it.name } }) { album ->
                                        val selected = album.id == state.pushAlbum?.id
                                        Text(
                                            text = album.name.ifBlank { album.id },
                                            style = MaterialTheme.typography.bodyMedium,
                                            color = if (selected) AccentMint else TextPrimary,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .clickable {
                                                    onSelectPushAlbum(album)
                                                    albumName = album.name
                                                    albumQuery = ""
                                                }
                                                .padding(vertical = 9.dp, horizontal = 4.dp),
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val chosen = state.pushAlbum ?: state.defaultAlbum
                        val chosenName = chosen?.name.orEmpty()
                        val albumId = chosen?.id?.takeIf {
                            it.isNotBlank() && albumName.trim() == chosenName
                        }.orEmpty()
                        onPushSelected(pushIds, albumName, albumId)
                        pushIds = emptySet()
                    },
                    enabled = !state.busy,
                ) { Text(if (state.busy) "推送中…" else "开始推送", color = AccentMint) }
            },
            dismissButton = {
                TextButton(onClick = { pushIds = emptySet() }, enabled = !state.busy) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    if (deleteIds.isNotEmpty()) {
        AlertDialog(
            onDismissRequest = { if (!state.busy) deleteIds = emptySet() },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("删除 ${deleteIds.size} 张图片？") },
            text = { Text("图片会移入回收站，可在任务中心恢复。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        onDeleteSelected(deleteIds)
                        deleteIds = emptySet()
                    },
                    enabled = !state.busy,
                ) { Text(if (state.busy) "处理中…" else "删除", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { deleteIds = emptySet() }, enabled = !state.busy) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    if (state.expiredOpen) {
        val result = state.expiredResult
        val repaired = state.expiredRepair
        val busy = state.expiredScanning || state.expiredRepairing
        AlertDialog(
            onDismissRequest = { if (!busy) onCloseExpiredScan() },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("图片失效检测") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    when {
                        state.expiredScanning -> {
                            Text("正在检测远程图片，请稍候…")
                            LinearProgressIndicator(
                                progress = { state.expiredScanProgress },
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Text(
                                text = "进度 ${(state.expiredScanProgress * 100).toInt()}%",
                                style = MaterialTheme.typography.bodySmall,
                                color = TextMuted,
                            )
                        }
                        state.expiredRepairing -> {
                            Text("正在修复失效图链，请稍候…")
                            LinearProgressIndicator(
                                progress = { state.expiredRepairProgress },
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Text(
                                text = "进度 ${(state.expiredRepairProgress * 100).toInt()}%",
                                style = MaterialTheme.typography.bodySmall,
                                color = TextMuted,
                            )
                        }
                        !state.expiredError.isNullOrBlank() -> Text(
                            text = state.expiredError.orEmpty(),
                            color = Danger,
                        )
                        repaired != null && repaired.status == "failed" -> Text(
                            text = repaired.error.ifBlank { "修复任务失败，请稍后重试" },
                            color = Danger,
                        )
                        repaired != null -> {
                            Text("修复完成：${repaired.notes} 篇笔记，更新 ${repaired.updated} 张图片。")
                            if (repaired.failedNotes.isNotEmpty()) {
                                Text(
                                    text = "${repaired.failedNotes.size} 篇失败，可能需要在 APP 重新登录小红书后再试。",
                                    color = Danger,
                                )
                            }
                        }
                        result != null -> {
                            Text(
                                "已检测 ${result.scanned} 张，发现 ${result.broken} 张失效，涉及 ${result.notes} 篇笔记。",
                            )
                            if (result.broken > 0) {
                                result.items.take(5).forEach { item ->
                                    Text(
                                        text = "· " + item.noteTitle.ifBlank { "笔记 #${item.noteId}" },
                                        style = MaterialTheme.typography.bodySmall,
                                        color = TextMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            } else {
                                Text("未发现失效图片。", color = AccentMint)
                            }
                        }
                        else -> Text("检测小红书等 CDN 图片能否正常访问。")
                    }
                }
            },
            confirmButton = {
                when {
                    result != null && result.broken > 0 && repaired == null -> {
                        TextButton(onClick = onRepairExpired, enabled = !busy) {
                            Text(if (state.expiredRepairing) "修复中…" else "一键修复", color = AccentMint)
                        }
                    }
                    !busy && (state.expiredError != null || repaired != null) -> {
                        TextButton(onClick = onScanExpired) {
                            Text("重新检测", color = PrimaryBlue)
                        }
                    }
                    !busy -> {
                        TextButton(onClick = onCloseExpiredScan) {
                            Text("关闭", color = TextMuted)
                        }
                    }
                }
            },
            dismissButton = {
                if (!busy) {
                    TextButton(onClick = onCloseExpiredScan) {
                        Text(if (repaired != null) "完成" else "取消", color = TextMuted)
                    }
                }
            },
        )
    }
}

@Composable
private fun WallChip(label: String, selected: Boolean, onClick: () -> Unit) {
    FilterChip(
        selected = selected,
        onClick = onClick,
        label = { Text(label, style = MaterialTheme.typography.labelSmall) },
        shape = CircleShape,
        colors = FilterChipDefaults.filterChipColors(
            containerColor = Color(0xFF101A2A),
            labelColor = TextMuted,
            selectedContainerColor = PrimaryBlue.copy(alpha = 0.18f),
            selectedLabelColor = TextPrimary,
        ),
        border = FilterChipDefaults.filterChipBorder(
            enabled = true,
            selected = selected,
            borderColor = Line,
            selectedBorderColor = PrimaryBlue.copy(alpha = 0.55f),
        ),
    )
}

@Composable
private fun WallLoadingGrid() {
    val transition = rememberInfiniteTransition(label = "wallSkeleton")
    val alpha by transition.animateFloat(
        initialValue = 0.35f,
        targetValue = 0.75f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 900),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "wallSkeletonAlpha",
    )
    LazyVerticalGrid(
        columns = GridCells.Fixed(3),
        userScrollEnabled = false,
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        gridItems(List(12) { it }) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(1f)
                    .clip(RoundedCornerShape(14.dp))
                    .background(PanelRaised.copy(alpha = alpha)),
            )
        }
    }
}

@Composable
private fun WallFooter(
    loadingMore: Boolean,
    reachedEnd: Boolean,
    onLoadMore: () -> Unit,
) {
    when {
        loadingMore -> CenterLoading()
        reachedEnd -> Text(
            text = "已经到底了",
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 16.dp),
        )
        else -> TextButton(onClick = onLoadMore, modifier = Modifier.fillMaxWidth()) {
            Text("加载更多", color = PrimaryBlue)
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun WallTile(
    asset: WallAsset,
    selected: Boolean,
    selectionMode: Boolean,
    square: Boolean = false,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
) {
    var imageRatio by remember(asset.id) { mutableStateOf(1f) }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(if (square) 1f else imageRatio.coerceIn(0.5f, 2f))
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .border(
                width = if (selected) 2.dp else 1.dp,
                color = if (selected) AccentMint else Line.copy(alpha = 0.7f),
                shape = RoundedCornerShape(14.dp),
            )
            .combinedClickable(
                onClick = onClick,
                onLongClick = onLongClick,
            ),
    ) {
        NetworkImage(
            url = asset.url,
            contentDescription = asset.title,
            kind = ThumbKind.List,
            modifier = Modifier.fillMaxSize(),
            onSize = { w, h ->
                if (w > 0 && h > 0) {
                    val next = w.toFloat() / h.toFloat()
                    if (kotlin.math.abs(next - imageRatio) > 0.01f) imageRatio = next
                }
            },
        )
        Row(
            modifier = Modifier
                .align(Alignment.TopStart)
                .padding(7.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(
                text = platformLabel(asset.platform),
                style = MaterialTheme.typography.labelSmall,
                color = TextPrimary,
                modifier = Modifier
                    .clip(CircleShape)
                    .background(Color(0xAA0A101C))
                    .padding(horizontal = 7.dp, vertical = 2.dp),
            )
            if (asset.isVideo) {
                Text(
                    text = "▶ 视频",
                    style = MaterialTheme.typography.labelSmall,
                    color = Color.White,
                    modifier = Modifier
                        .clip(CircleShape)
                        .background(Color(0xAA1B66D6))
                        .padding(horizontal = 7.dp, vertical = 2.dp),
                )
            }
        }
        Row(
            modifier = Modifier
                .align(Alignment.BottomStart)
                .padding(7.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            if (asset.cloudMarked) {
                WallBadge("云存", AccentMint)
            }
            if (asset.stbPushed) {
                WallBadge("STB", PrimaryBlue)
            }
            if (asset.telegramSynced) {
                WallBadge("TG", PrimaryBlue)
            }
        }
        if (selectionMode) {
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(7.dp)
                    .size(22.dp)
                    .clip(CircleShape)
                    .background(if (selected) AccentMint else Color(0x990A101C)),
                contentAlignment = Alignment.Center,
            ) {
                if (selected) {
                    Text("✓", style = MaterialTheme.typography.labelSmall, color = Color(0xFF04101F))
                }
            }
        }
    }
}

@Composable
private fun WallBadge(text: String, color: Color) {
    Text(
        text = text,
        style = MaterialTheme.typography.labelSmall,
        color = color,
        modifier = Modifier
            .clip(CircleShape)
            .background(Color(0xCC0A101C))
            .padding(horizontal = 6.dp, vertical = 2.dp),
    )
}

private fun hitWallAssetId(
    gridMode: Boolean,
    fixedGridState: androidx.compose.foundation.lazy.grid.LazyGridState,
    staggeredGridState: androidx.compose.foundation.lazy.staggeredgrid.LazyStaggeredGridState,
    pointer: Offset,
): Long? {
    return if (gridMode) {
        hitGridAssetId(fixedGridState.layoutInfo, pointer)
    } else {
        hitStaggeredAssetId(staggeredGridState.layoutInfo, pointer)
    }
}

private fun hitGridAssetId(
    info: LazyGridLayoutInfo,
    pointer: Offset,
): Long? {
    val contentY = info.viewportStartOffset + pointer.y
    val contentX = pointer.x
    info.visibleItemsInfo.firstOrNull { item ->
        contentX >= item.offset.x &&
            contentX < item.offset.x + item.size.width &&
            contentY >= item.offset.y &&
            contentY < item.offset.y + item.size.height
    }?.let { item -> return item.key as? Long }
    return null
}

private fun hitStaggeredAssetId(
    info: LazyStaggeredGridLayoutInfo,
    pointer: Offset,
): Long? {
    val contentY = info.viewportStartOffset + pointer.y
    val contentX = pointer.x
    info.visibleItemsInfo.firstOrNull { item ->
        contentX >= item.offset.x &&
            contentX < item.offset.x + item.size.width &&
            contentY >= item.offset.y &&
            contentY < item.offset.y + item.size.height
    }?.let { item -> return item.key as? Long }
    return null
}

@Composable
private fun WallVideoPlayer(url: String) {
    var ready by remember(url) { mutableStateOf(false) }
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { context ->
                VideoView(context).apply {
                    setOnPreparedListener { player ->
                        player.isLooping = true
                        ready = true
                        start()
                    }
                    setVideoURI(android.net.Uri.parse(url))
                    setMediaController(MediaController(context).also { it.setAnchorView(this) })
                }
            },
            update = { view ->
                if (view.tag != url) {
                    view.tag = url
                    view.setVideoURI(android.net.Uri.parse(url))
                    view.start()
                }
            },
        )
        if (!ready) {
            androidx.compose.material3.CircularProgressIndicator(
                modifier = Modifier.size(32.dp),
                strokeWidth = 2.dp,
                color = PrimaryBlue,
            )
        }
    }
}
