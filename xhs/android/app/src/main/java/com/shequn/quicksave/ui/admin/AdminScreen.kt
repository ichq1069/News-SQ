package com.shequn.quicksave.ui.admin

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import coil.compose.AsyncImage
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.AdminDuplicateItem
import com.shequn.quicksave.data.AdminIntermediateItem
import com.shequn.quicksave.data.AdminInviteCodeItem
import com.shequn.quicksave.data.AdminLogItem
import com.shequn.quicksave.data.AdminReviewItem
import com.shequn.quicksave.data.AdminStatItem
import com.shequn.quicksave.data.AdminUserItem
import com.shequn.quicksave.data.AlbumBindingDetail
import com.shequn.quicksave.data.AlbumBindingItem
import com.shequn.quicksave.data.AlbumBindingUpdateRequest
import com.shequn.quicksave.data.AlbumSettingsUpdateRequest
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.ui.containerFactory
import com.shequn.quicksave.ui.stats.StatsBody
import com.shequn.quicksave.ui.stats.StatsViewModel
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

private val TAB_LABELS = listOf("数据", "概览", "审核", "用户", "邀请码", "日志", "相册", "中间库")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ManagementRoute(container: AppContainer) {
    val statsViewModel: StatsViewModel = viewModel(
        key = "management-stats",
        factory = containerFactory<StatsViewModel>(container) { StatsViewModel(it.repository) },
    )
    val statsState by statsViewModel.state.collectAsStateWithLifecycle()
    val adminViewModel: AdminViewModel = viewModel(
        key = "management-admin",
        factory = containerFactory<AdminViewModel>(container) { AdminViewModel(it.repository) },
    )
    val state by adminViewModel.state.collectAsStateWithLifecycle()
    var tab by rememberSaveable { mutableStateOf(0) }

    LaunchedEffect(tab) {
        when (tab) {
            1 -> adminViewModel.loadOverview()
            2 -> {
                adminViewModel.loadReviews()
                adminViewModel.loadDuplicates()
            }
            3 -> adminViewModel.loadUsers()
            4 -> adminViewModel.loadCodes()
            5 -> adminViewModel.loadLogs()
            6 -> adminViewModel.loadBindings()
            7 -> {
                adminViewModel.loadIntermediate()
                adminViewModel.loadIntermediateSettings()
                adminViewModel.loadIntermediatePlan()
            }
        }
    }

    AppBackground {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("管理", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                        if (state.reviewLoading || statsState.loading) {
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
                    TextButton(
                        onClick = {
                            when (tab) {
                                0 -> statsViewModel.refresh()
                                1 -> adminViewModel.loadOverview()
                                2 -> {
                                    adminViewModel.loadReviews()
                                    adminViewModel.loadDuplicates()
                                }
                                3 -> adminViewModel.loadUsers()
                                4 -> adminViewModel.loadCodes()
                                5 -> adminViewModel.loadLogs()
                                6 -> adminViewModel.loadBindings()
                                7 -> {
                                    adminViewModel.loadIntermediate()
                                    adminViewModel.loadIntermediateSettings()
                                    adminViewModel.loadIntermediatePlan()
                                }
                            }
                        },
                    ) {
                        Text("刷新", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                TAB_LABELS.forEachIndexed { index, label ->
                    ChoiceChip(label, tab == index) { tab = index }
                }
            }

            when (tab) {
                0 -> StatsBody(
                    state = statsState,
                    onDaysChange = statsViewModel::setDays,
                    onRefresh = statsViewModel::refresh,
                )
                1 -> OverviewPane(state.overview, state.overviewLoading, state.overviewError)
                2 -> ReviewPane(state, adminViewModel)
                3 -> UsersPane(state, adminViewModel)
                4 -> CodesPane(state, adminViewModel)
                5 -> LogsPane(state, adminViewModel)
                7 -> IntermediatePane(state, adminViewModel)
                else -> BindingPane(state, adminViewModel)
            }
        }
    }
}

@Composable
private fun ChoiceChip(label: String, selected: Boolean, onClick: () -> Unit) {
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
private fun HintRow(text: String, error: Boolean = false) {
    if (text.isBlank()) return
    Text(
        text = text,
        style = MaterialTheme.typography.labelSmall,
        color = if (error) Danger else TextMuted,
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(PanelRaised)
            .padding(horizontal = 10.dp, vertical = 6.dp),
    )
}

@Composable
private fun LoadingHint(loading: Boolean, empty: Boolean, emptyText: String) {
    when {
        loading && empty -> Text("加载中", style = MaterialTheme.typography.bodySmall, color = TextMuted)
        empty -> Text(emptyText, style = MaterialTheme.typography.bodySmall, color = TextMuted)
    }
}

@Composable
private fun MoreButton(loading: Boolean, count: Int, total: Int, onClick: () -> Unit) {
    if (count in 1 until total) {
        OutlinedButton(onClick = onClick, enabled = !loading, modifier = Modifier.fillMaxWidth()) {
            Text(if (loading) "加载中" else "加载更多（$count/$total）")
        }
    }
}

@Composable
private fun OverviewPane(stats: List<AdminStatItem>, loading: Boolean, error: String?) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard("系统概览", "来自图床后台的实时统计") {
                if (stats.isEmpty() && !loading) {
                    Text("暂无统计", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                }
                stats.chunked(2).forEach { row ->
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        row.forEach { item ->
                            Column(
                                modifier = Modifier.weight(1f),
                                verticalArrangement = Arrangement.spacedBy(2.dp),
                            ) {
                                Text(
                                    text = item.value,
                                    style = MaterialTheme.typography.titleLarge,
                                    color = TextPrimary,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    item.name,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = TextMuted,
                                    maxLines = 1,
                                )
                            }
                        }
                        if (row.size == 1) Box(Modifier.weight(1f))
                    }
                }
                if (loading && stats.isEmpty()) {
                    Text("加载中", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                }
                HintRow(error.orEmpty(), error = true)
            }
        }
    }
}

@Composable
private fun ToggleRow(label: String, checked: Boolean, onCheckedChange: (Boolean) -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(label, style = MaterialTheme.typography.bodyMedium, color = TextPrimary)
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}

@Composable
private fun FilterField(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        label = { Text(label, style = MaterialTheme.typography.labelSmall) },
        singleLine = true,
        modifier = modifier,
    )
}

@Composable
private fun ReviewPane(state: AdminUiState, viewModel: AdminViewModel) {
    var keyword by remember { mutableStateOf(state.reviewKeyword) }
    var dateFrom by remember { mutableStateOf(state.reviewDateFrom) }
    var dateTo by remember { mutableStateOf(state.reviewDateTo) }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard("审核队列", "待审 ${state.reviewStats.pending} · 通过 ${state.reviewStats.approved} · 拒绝 ${state.reviewStats.rejected}") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("pending" to "待审核", "approved" to "已通过", "rejected" to "未通过").forEach { (value, label) ->
                        ChoiceChip(label, state.reviewStatus == value) { viewModel.setReviewStatus(value) }
                    }
                }
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    ChoiceChip("全部相册", state.reviewAlbumId.isBlank()) {
                        viewModel.setReviewFilters("", keyword, dateFrom, dateTo)
                    }
                    state.reviewAlbums.forEach { album ->
                        ChoiceChip(album.name.ifBlank { album.id }, state.reviewAlbumId == album.id) {
                            viewModel.setReviewFilters(album.id, keyword, dateFrom, dateTo)
                        }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterField("关键词", keyword, { keyword = it }, Modifier.weight(1f))
                    FilterField("开始", dateFrom, { dateFrom = it })
                    FilterField("结束", dateTo, { dateTo = it })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = {
                            keyword = ""
                            dateFrom = ""
                            dateTo = ""
                            viewModel.setReviewFilters("", "", "", "")
                        },
                    ) { Text("重置") }
                    Button(
                        onClick = { viewModel.setReviewFilters(state.reviewAlbumId, keyword, dateFrom, dateTo) },
                    ) { Text("筛选") }
                }
                HintRow(state.reviewError.orEmpty(), error = true)
            }
        }

        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = "共 ${state.reviewTotal} 条，已选 ${state.selected.size}",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.weight(1f),
                )
                TextButton(onClick = viewModel::selectAllVisible) { Text("全选") }
                TextButton(onClick = viewModel::clearSelection) { Text("取消") }
            }
        }

        if (state.selected.isNotEmpty()) {
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = { viewModel.batchReview("approve") },
                        enabled = state.reviewBusy.isBlank(),
                        modifier = Modifier.weight(1f),
                    ) { Text("批量通过") }
                    OutlinedButton(
                        onClick = { viewModel.batchReview("reject") },
                        enabled = state.reviewBusy.isBlank(),
                        modifier = Modifier.weight(1f),
                    ) { Text("批量拒绝") }
                }
            }
        }

        items(state.reviewItems, key = { it.key }) { item ->
            ReviewRow(
                item = item,
                selected = state.selected.contains(item.key),
                busy = state.reviewBusy == item.key,
                onToggle = { viewModel.toggleSelect(item.key) },
                onApprove = { viewModel.reviewOne(item, "approve") },
                onReject = { viewModel.reviewOne(item, "reject") },
            )
        }

        item {
            LoadingHint(
                loading = state.reviewLoading,
                empty = state.reviewItems.isEmpty(),
                emptyText = "暂无审核记录",
            )
            MoreButton(
                loading = state.reviewLoading,
                count = state.reviewItems.size,
                total = state.reviewTotal,
            ) { viewModel.loadReviews(reset = false) }
        }

        item {
            SectionCard("重复素材", "当前筛选下共 ${state.duplicateTotal} 条") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("pending" to "待处理", "joined" to "已加入", "ignored" to "已忽略").forEach { (value, label) ->
                        ChoiceChip(label, state.duplicateStatus == value) {
                            viewModel.setDuplicateStatus(value)
                        }
                    }
                }
                HintRow(state.duplicateError.orEmpty(), error = true)
                when {
                    state.duplicateLoading && state.duplicateItems.isEmpty() -> {
                        Text("加载中", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                    }
                    state.duplicateItems.isEmpty() -> {
                        Text(
                            text = if (state.duplicateStatus == "pending") "暂无待处理的重复素材" else "当前没有符合条件的记录",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                        )
                    }
                    else -> {
                        state.duplicateItems.forEach { item ->
                            DuplicateRow(
                                item = item,
                                pending = state.duplicateStatus == "pending",
                                busy = state.duplicateBusy == item.id,
                                onJoin = { viewModel.decideDuplicate(item, "join") },
                                onIgnore = { viewModel.decideDuplicate(item, "ignore") },
                            )
                        }
                    }
                }
                if (state.duplicateItems.size < state.duplicateTotal) {
                    Button(
                        onClick = { viewModel.loadDuplicates(reset = false) },
                        enabled = !state.duplicateLoading,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text(if (state.duplicateLoading) "加载中" else "加载更多") }
                }
                OutlinedButton(
                    onClick = { viewModel.loadDuplicates() },
                    enabled = !state.duplicateLoading,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("刷新重复素材") }
            }
        }
    }
}

@Composable
private fun DuplicateRow(
    item: AdminDuplicateItem,
    pending: Boolean,
    busy: Boolean,
    onJoin: () -> Unit,
    onIgnore: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = item.name.ifBlank { "重复素材" },
                style = MaterialTheme.typography.bodyMedium,
                color = TextPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = item.createdAt.orEmpty().replace("T", " ").take(16),
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
            )
        }
        Text(
            text = "目标相册 ${item.albumName.ifBlank { "未指定" }}" +
                if (item.sourceAlbum.isNotBlank()) " · 来源 ${item.sourceAlbum}" else "",
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        if (item.md5.isNotBlank()) {
            Text(
                text = "MD5 ${item.md5}",
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (pending) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = onJoin, enabled = !busy) { Text(if (busy) "处理中" else "加入相册") }
                OutlinedButton(onClick = onIgnore, enabled = !busy) { Text("忽略") }
            }
        }
    }
}

@Composable
private fun ReviewRow(
    item: AdminReviewItem,
    selected: Boolean,
    busy: Boolean,
    onToggle: () -> Unit,
    onApprove: () -> Unit,
    onReject: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(if (selected) PrimaryBlue.copy(alpha = 0.12f) else PanelRaised)
            .clickable(onClick = onToggle)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = if (selected) "已选" else "选择",
                style = MaterialTheme.typography.labelSmall,
                color = if (selected) AccentMint else TextMuted,
            )
            Text(
                text = item.albumName.ifBlank { item.albumId },
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier
                    .weight(1f)
                    .padding(start = 8.dp),
            )
            Text(
                text = item.createdAt.orEmpty().replace("T", " ").take(16),
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
            )
        }
        Text(
            text = item.name.ifBlank { item.imageId },
            style = MaterialTheme.typography.bodyMedium,
            color = TextPrimary,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = item.imageId,
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onApprove, enabled = !busy) { Text("通过") }
            OutlinedButton(onClick = onReject, enabled = !busy) { Text("拒绝") }
            if (busy) {
                CircularProgressIndicator(
                    modifier = Modifier
                        .padding(top = 8.dp)
                        .size(16.dp),
                    color = PrimaryBlue,
                    strokeWidth = 2.dp,
                )
            }
        }
    }
}

@Composable
private fun UsersPane(state: AdminUiState, viewModel: AdminViewModel) {
    var keyword by remember { mutableStateOf(state.usersKeyword) }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard("用户", "共 ${state.usersTotal} 位用户") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterField("按用户名搜索", keyword, { keyword = it }, Modifier.weight(1f))
                    Button(onClick = { viewModel.setUsersKeyword(keyword); viewModel.loadUsers() }) {
                        Text("搜索")
                    }
                }
                HintRow(state.usersError.orEmpty(), error = true)
            }
        }
        items(state.users, key = { it.id }) { user ->
            UserRow(user)
        }
        item {
            LoadingHint(state.usersLoading, state.users.isEmpty(), "暂无用户")
            MoreButton(state.usersLoading, state.users.size, state.usersTotal) {
                viewModel.loadUsers(reset = false)
            }
        }
    }
}

@Composable
private fun UserRow(user: AdminUserItem) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = user.username,
                style = MaterialTheme.typography.bodyMedium,
                color = TextPrimary,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = if (user.role == "admin") "管理员" else user.role,
                style = MaterialTheme.typography.labelSmall,
                color = if (user.role == "admin") AccentMint else TextMuted,
            )
        }
        Text(
            text = user.email,
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(
                text = user.createdAt.orEmpty().replace("T", " ").take(16),
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
            )
            Text(user.status, style = MaterialTheme.typography.labelSmall, color = TextMuted)
        }
    }
}

@Composable
private fun CodesPane(state: AdminUiState, viewModel: AdminViewModel) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard("邀请码", "共 ${state.codesTotal} 个邀请码") {
                HintRow(state.codesError.orEmpty(), error = true)
            }
        }
        items(state.codes, key = { it.id }) { code ->
            InviteCodeRow(code)
        }
        item {
            LoadingHint(state.codesLoading, state.codes.isEmpty(), "暂无邀请码")
            MoreButton(state.codesLoading, state.codes.size, state.codesTotal) {
                viewModel.loadCodes(reset = false)
            }
        }
    }
}

@Composable
private fun InviteCodeRow(code: AdminInviteCodeItem) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = code.code,
                style = MaterialTheme.typography.titleMedium,
                color = TextPrimary,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = if (code.used) "已使用" else "未使用",
                style = MaterialTheme.typography.labelSmall,
                color = if (code.used) TextMuted else AccentMint,
            )
        }
        if (code.usedBy.isNotBlank()) {
            Text(
                text = "使用者：${code.usedBy}",
                style = MaterialTheme.typography.labelSmall,
                color = TextSecondary,
            )
        }
        Text(
            text = code.createdAt.orEmpty().replace("T", " ").take(16),
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
        )
    }
}

@Composable
private fun LogsPane(state: AdminUiState, viewModel: AdminViewModel) {
    var keyword by remember { mutableStateOf(state.logsKeyword) }
    var dateFrom by remember { mutableStateOf(state.logsDateFrom) }
    var dateTo by remember { mutableStateOf(state.logsDateTo) }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard("上传日志", "共 ${state.logsTotal} 条") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterField("按用户名搜索", keyword, { keyword = it }, Modifier.weight(1f))
                    FilterField("开始", dateFrom, { dateFrom = it })
                    FilterField("结束", dateTo, { dateTo = it })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = {
                            keyword = ""
                            dateFrom = ""
                            dateTo = ""
                            viewModel.setLogsKeyword("")
                            viewModel.setLogsDates("", "")
                            viewModel.loadLogs()
                        },
                    ) { Text("重置") }
                    Button(
                        onClick = {
                            viewModel.setLogsKeyword(keyword)
                            viewModel.setLogsDates(dateFrom, dateTo)
                            viewModel.loadLogs()
                        },
                    ) { Text("查询") }
                }
                HintRow(state.logsError.orEmpty(), error = true)
            }
        }
        items(state.logs, key = { it.id }) { log ->
            LogRow(log)
        }
        item {
            LoadingHint(state.logsLoading, state.logs.isEmpty(), "暂无日志")
            MoreButton(state.logsLoading, state.logs.size, state.logsTotal) {
                viewModel.loadLogs(reset = false)
            }
        }
    }
}

@Composable
private fun LogRow(log: AdminLogItem) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(
            text = log.fileName.ifBlank { "未命名" },
            style = MaterialTheme.typography.bodyMedium,
            color = TextPrimary,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = "${log.username} · ${log.ip}",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
        )
        Text(
            text = log.createdAt.orEmpty().replace("T", " ").take(16),
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
        )
    }
}

private data class ModeOption(val value: String, val label: String)

private val LINK_MODE_OPTIONS = listOf(
    ModeOption("per_user_daily", "每人每天"),
    ModeOption("daily_public", "每日公共"),
    ModeOption("per_user_permanent", "每人长期"),
)

private val DATE_MODE_OPTIONS = listOf(
    ModeOption("before_today_keep", "今天前可看24h"),
    ModeOption("before_today_expire", "今天前次日失效"),
    ModeOption("before_issue_keep", "发行前可看"),
    ModeOption("same_day_only", "仅当天"),
)

private val PERMISSION_OPTIONS = listOf(
    ModeOption("public", "公开"),
    ModeOption("private", "私有"),
    ModeOption("restricted", "私域"),
)

@Composable
private fun BindingPane(state: AdminUiState, viewModel: AdminViewModel) {
    val detail = state.binding
    if (detail != null) {
        if (state.imagesVisible) {
            AlbumImagesPane(state, viewModel)
        } else {
            BindingEditor(detail, state, viewModel)
        }
        return
    }
    var keyword by remember { mutableStateOf(state.bindingKeyword) }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard("相册绑定", "选择绑定后编辑共享设置与相册属性") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterField("搜索相册名称或 ID", keyword, { keyword = it }, Modifier.weight(1f))
                    Button(onClick = { viewModel.loadBindings(keyword) }) { Text("搜索") }
                }
                HintRow(state.bindingsError.orEmpty(), error = true)
            }
        }
        items(state.bindings, key = { it.id }) { item ->
            BindingRow(item) { viewModel.openBinding(item.id) }
        }
        item {
            LoadingHint(state.bindingsLoading, state.bindings.isEmpty(), "暂无相册绑定")
        }
    }
}

@Composable
private fun BindingRow(item: AlbumBindingItem, onClick: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .clickable(onClick = onClick)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = item.albumName.ifBlank { item.albumId },
                style = MaterialTheme.typography.bodyMedium,
                color = TextPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = if (item.enabled) "启用" else "停用",
                style = MaterialTheme.typography.labelSmall,
                color = if (item.enabled) AccentMint else TextMuted,
            )
        }
        Text(
            text = "${linkLabel(item.linkMode)} · ${dateLabel(item.dateMode)}",
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
        )
        Text(
            text = item.albumId,
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private fun linkLabel(value: String): String =
    LINK_MODE_OPTIONS.firstOrNull { it.value == value }?.label ?: value

private fun dateLabel(value: String): String =
    DATE_MODE_OPTIONS.firstOrNull { it.value == value }?.label ?: value

@Composable
private fun BindingEditor(
    detail: AlbumBindingDetail,
    state: AdminUiState,
    viewModel: AdminViewModel,
) {
    var albumName by remember(detail.id, detail.albumName) { mutableStateOf(detail.albumName) }
    var keyword by remember(detail.id, detail.keyword) { mutableStateOf(detail.keyword) }
    var enabled by remember(detail.id, detail.enabled) { mutableStateOf(detail.enabled) }
    var searchable by remember(detail.id, detail.searchable) { mutableStateOf(detail.searchable) }
    var searchVisible by remember(detail.id, detail.searchVisible) { mutableStateOf(detail.searchVisible) }
    var inWechat by remember(detail.id, detail.inWechatBrowsing) { mutableStateOf(detail.inWechatBrowsing) }
    var unlockMode by remember(detail.id, detail.unlockOpenMode) { mutableStateOf(detail.unlockOpenMode) }
    var linkMode by remember(detail.id, detail.linkMode) { mutableStateOf(detail.linkMode) }
    var dateMode by remember(detail.id, detail.dateMode) { mutableStateOf(detail.dateMode) }

    var albumTitle by remember(detail.id, detail.album.name) { mutableStateOf(detail.album.name) }
    var permission by remember(detail.id, detail.album.permission) { mutableStateOf(detail.album.permission) }
    var allowTourist by remember(detail.id, detail.album.allowTouristUpload) {
        mutableStateOf(detail.album.allowTouristUpload)
    }
    var domainSlug by remember(detail.id, detail.album.domainSlug) { mutableStateOf(detail.album.domainSlug) }
    var accessPassword by remember(detail.id) { mutableStateOf("") }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 40.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = viewModel::closeBinding) { Text("返回列表", color = PrimaryBlue) }
                Text(
                    text = detail.albumName.ifBlank { detail.albumId },
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        item {
            SectionCard("共享链接设置", "修改后立即生效") {
                FilterField("展示名称", albumName, { albumName = it }, Modifier.fillMaxWidth())
                FilterField("解锁关键词", keyword, { keyword = it }, Modifier.fillMaxWidth())
                ToggleRow("启用绑定", enabled) { enabled = it }
                ToggleRow("可搜索", searchable) { searchable = it }
                ToggleRow("搜索结果可见", searchVisible) { searchVisible = it }
                ToggleRow("微信内直接浏览", inWechat) { inWechat = it }
                Text("发放方式", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    LINK_MODE_OPTIONS.forEach { option ->
                        ChoiceChip(option.label, linkMode == option.value) { linkMode = option.value }
                    }
                }
                Text("可见范围", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    DATE_MODE_OPTIONS.forEach { option ->
                        ChoiceChip(option.label, dateMode == option.value) { dateMode = option.value }
                    }
                }
                Text("打开方式", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ChoiceChip("小程序内网页", unlockMode == "miniapp") { unlockMode = "miniapp" }
                    ChoiceChip("浏览器打开", unlockMode == "browser") { unlockMode = "browser" }
                }
                Button(
                    onClick = {
                        viewModel.saveBinding(
                            AlbumBindingUpdateRequest(
                                albumName = albumName,
                                keyword = keyword,
                                enabled = enabled,
                                searchable = searchable,
                                searchVisible = searchVisible,
                                inWechatBrowsing = inWechat,
                                unlockOpenMode = unlockMode,
                                linkMode = linkMode,
                                dateMode = dateMode,
                            ),
                        )
                    },
                    enabled = !state.bindingSaving,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(if (state.bindingSaving) "保存中" else "保存绑定设置")
                }
            }
        }

        item {
            SectionCard("相册属性", "${detail.album.imageCount} 张图片 · 图床相册 ${detail.albumId}") {
                FilterField("相册名称", albumTitle, { albumTitle = it }, Modifier.fillMaxWidth())
                Text("访问权限", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    PERMISSION_OPTIONS.forEach { option ->
                        ChoiceChip(option.label, permission == option.value) { permission = option.value }
                    }
                }
                FilterField("访问密码（留空不修改）", accessPassword, { accessPassword = it }, Modifier.fillMaxWidth())
                FilterField("域名标识", domainSlug, { domainSlug = it }, Modifier.fillMaxWidth())
                ToggleRow("允许游客上传", allowTourist) { allowTourist = it }
                Button(
                    onClick = viewModel::openImages,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("管理图片（${detail.album.imageCount}）")
                }
                Button(
                    onClick = {
                        viewModel.saveAlbumSettings(
                            AlbumSettingsUpdateRequest(
                                name = albumTitle,
                                permission = permission,
                                accessPassword = accessPassword.ifBlank { null },
                                allowTouristUpload = allowTourist,
                                domainSlug = domainSlug,
                            ),
                        )
                    },
                    enabled = !state.bindingSaving,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(if (state.bindingSaving) "保存中" else "保存相册属性")
                }
            }
        }

        item {
            if (state.bindingMessage != null) HintRow(state.bindingMessage)
            if (state.bindingError != null) HintRow(state.bindingError ?: "", error = true)
            if (detail.shareUrl.isNotBlank()) {
                Text(
                    text = detail.shareUrl,
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun AlbumImagesPane(state: AdminUiState, viewModel: AdminViewModel) {
    var editing by remember { mutableStateOf<com.shequn.quicksave.data.AlbumImageItem?>(null) }
    var noteText by remember { mutableStateOf("") }
    var pendingDelete by remember { mutableStateOf<com.shequn.quicksave.data.AlbumImageItem?>(null) }

    if (editing != null) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { editing = null },
            title = { Text("编辑手记", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
            text = {
                OutlinedTextField(
                    value = noteText,
                    onValueChange = { noteText = it },
                    label = { Text("手记内容（留空可清除）") },
                    singleLine = false,
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val target = editing
                        editing = null
                        if (target != null) viewModel.saveImageNote(target.id, noteText)
                    },
                ) { Text("保存", color = PrimaryBlue) }
            },
            dismissButton = {
                TextButton(onClick = { editing = null }) { Text("取消", color = TextMuted) }
            },
        )
    }

    if (pendingDelete != null) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { pendingDelete = null },
            title = { Text("删除图片", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
            text = { Text("删除后不可恢复，确认删除？", style = MaterialTheme.typography.bodyMedium, color = TextSecondary) },
            confirmButton = {
                TextButton(
                    onClick = {
                        val target = pendingDelete
                        pendingDelete = null
                        if (target != null) viewModel.deleteImage(target.id)
                    },
                ) { Text("删除", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { pendingDelete = null }) { Text("取消", color = TextMuted) }
            },
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 40.dp, top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = viewModel::closeImages) { Text("返回设置", color = PrimaryBlue) }
                Text(
                    text = "相册图片（${state.imagesTotal}）",
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                    modifier = Modifier.weight(1f),
                )
            }
        }
        item {
            if (state.imageMessage != null) HintRow(state.imageMessage)
            if (state.imagesError != null) HintRow(state.imagesError ?: "", error = true)
        }
        items(state.images, key = { it.id }) { image ->
            AlbumImageRow(
                image = image,
                busy = state.imageBusy == image.id,
                onNote = {
                    editing = image
                    noteText = image.remarks
                },
                onDelete = { pendingDelete = image },
            )
        }
        item {
            LoadingHint(state.imagesLoading, state.images.isEmpty(), "暂无图片")
            MoreButton(state.imagesLoading, state.images.size, state.imagesTotal) {
                viewModel.loadImages(reset = false)
            }
        }
    }
}

@Composable
private fun AlbumImageRow(
    image: com.shequn.quicksave.data.AlbumImageItem,
    busy: Boolean,
    onNote: () -> Unit,
    onDelete: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(PanelRaised)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Text(
            text = image.name.ifBlank { image.id },
            style = MaterialTheme.typography.bodyMedium,
            color = TextPrimary,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        if (image.remarks.isNotBlank()) {
            Text(
                text = image.remarks,
                style = MaterialTheme.typography.labelSmall,
                color = AccentMint,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(
                text = image.createdAt.orEmpty().replace("T", " ").take(16),
                style = MaterialTheme.typography.labelSmall,
                color = TextMuted,
                modifier = Modifier.weight(1f),
            )
            Text(image.status, style = MaterialTheme.typography.labelSmall, color = TextMuted)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = onNote, enabled = !busy) { Text("编辑手记") }
            OutlinedButton(onClick = onDelete, enabled = !busy) {
                Text("删除", color = Danger)
            }
            if (busy) {
                CircularProgressIndicator(
                    modifier = Modifier
                        .padding(top = 8.dp)
                        .size(16.dp),
                    color = PrimaryBlue,
                    strokeWidth = 2.dp,
                )
            }
        }
    }
}

private val INTERMEDIATE_STATUS_OPTIONS = listOf(
    "" to "全部",
    "pending" to "待补入",
    "published" to "已补入",
    "failed" to "失败",
)

private fun intermediateStatusLabel(status: String): String = when (status) {
    "pending" -> "待补入"
    "published" -> "已补入"
    "failed" -> "失败"
    else -> status.ifBlank { "-" }
}

private fun intermediateStatusColor(status: String): Color = when (status) {
    "pending" -> Warning
    "published" -> AccentMint
    "failed" -> Danger
    else -> TextMuted
}

@Composable
private fun IntermediatePane(state: AdminUiState, viewModel: AdminViewModel) {
    var pendingDelete by remember { mutableStateOf<AdminIntermediateItem?>(null) }
    val settings = state.intermediateSettings
    var publishHour by remember(settings) { mutableStateOf(settings?.publishHour ?: 3) }
    var publishMinute by remember(settings) { mutableStateOf(settings?.publishMinute ?: 0) }
    var batchSize by remember(settings) { mutableStateOf(settings?.batchSize ?: 30) }
    var autoPlanEnabled by remember(settings) { mutableStateOf((settings?.autoPlanEnabled ?: 1) != 0) }
    val plan = state.intermediatePlan
    val planDay = plan?.days?.firstOrNull { it.day == state.intermediatePlanDay } ?: plan?.days?.firstOrNull()
    val swapTarget = state.intermediatePlanSwapTarget

    if (swapTarget != null) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { viewModel.closeIntermediatePlanSwap() },
            title = { Text("更换图片", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        "选择未排期的待补入图片，顶替「${swapTarget.title.ifBlank { swapTarget.noteId }}」。",
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextSecondary,
                    )
                    if (state.intermediatePlanPool.isEmpty()) {
                        Text("未排期池为空", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                    } else {
                        androidx.compose.foundation.lazy.grid.LazyVerticalGrid(
                            columns = androidx.compose.foundation.lazy.grid.GridCells.Fixed(3),
                            modifier = Modifier.heightIn(max = 320.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(state.intermediatePlanPool, key = { "pool-${it.id}" }) { candidate ->
                                Column(
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(8.dp))
                                        .clickable(enabled = !state.intermediatePlanBusy) {
                                            viewModel.swapIntermediatePlanItem(candidate.id)
                                        },
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                ) {
                                    AsyncImage(
                                        model = candidate.thumb.ifBlank { candidate.url },
                                        contentDescription = null,
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .height(88.dp)
                                            .clip(RoundedCornerShape(8.dp)),
                                        contentScale = ContentScale.Crop,
                                    )
                                    Text(
                                        text = (candidate.title.ifBlank { candidate.noteId }).take(10),
                                        style = MaterialTheme.typography.labelSmall,
                                        color = TextMuted,
                                        maxLines = 1,
                                    )
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { viewModel.closeIntermediatePlanSwap() }) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }

    if (pendingDelete != null) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { pendingDelete = null },
            title = { Text("删除中间库记录", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
            text = {
                Text(
                    "删除后不会再自动补入公共分享。",
                    style = MaterialTheme.typography.bodyMedium,
                    color = TextSecondary,
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val target = pendingDelete
                        pendingDelete = null
                        if (target != null) viewModel.deleteIntermediate(target)
                    },
                ) { Text("删除", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { pendingDelete = null }) { Text("取消", color = TextMuted) }
            },
        )
    }

    LazyVerticalGrid(
        columns = GridCells.Fixed(3),
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp, top = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item(span = { GridItemSpan(maxLineSpan) }) {
            SectionCard(
                "中间库",
                "推送到「公共分享」的图片会先进入中间库，按设置的时间与数量随机补入相册；同一笔记的图片会优先一起补入。",
            ) {
                HintRow(state.intermediateMessage.orEmpty())
                HintRow(state.intermediateError.orEmpty(), error = true)
            }
        }

        item(span = { GridItemSpan(maxLineSpan) }) {
            SectionCard("抽取设置", "每天到点自动执行一次") {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        "补入时间",
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextPrimary,
                        modifier = Modifier.weight(1f),
                    )
                    StepperControl(
                        publishHour, 0, 23, "时", !state.intermediateSettingsSaving,
                    ) { publishHour = it }
                    StepperControl(
                        publishMinute, 0, 59, "分", !state.intermediateSettingsSaving,
                    ) { publishMinute = it }
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        "每次随机抽取",
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextPrimary,
                        modifier = Modifier.weight(1f),
                    )
                    StepperControl(
                        batchSize, 1, 200, "张", !state.intermediateSettingsSaving,
                    ) { batchSize = it }
                }
                Row(
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Button(
                        onClick = {
                            viewModel.saveIntermediateSettings(
                                publishHour,
                                publishMinute,
                                batchSize,
                                if (autoPlanEnabled) 1 else 0,
                            )
                        },
                        enabled = !state.intermediateSettingsSaving,
                    ) {
                        Text(if (state.intermediateSettingsSaving) "保存中…" else "保存设置")
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(
                            checked = autoPlanEnabled,
                            onCheckedChange = { autoPlanEnabled = it },
                            enabled = !state.intermediateSettingsSaving,
                        )
                        Text(
                            "补入前自动规划",
                            style = MaterialTheme.typography.labelMedium,
                            color = TextPrimary,
                        )
                    }
                    Text(
                        "同一笔记优先成组",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
            }
        }

        item(span = { GridItemSpan(maxLineSpan) }) {
            SectionCard(
                "未来 7 天规划",
                "未排期内容可一键写入排期；支持换图与移出。当前未排期 ${plan?.unscheduledCount ?: 0} 张",
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    (plan?.days ?: emptyList()).forEach { day ->
                        ChoiceChip(
                            label = "${day.label} ${day.count}",
                            selected = day.day == (planDay?.day ?: ""),
                        ) {
                            viewModel.setIntermediatePlanDay(day.day)
                        }
                    }
                    Spacer(modifier = Modifier.weight(1f))
                    OutlinedButton(
                        onClick = { viewModel.loadIntermediatePlan() },
                        enabled = !state.intermediatePlanLoading && !state.intermediatePlanBusy,
                    ) { Text("刷新") }
                    Button(
                        onClick = viewModel::autoPlanIntermediate,
                        enabled = !state.intermediatePlanLoading && !state.intermediatePlanBusy,
                    ) {
                        Text(if (state.intermediatePlanBusy) "规划中…" else "自动规划")
                    }
                }
                if (planDay == null) {
                    Text(
                        if (state.intermediatePlanLoading) "加载中…" else "暂无规划数据",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextMuted,
                    )
                } else if (planDay.items.isEmpty()) {
                    Text("${planDay.label}暂无计划条目", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                } else {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        planDay.items.forEach { item ->
                            Column(
                                modifier = Modifier.width(104.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                AsyncImage(
                                    model = item.thumb.ifBlank { item.url },
                                    contentDescription = item.title,
                                    modifier = Modifier
                                        .size(96.dp)
                                        .clip(RoundedCornerShape(8.dp)),
                                    contentScale = ContentScale.Crop,
                                )
                                Text(
                                    text = (item.title.ifBlank { item.noteId }).take(12),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = TextMuted,
                                    maxLines = 1,
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    TextButton(
                                        onClick = { viewModel.openIntermediatePlanSwap(item) },
                                        enabled = !state.intermediatePlanBusy,
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp),
                                    ) { Text("换图", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue) }
                                    TextButton(
                                        onClick = { viewModel.unscheduleIntermediatePlanItem(item) },
                                        enabled = !state.intermediatePlanBusy,
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp),
                                    ) { Text("移出", style = MaterialTheme.typography.labelSmall, color = TextMuted) }
                                }
                            }
                        }
                    }
                }
            }
        }

        item(span = { GridItemSpan(maxLineSpan) }) {
            SectionCard("中间库内容", "当前筛选下共 ${state.intermediateTotal} 条") {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    INTERMEDIATE_STATUS_OPTIONS.forEach { (value, label) ->
                        ChoiceChip(label, state.intermediateStatus == value) {
                            viewModel.setIntermediateStatus(value)
                        }
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Spacer(modifier = Modifier.weight(1f))
                    OutlinedButton(
                        onClick = { viewModel.loadIntermediate(reset = true) },
                        enabled = !state.intermediateLoading,
                    ) { Text("刷新") }
                    Button(
                        onClick = viewModel::supplementIntermediate,
                        enabled = !state.intermediateSupplementing,
                    ) {
                        Text(
                            if (state.intermediateSupplementing) {
                                "补入中…"
                            } else {
                                "立即补充 ${settings?.batchSize ?: 30} 张"
                            },
                        )
                    }
                }
            }
        }

        items(state.intermediate, key = { it.id }) { item ->
            IntermediateGridCell(
                item = item,
                busy = state.intermediateBusy,
                onRetry = { viewModel.retryIntermediate(item) },
                onDelete = { pendingDelete = item },
            )
        }

        item(span = { GridItemSpan(maxLineSpan) }) {
            LoadingHint(
                loading = state.intermediateLoading,
                empty = state.intermediate.isEmpty(),
                emptyText = "中间库暂无记录",
            )
            MoreButton(
                loading = state.intermediateLoading,
                count = state.intermediate.size,
                total = state.intermediateTotal,
            ) { viewModel.loadIntermediate(reset = false) }
        }
    }
}

@Composable
private fun StepperControl(
    value: Int,
    min: Int,
    max: Int,
    unit: String,
    enabled: Boolean,
    onChange: (Int) -> Unit,
) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        OutlinedButton(
            onClick = { onChange((value - 1).coerceAtLeast(min)) },
            enabled = enabled && value > min,
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
        ) { Text("−") }
        Text(
            text = "$value $unit",
            style = MaterialTheme.typography.titleSmall,
            color = TextPrimary,
            textAlign = TextAlign.Center,
            modifier = Modifier.width(56.dp),
        )
        OutlinedButton(
            onClick = { onChange((value + 1).coerceAtMost(max)) },
            enabled = enabled && value < max,
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
        ) { Text("+") }
    }
}

@Composable
private fun IntermediateGridCell(
    item: AdminIntermediateItem,
    busy: Boolean,
    onRetry: () -> Unit,
    onDelete: () -> Unit,
) {
    var menuOpen by remember { mutableStateOf(false) }
    Box(modifier = Modifier.fillMaxWidth()) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(1f)
                .clip(RoundedCornerShape(12.dp))
                .background(PanelRaised)
                .clickable { menuOpen = true },
        ) {
            NetworkImage(
                url = item.thumb.ifBlank { item.url },
                contentDescription = item.title,
                kind = ThumbKind.Small,
                modifier = Modifier.fillMaxSize(),
            )
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(6.dp)
                    .size(10.dp)
                    .background(intermediateStatusColor(item.status), CircleShape),
            )
            if (item.mediaType == "video") {
                Box(
                    modifier = Modifier
                        .align(Alignment.BottomStart)
                        .padding(6.dp)
                        .size(18.dp)
                        .background(Color.Black.copy(alpha = 0.55f), CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = "▶",
                        style = MaterialTheme.typography.labelSmall,
                        color = Color.White,
                    )
                }
            }
        }
        DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
            DropdownMenuItem(
                text = {
                    Text(
                        text = intermediateStatusLabel(item.status),
                        style = MaterialTheme.typography.bodyMedium,
                        color = intermediateStatusColor(item.status),
                    )
                },
                enabled = false,
                onClick = {},
            )
            if (item.status == "failed" && item.lastError.isNotBlank()) {
                DropdownMenuItem(
                    text = {
                        Text(
                            text = item.lastError,
                            style = MaterialTheme.typography.bodySmall,
                            color = Danger,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    },
                    enabled = false,
                    onClick = {},
                )
            }
            if (item.status == "failed") {
                DropdownMenuItem(
                    text = { Text("重试") },
                    onClick = {
                        menuOpen = false
                        onRetry()
                    },
                    enabled = !busy,
                )
            }
            DropdownMenuItem(
                text = { Text("删除", color = Danger) },
                onClick = {
                    menuOpen = false
                    onDelete()
                },
                enabled = !busy,
            )
        }
    }
}
