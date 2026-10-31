package com.shequn.quicksave.ui.stats

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.AlbumStatItem
import com.shequn.quicksave.data.StatsDailyPoint
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.CenterLoading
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
fun StatsRoute(container: AppContainer) {
    val viewModel: StatsViewModel = viewModel(
        factory = containerFactory<StatsViewModel>(container) { StatsViewModel(it.repository) },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    StatsScreen(
        state = state,
        onDaysChange = viewModel::setDays,
        onRefresh = viewModel::refresh,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun StatsScreen(
    state: StatsUiState,
    onDaysChange: (Int) -> Unit,
    onRefresh: () -> Unit,
) {
    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("数据", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                        if (state.loading) {
                            CircularProgressIndicator(
                                modifier = Modifier
                                    .padding(start = 8.dp)
                                    .size(14.dp),
                                color = PrimaryBlue,
                                strokeWidth = 2.dp,
                            )
                        }
                    }
                },
                actions = {
                    TextButton(onClick = onRefresh, enabled = !state.loading) {
                        Text("刷新", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            StatsBody(state = state, onDaysChange = onDaysChange, onRefresh = onRefresh)
        }
    }
}

@Composable
internal fun StatsBody(
    state: StatsUiState,
    onDaysChange: (Int) -> Unit,
    onRefresh: () -> Unit,
) {
    when {
        state.overview == null && state.loading -> CenterLoading(Modifier.padding(top = 70.dp))
        state.overview == null -> Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(24.dp),
            contentAlignment = Alignment.Center,
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    text = state.error ?: "统计数据加载失败",
                    style = MaterialTheme.typography.bodyMedium,
                    color = TextSecondary,
                )
                TextButton(onClick = onRefresh) {
                    Text("重试", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                }
            }
        }
        else -> StatsContent(
            state = state,
            onDaysChange = onDaysChange,
        )
    }
}

@Composable
private fun StatsContent(
    state: StatsUiState,
    onDaysChange: (Int) -> Unit,
) {
    val overview = state.overview ?: return
    val audience = overview.audience
    val range = overview.range

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                DayChip("近 7 天", state.days == 7) { onDaysChange(7) }
                DayChip("近 30 天", state.days == 30) { onDaysChange(30) }
                Text(
                    text = if (range.start.isNotBlank()) {
                        "${range.start.take(10)} 至 ${range.end.take(10)}"
                    } else {
                        "近 ${state.days} 天"
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        if (!state.error.isNullOrBlank() && state.overview != null) {
            item {
                Text(
                    text = state.error,
                    style = MaterialTheme.typography.labelSmall,
                    color = Warning,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(PanelRaised)
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                )
            }
        }

        item {
            SectionCard("微信观众", "统一观众按 UnionID 与渠道身份合并") {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StatCell("统一观众", audience.unified, Modifier.weight(1f))
                    StatCell("新增观众", audience.new, Modifier.weight(1f))
                    StatCell("公众号粉丝", audience.officialFans, Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StatCell("小程序用户", audience.miniUsers, Modifier.weight(1f))
                    StatCell("双端用户", audience.dualChannel, Modifier.weight(1f))
                    StatCell("区间消息", audience.messages, Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StatCell("区间扫码", audience.scans, Modifier.weight(1f))
                    StatCell("区间关注", audience.follows, Modifier.weight(1f))
                    StatCell("区间解锁", audience.unlocks, Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StatCell("相册打开", audience.albumOpens, Modifier.weight(1f))
                    StatCell("区间授权", audience.consents, Modifier.weight(1f))
                    StatCell("草稿 / 发布", "${audience.drafts} / ${audience.publishes}", Modifier.weight(1f))
                }
            }
        }

        item {
            SectionCard("相册表现", "按绑定相册统计链接与访问，STB 数据来自图床") {
                if (state.albums.isEmpty()) {
                    Text(
                        text = "暂无相册绑定数据",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextMuted,
                    )
                } else {
                    state.albums.forEach { album ->
                        AlbumRow(album)
                    }
                }
            }
        }

        if (overview.daily.isNotEmpty()) {
            item {
                SectionCard("每日趋势", "消息、相册打开与扫码") {
                    overview.daily.forEach { point ->
                        DailyRow(point)
                    }
                }
            }
        }

        item {
            SectionCard("内容库", "区间内新增与下载状态") {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StatCell("新增笔记", overview.sq.notes, Modifier.weight(1f))
                    StatCell("图片素材", overview.sq.imageAssets, Modifier.weight(1f))
                    StatCell("视频素材", overview.sq.videoAssets, Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StatCell("采集任务", overview.sq.collectTasks, Modifier.weight(1f))
                    StatCell("下载完成", overview.sq.downloadsDone, Modifier.weight(1f))
                    StatCell("下载失败", overview.sq.downloadsFailed, Modifier.weight(1f))
                }
            }
        }

        item {
            SectionCard("STB 相册", "图床总体容量与区间上传") {
                val stb = overview.stb
                if (!stb.available) {
                    Text(
                        text = stb.error.ifBlank { "STB 服务暂不可用" },
                        style = MaterialTheme.typography.bodySmall,
                        color = Warning,
                    )
                } else {
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        StatCell("相册数", stb.albums, Modifier.weight(1f))
                        StatCell("图片数", stb.images, Modifier.weight(1f))
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        StatCell("存储占用", formatBytes(stb.storageBytes), Modifier.weight(1f))
                        StatCell("区间上传", stb.uploads, Modifier.weight(1f))
                    }
                }
            }
        }
    }
}

@Composable
private fun DayChip(label: String, selected: Boolean, onClick: () -> Unit) {
    Text(
        text = label,
        style = MaterialTheme.typography.labelLarge,
        color = if (selected) Color(0xFF04101F) else TextSecondary,
        modifier = Modifier
            .clip(RoundedCornerShape(10.dp))
            .background(if (selected) AccentMint else PanelRaised)
            .border(1.dp, if (selected) AccentMint else Line, RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 6.dp),
    )
}

@Composable
private fun SectionCard(
    title: String,
    subtitle: String? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.8f), RoundedCornerShape(18.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium, color = TextPrimary)
            if (!subtitle.isNullOrBlank()) {
                Text(subtitle, style = MaterialTheme.typography.labelSmall, color = TextMuted)
            }
        }
        content()
    }
}

@Composable
private fun StatCell(label: String, value: Int, modifier: Modifier = Modifier) {
    StatCell(label, value.toString(), modifier)
}

@Composable
private fun StatCell(label: String, value: String, modifier: Modifier = Modifier) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            text = value,
            style = MaterialTheme.typography.titleLarge,
            color = if (value == "0") TextMuted else TextPrimary,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(label, style = MaterialTheme.typography.labelSmall, color = TextMuted, maxLines = 1)
    }
}

@Composable
private fun AlbumRow(album: AlbumStatItem) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(PanelRaised)
            .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = album.albumName.ifBlank { album.albumId },
                style = MaterialTheme.typography.bodyMedium,
                color = TextPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = if (album.enabled) "启用" else "停用",
                style = MaterialTheme.typography.labelSmall,
                color = if (album.enabled) AccentMint else TextMuted,
            )
        }
        Text(
            text = "链接 ${album.issued} · 打开 ${album.opened} · 独立访客 ${album.uniqueViewers} · 打开次数 ${album.totalOpens}",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
        )
        Text(
            text = "STB 浏览 ${album.albumViewCount ?: "-"} · 关注 ${album.albumFollowerCount ?: "-"} · 图片 ${album.albumImageCount ?: "-"} · 失败 ${album.failed}",
            style = MaterialTheme.typography.labelSmall,
            color = if (album.failed > 0) Danger else TextMuted,
        )
    }
}

@Composable
private fun DailyRow(point: StatsDailyPoint) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = point.day.takeLast(5),
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            modifier = Modifier.weight(0.35f),
        )
        Text(
            text = "消息 ${point.messages}",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
            modifier = Modifier.weight(0.35f),
        )
        Text(
            text = "相册 ${point.albumOpens}",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
            modifier = Modifier.weight(0.35f),
        )
        Text(
            text = "扫码 ${point.scans}",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
            modifier = Modifier.weight(0.35f),
        )
    }
}

private fun formatBytes(value: Long): String {
    if (value <= 0) return "0 B"
    val units = listOf("B", "KB", "MB", "GB", "TB")
    var size = value.toDouble()
    var index = 0
    while (size >= 1024 && index < units.lastIndex) {
        size /= 1024
        index += 1
    }
    val text = if (size >= 10 || index == 0) "%.0f".format(size) else "%.1f".format(size)
    return "$text ${units[index]}"
}
