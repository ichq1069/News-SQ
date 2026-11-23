package com.shequn.quicksave.ui.library

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.aspectRatio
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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.lazy.staggeredgrid.LazyVerticalStaggeredGrid
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridCells
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridItemSpan
import androidx.compose.foundation.lazy.staggeredgrid.itemsIndexed as staggeredItems
import androidx.compose.foundation.lazy.staggeredgrid.rememberLazyStaggeredGridState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.SavedNote
import com.shequn.quicksave.data.platformLabel
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
import com.shequn.quicksave.ui.components.EmptyState
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.ui.components.PlatformBadge
import com.shequn.quicksave.ui.components.preloadThumbnail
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

private data class PlatformFilter(val value: String?, val label: String)

private val platformFilters = listOf(
    PlatformFilter(null, "全部"),
    PlatformFilter("xhs", "小红书"),
    PlatformFilter("douyin", "抖音"),
    PlatformFilter("weibo", "微博"),
    PlatformFilter("x", "X"),
    PlatformFilter("instagram", "Instagram"),
)

@Composable
fun LibraryRoute(
    container: AppContainer,
    onOpenNote: (Long) -> Unit,
    onOpenWall: () -> Unit,
    onOpenVault: () -> Unit,
) {
    val viewModel: LibraryViewModel = viewModel(
        factory = containerFactory<LibraryViewModel>(container) { LibraryViewModel(it.repository) },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    LibraryScreen(
        state = state,
        onQueryChange = viewModel::onQueryChange,
        onPlatformChange = viewModel::setPlatform,
        onRefresh = { viewModel.load(reset = true) },
        onLoadMore = viewModel::loadMore,
        onRetry = viewModel::retry,
        onOpenNote = onOpenNote,
        onOpenWall = onOpenWall,
        onOpenVault = onOpenVault,
    )
}

@Composable
private fun LibraryScreen(
    state: LibraryUiState,
    onQueryChange: (String) -> Unit,
    onPlatformChange: (String?) -> Unit,
    onRefresh: () -> Unit,
    onLoadMore: () -> Unit,
    onRetry: () -> Unit,
    onOpenNote: (Long) -> Unit,
    onOpenWall: () -> Unit,
    onOpenVault: () -> Unit,
) {
    val listState = rememberLazyListState()
    val gridState = rememberLazyStaggeredGridState()
    var wallMode by rememberSaveable { mutableStateOf(false) }
    val keyboard = LocalSoftwareKeyboardController.current

    val shouldLoadMore by remember(wallMode) {
        derivedStateOf {
            val lastVisible = if (wallMode) {
                gridState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: -1
            } else {
                listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: -1
            }
            val total = if (wallMode) {
                gridState.layoutInfo.totalItemsCount
            } else {
                listState.layoutInfo.totalItemsCount
            }
            total > 0 && lastVisible >= total - 3
        }
    }
    LaunchedEffect(shouldLoadMore, state.items.size, wallMode) {
        if (shouldLoadMore && state.items.isNotEmpty()) onLoadMore()
    }

    val context = LocalContext.current
    LaunchedEffect(state.items) {
        state.items.take(16).forEach { note ->
            val url = note.coverUrl.ifBlank { note.assetUrls?.firstOrNull().orEmpty() }
            if (url.isNotBlank()) {
                preloadThumbnail(context, url, ThumbKind.List)
            }
        }
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 22.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "LIBRARY",
                            style = MaterialTheme.typography.labelSmall,
                            color = AccentMint,
                        )
                        Text(
                            text = "内容库",
                            style = MaterialTheme.typography.headlineMedium,
                            color = TextPrimary,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                    }
                    TextButton(onClick = onRefresh, enabled = !state.loading) {
                        Text(
                            text = if (state.loading) "刷新中" else "刷新",
                            style = MaterialTheme.typography.labelLarge,
                            color = if (state.loading) TextMuted else PrimaryBlue,
                        )
                    }
                }

                OutlinedTextField(
                    value = state.query,
                    onValueChange = onQueryChange,
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("搜索标题、作者或笔记 ID") },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    trailingIcon = {
                        if (state.query.isNotBlank()) {
                            TextButton(onClick = { onQueryChange("") }) {
                                Text("清除", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                            }
                        }
                    },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions(onSearch = { keyboard?.hide() }),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedTextColor = TextPrimary,
                        unfocusedTextColor = TextPrimary,
                        focusedBorderColor = PrimaryBlue,
                        unfocusedBorderColor = Line,
                        cursorColor = AccentMint,
                        focusedContainerColor = Panel,
                        unfocusedContainerColor = Panel,
                        focusedPlaceholderColor = TextMuted,
                        unfocusedPlaceholderColor = TextMuted,
                    ),
                )

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    platformFilters.forEach { filter ->
                        val selected = state.platform == filter.value
                        FilterChip(
                            selected = selected,
                            onClick = { onPlatformChange(filter.value) },
                            label = {
                                Text(
                                    text = filter.label,
                                    style = MaterialTheme.typography.labelSmall,
                                )
                            },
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
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "共 ${state.total} 条内容",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                    Spacer(modifier = Modifier.weight(1f))
                    FilterChip(
                        selected = !wallMode,
                        onClick = { wallMode = false },
                        label = {
                            Text("列表", style = MaterialTheme.typography.labelSmall)
                        },
                        shape = CircleShape,
                        colors = FilterChipDefaults.filterChipColors(
                            containerColor = Color(0xFF101A2A),
                            labelColor = TextMuted,
                            selectedContainerColor = PrimaryBlue.copy(alpha = 0.18f),
                            selectedLabelColor = TextPrimary,
                        ),
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    FilterChip(
                        selected = false,
                        onClick = onOpenWall,
                        label = {
                            Text("图片墙", style = MaterialTheme.typography.labelSmall)
                        },
                        shape = CircleShape,
                        colors = FilterChipDefaults.filterChipColors(
                            containerColor = Color(0xFF101A2A),
                            labelColor = TextMuted,
                            selectedContainerColor = PrimaryBlue.copy(alpha = 0.18f),
                            selectedLabelColor = TextPrimary,
                        ),
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    FilterChip(
                        selected = false,
                        onClick = onOpenVault,
                        label = {
                            Text("私密库", style = MaterialTheme.typography.labelSmall)
                        },
                        shape = CircleShape,
                        colors = FilterChipDefaults.filterChipColors(
                            containerColor = Color(0xFF101A2A),
                            labelColor = TextMuted,
                            selectedContainerColor = PrimaryBlue.copy(alpha = 0.18f),
                            selectedLabelColor = TextPrimary,
                        ),
                    )
                }
            }

            if (!state.error.isNullOrBlank() && state.items.isNotEmpty()) {
                ErrorBanner(state.error, onRetry, Modifier.padding(horizontal = 20.dp, vertical = 8.dp))
            }

            Box(modifier = Modifier.fillMaxSize()) {
                when {
                    state.loading && state.items.isEmpty() -> CenterLoading(Modifier.padding(top = 70.dp))
                    state.items.isEmpty() && !state.error.isNullOrBlank() -> EmptyState(
                        title = "内容库加载失败",
                        description = state.error,
                        modifier = Modifier.clickable(onClick = onRetry),
                    )
                    state.items.isEmpty() -> EmptyState(
                        title = "内容库还是空的",
                        description = "去链接速存粘贴一条分享文本，保存的内容会出现在这里。",
                    )
                    else -> if (wallMode) {
                        LazyVerticalStaggeredGrid(
                            columns = StaggeredGridCells.Fixed(2),
                            state = gridState,
                            modifier = Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 10.dp, bottom = 28.dp),
                            verticalItemSpacing = 10.dp,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            staggeredItems(state.items, key = { _, note -> note.id }) { _, note ->
                                ImageWallCard(note) { onOpenNote(note.id) }
                            }
                            item(span = StaggeredGridItemSpan.FullLine) {
                                LoadMoreFooter(
                                    loading = state.loadingMore,
                                    finished = state.items.size >= state.total,
                                    onLoadMore = onLoadMore,
                                )
                            }
                        }
                    } else {
                        LazyColumn(
                            state = listState,
                            modifier = Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 10.dp, bottom = 28.dp),
                            verticalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            itemsIndexed(state.items, key = { _, note -> note.id }) { _, note ->
                                NoteCard(note) { onOpenNote(note.id) }
                            }
                            item {
                                LoadMoreFooter(
                                    loading = state.loadingMore,
                                    finished = state.items.size >= state.total,
                                    onLoadMore = onLoadMore,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ImageWallCard(note: SavedNote, onClick: () -> Unit) {
    val url = note.coverUrl.ifBlank { note.assetUrls?.firstOrNull().orEmpty() }
    val ratio = 0.68f + (note.id % 5).toFloat() * 0.05f
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(ratio)
            .clip(RoundedCornerShape(16.dp))
            .background(PanelRaised)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(16.dp))
            .clickable(onClick = onClick),
    ) {
        NetworkImage(
            url = url,
            contentDescription = note.title,
            modifier = Modifier.fillMaxSize(),
        )
        Text(
            text = platformLabel(note.platform),
            style = MaterialTheme.typography.labelSmall,
            color = TextPrimary,
            modifier = Modifier
                .align(Alignment.TopStart)
                .padding(8.dp)
                .clip(CircleShape)
                .background(Color(0xAA0A101C))
                .padding(horizontal = 7.dp, vertical = 2.dp),
        )
    }
}

@Composable
private fun LoadMoreFooter(loading: Boolean, finished: Boolean, onLoadMore: () -> Unit) {
    when {
        loading -> CenterLoading()
        finished -> Text(
            text = "已经到底了",
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 16.dp),
            textAlign = androidx.compose.ui.text.style.TextAlign.Center,
        )
        else -> TextButton(
            onClick = onLoadMore,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text("加载更多", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
        }
    }
}

@Composable
private fun NoteCard(note: SavedNote, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.8f), RoundedCornerShape(18.dp))
            .clickable(onClick = onClick)
            .padding(12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        NetworkImage(
            url = note.coverUrl,
            contentDescription = note.title,
            kind = ThumbKind.Small,
            modifier = Modifier
                .width(78.dp)
                .height(104.dp)
                .clip(RoundedCornerShape(11.dp)),
        )
        Column(
            modifier = Modifier
                .weight(1f)
                .height(104.dp),
            verticalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                PlatformBadge(note.platform, platformLabel(note.platform))
                Text(
                    text = formatDate(note.createdAt),
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                )
            }
            Text(
                text = note.title.ifBlank { note.content.take(40).ifBlank { "无标题内容" } },
                style = MaterialTheme.typography.titleMedium,
                color = TextPrimary,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = if (note.authorName.isBlank()) "未知作者" else note.authorName,
                style = MaterialTheme.typography.labelSmall,
                color = TextSecondary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(modifier = Modifier.weight(1f))
            val tags = note.tags.orEmpty().take(3)
            if (tags.isNotEmpty()) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    tags.forEach { tag ->
                        Text(
                            text = "#${tag.name}",
                            style = MaterialTheme.typography.labelSmall,
                            color = AccentMint,
                            maxLines = 1,
                            modifier = Modifier
                                .clip(CircleShape)
                                .background(AccentMint.copy(alpha = 0.08f))
                                .padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                }
            } else {
                Text(
                    text = "点击查看详情",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                )
            }
        }
        Text(
            text = "›",
            style = MaterialTheme.typography.headlineSmall,
            color = TextMuted,
            modifier = Modifier.align(Alignment.CenterVertically),
        )
    }
}

@Composable
private fun ErrorBanner(message: String, onRetry: () -> Unit, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(Danger.copy(alpha = 0.1f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(Danger),
        )
        Text(
            text = message,
            style = MaterialTheme.typography.labelSmall,
            color = Danger,
            modifier = Modifier.weight(1f),
        )
        TextButton(onClick = onRetry) {
            Text("重试", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
        }
    }
}

private fun formatDate(value: String): String {
    if (value.length < 10) return value
    return value.take(10).replace("-", ".")
}
