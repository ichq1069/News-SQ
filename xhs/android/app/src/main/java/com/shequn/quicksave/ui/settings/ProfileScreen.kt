package com.shequn.quicksave.ui.settings

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import coil.imageLoader
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.BuildConfig
import com.shequn.quicksave.FloatingIconService
import com.shequn.quicksave.data.AccountPreferences
import com.shequn.quicksave.data.FeaturePermissionAuditor
import com.shequn.quicksave.data.QuickAccount
import com.shequn.quicksave.data.UiVersion
import com.shequn.quicksave.data.User
import com.shequn.quicksave.data.platformLabel
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.LogoMark
import com.shequn.quicksave.ui.components.StbAlbumPickerDialog
import com.shequn.quicksave.ui.containerFactory
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary

@Composable
fun ProfileRoute(
    container: AppContainer,
    user: User,
    onOpenConfig: () -> Unit,
    onOpenWechatDraft: () -> Unit,
) {
    val viewModel: ProfileViewModel = viewModel(
        factory = containerFactory<ProfileViewModel>(container) {
            ProfileViewModel(it.session, it.repository, it.accountPreferences, it.stbPreferences)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    ProfileScreen(
        container = container,
        user = user,
        accountState = state,
        onLogout = viewModel::logout,
        onRefreshAccounts = viewModel::loadAccounts,
        onOpenAccountDialog = viewModel::openDialog,
        onDismissAccountDialog = viewModel::dismissDialog,
        onSelectAccount = viewModel::selectAccount,
        onUseAutoAccount = viewModel::useAutoAccount,
        onOpenConfig = onOpenConfig,
        onOpenWechatDraft = onOpenWechatDraft,
    )
}

@Composable
private fun ProfileScreen(
    container: AppContainer,
    user: User,
    accountState: ProfileUiState,
    onLogout: () -> Unit,
    onRefreshAccounts: () -> Unit,
    onOpenAccountDialog: (String) -> Unit,
    onDismissAccountDialog: () -> Unit,
    onSelectAccount: (String, Long) -> Unit,
    onUseAutoAccount: (String) -> Unit,
    onOpenConfig: () -> Unit,
    onOpenWechatDraft: () -> Unit,
) {
    var confirmLogout by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var overlayGranted by remember { mutableStateOf(Settings.canDrawOverlays(context)) }
    var floatingEnabled by remember { mutableStateOf(FloatingIconService.isEnabled(context)) }
    var pendingEnable by remember { mutableStateOf(false) }
    var cacheBytes by remember { mutableStateOf(imageCacheSize(context)) }
    var confirmClearCache by remember { mutableStateOf(false) }
    var uiVersion by remember { mutableStateOf(container.uiVersionStore.read()) }

    val overlayLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { }
    val notificationLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                overlayGranted = Settings.canDrawOverlays(context)
                floatingEnabled = FloatingIconService.isEnabled(context)
                FeaturePermissionAuditor.runCheck(context)
                if (pendingEnable && overlayGranted) {
                    pendingEnable = false
                    FloatingIconService.setEnabled(context, true)
                    FloatingIconService.startIfPermitted(context)
                    floatingEnabled = true
                }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    AppBackground {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            item {
                Column {
                    Text(
                        text = "ACCOUNT",
                        style = MaterialTheme.typography.labelSmall,
                        color = AccentMint,
                    )
                    Text(
                        text = "我的",
                        style = MaterialTheme.typography.headlineMedium,
                        color = TextPrimary,
                        modifier = Modifier.padding(top = 4.dp),
                    )
                }
            }

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(22.dp))
                        .background(Panel)
                        .border(1.dp, Line, RoundedCornerShape(22.dp))
                        .padding(18.dp),
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        modifier = Modifier
                            .size(56.dp)
                            .clip(CircleShape)
                            .background(Brush.linearGradient(listOf(PrimaryBlue, AccentMint))),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = user.username.take(1).uppercase().ifBlank { "U" },
                            style = MaterialTheme.typography.headlineSmall,
                            color = Color(0xFF07111E),
                        )
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = user.username.ifBlank { "未命名账号" },
                            style = MaterialTheme.typography.titleLarge,
                            color = TextPrimary,
                        )
                        Text(
                            text = "ID ${user.id} · ${user.role}",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                    }
                    Text(
                        text = "在线",
                        style = MaterialTheme.typography.labelSmall,
                        color = AccentMint,
                        modifier = Modifier
                            .clip(CircleShape)
                            .background(AccentMint.copy(alpha = 0.1f))
                            .padding(horizontal = 10.dp, vertical = 4.dp),
                    )
                }
            }




            item {
                AccountSettingsCard(
                    state = accountState,
                    onRefresh = onRefreshAccounts,
                    onOpenDialog = onOpenAccountDialog,
                )
            }

            item {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(20.dp))
                        .background(Panel)
                        .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
                        .padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Column {
                        Text(
                            text = "界面版本",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                        )
                        Text(
                            text = "经典为现网旧版；新版为方向 A 墙式布局。切换后立即生效并记住选择。",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        UiVersionOption(
                            title = "经典",
                            subtitle = "旧版四 Tab",
                            selected = uiVersion == UiVersion.CLASSIC,
                            modifier = Modifier.weight(1f),
                            onClick = {
                                if (uiVersion != UiVersion.CLASSIC) {
                                    container.uiVersionStore.write(UiVersion.CLASSIC)
                                    uiVersion = UiVersion.CLASSIC
                                    context.findActivity()?.recreate()
                                }
                            },
                        )
                        UiVersionOption(
                            title = "新版",
                            subtitle = "方向 A · 墙即世界",
                            selected = uiVersion == UiVersion.NEXT,
                            modifier = Modifier.weight(1f),
                            onClick = {
                                if (uiVersion != UiVersion.NEXT) {
                                    container.uiVersionStore.write(UiVersion.NEXT)
                                    uiVersion = UiVersion.NEXT
                                    context.findActivity()?.recreate()
                                }
                            },
                        )
                    }
                }
            }


            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(20.dp))
                        .background(Panel)
                        .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
                        .clickable(onClick = onOpenWechatDraft)
                        .padding(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "公众号草稿",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                        )
                        Text(
                            text = "从内容库生成草稿并提交到公众号",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                    }
                    Text(
                        text = "进入",
                        style = MaterialTheme.typography.labelLarge,
                        color = PrimaryBlue,
                    )
                }
            }

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(20.dp))
                        .background(Panel)
                        .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
                        .clickable(onClick = onOpenConfig)
                        .padding(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "应用配置",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                        )
                        Text(
                            text = "浮窗、默认相册、缓存与版本信息",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                    }
                    Text(
                        text = "进入",
                        style = MaterialTheme.typography.labelLarge,
                        color = PrimaryBlue,
                    )
                }
            }

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(18.dp))
                        .background(Color(0xFF101B2C))
                        .padding(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    LogoMark(38)
                    Column {
                        Text(
                            text = "社群速存",
                            style = MaterialTheme.typography.titleMedium,
                            color = TextPrimary,
                        )
                        Text(
                            text = "SQ · 社群运营工作台",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 2.dp),
                        )
                    }
                }
            }

            item {
                OutlinedButton(
                    onClick = { confirmLogout = true },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(50.dp),
                    shape = RoundedCornerShape(14.dp),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Danger.copy(alpha = 0.45f)),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = Danger),
                ) {
                    Text("退出登录", style = MaterialTheme.typography.labelLarge)
                }
            }

            item {
                Spacer(modifier = Modifier.height(10.dp))
                Text(
                    text = "登录状态与本机绑定，退出后需重新输入账号密码。",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        }
    }


    accountState.dialogPlatform?.let { platform ->
        val accounts = accountState.accounts.filter { it.platform == platform }
        AlertDialog(
            onDismissRequest = onDismissAccountDialog,
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("选择${platformLabel(platform)}账号") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onUseAutoAccount(platform) }
                            .padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(
                            selected = accountState.selection[platform] == null,
                            onClick = { onUseAutoAccount(platform) },
                        )
                        Column(modifier = Modifier.padding(start = 6.dp)) {
                            Text("自动选择", style = MaterialTheme.typography.bodyMedium, color = TextPrimary)
                            Text(
                                "优先使用正常账号，失效时自动切换",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                            )
                        }
                    }
                    if (accounts.isEmpty()) {
                        Text(
                            text = "该平台还没有可用账号，请先在账号矩阵登录或导入 Cookie。",
                            style = MaterialTheme.typography.bodySmall,
                            color = TextMuted,
                            modifier = Modifier.padding(vertical = 8.dp),
                        )
                    } else {
                        accounts.forEach { account ->
                            AccountRow(
                                account = account,
                                selected = accountState.selection[platform] == account.id,
                                onClick = { onSelectAccount(platform, account.id) },
                            )
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = onDismissAccountDialog) { Text("关闭") }
            },
        )
    }


    if (confirmLogout) {
        AlertDialog(
            onDismissRequest = { confirmLogout = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextSecondary,
            title = { Text("退出登录？") },
            text = { Text("退出后需要重新登录才能继续保存链接和查看内容库。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmLogout = false
                        onLogout()
                    },
                ) {
                    Text("退出", color = Danger)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmLogout = false }) {
                    Text("取消", color = TextMuted)
                }
            },
        )
    }
}

@Composable
private fun UiVersionOption(
    title: String,
    subtitle: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(
                if (selected) PrimaryBlue.copy(alpha = 0.14f) else Color(0xFF101A2A),
            )
            .border(
                1.dp,
                if (selected) AccentMint.copy(alpha = 0.55f) else Line,
                RoundedCornerShape(14.dp),
            )
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 12.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(
            text = title,
            style = MaterialTheme.typography.titleSmall,
            color = if (selected) AccentMint else TextPrimary,
        )
        Text(
            text = subtitle,
            style = MaterialTheme.typography.labelSmall,
            color = if (selected) TextPrimary else TextMuted,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center,
        )
    }
}

@Composable
private fun AccountSettingsCard(
    state: ProfileUiState,
    onRefresh: () -> Unit,
    onOpenDialog: (String) -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "速存账号",
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                )
                Text(
                    text = "为各平台固定保存账号，失效时自动切换",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }
            TextButton(onClick = onRefresh, enabled = !state.loading) {
                if (state.loading) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        strokeWidth = 2.dp,
                        color = PrimaryBlue,
                    )
                } else {
                    Text("刷新", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                }
            }
        }
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            AccountPreferences.PLATFORMS.forEach { platform ->
                val selectedId = state.selection[platform]
                val selected = state.accounts.firstOrNull { it.id == selectedId }
                val expired = selected != null && !selected.usable
                val label = buildString {
                    append(platformLabel(platform))
                    append(" · ")
                    append(selected?.nickname?.takeIf { it.isNotBlank() } ?: "自动")
                    if (expired) append(" (已过期)")
                }
                FilterChip(
                    selected = selectedId != null,
                    onClick = { onOpenDialog(platform) },
                    label = {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelSmall,
                            maxLines = 1,
                        )
                    },
                    shape = CircleShape,
                    colors = FilterChipDefaults.filterChipColors(
                        containerColor = Color(0xFF101A2A),
                        labelColor = TextMuted,
                        selectedContainerColor = if (expired) {
                            Danger.copy(alpha = 0.18f)
                        } else {
                            PrimaryBlue.copy(alpha = 0.18f)
                        },
                        selectedLabelColor = if (expired) Danger else TextPrimary,
                    ),
                    border = FilterChipDefaults.filterChipBorder(
                        enabled = true,
                        selected = selectedId != null,
                        borderColor = Line,
                        selectedBorderColor = if (expired) {
                            Danger.copy(alpha = 0.5f)
                        } else {
                            PrimaryBlue.copy(alpha = 0.5f)
                        },
                    ),
                )
            }
        }
        if (!state.error.isNullOrBlank()) {
            Text(state.error, style = MaterialTheme.typography.labelSmall, color = Danger)
        }
    }
}

@Composable
private fun AccountRow(account: QuickAccount, selected: Boolean, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = selected, onClick = onClick)
        Column(modifier = Modifier.padding(start = 6.dp)) {
            Text(
                text = account.nickname.ifBlank { "账号 ${account.id}" },
                style = MaterialTheme.typography.bodyMedium,
                color = TextPrimary,
            )
            Text(
                text = accountStatusText(account),
                style = MaterialTheme.typography.labelSmall,
                color = if (account.usable) TextMuted else Danger,
            )
        }
    }
}

private fun accountStatusText(account: QuickAccount): String {
    val base = when (account.status) {
        "active" -> "正常"
        "expired" -> "已过期"
        "unknown", "" -> "状态未知"
        else -> account.status
    }
    val message = account.statusMessage.takeIf { it.isNotBlank() }
    return if (message == null) base else "$base · ${message.take(30)}"
}

@Composable
private fun InfoRow(label: String, value: String, last: Boolean = false) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 13.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodySmall,
            color = TextMuted,
        )
        Spacer(modifier = Modifier.weight(1f))
        Text(
            text = value,
            style = MaterialTheme.typography.bodySmall,
            color = TextSecondary,
        )
    }
    if (!last) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(1.dp)
                .background(Line.copy(alpha = 0.5f)),
        )
    }
}


private fun imageCacheSize(context: android.content.Context): Long =
    runCatching { context.imageLoader.diskCache?.size ?: 0L }.getOrDefault(0L)

private fun clearImageCache(context: android.content.Context) {
    runCatching { context.imageLoader.memoryCache?.clear() }
    runCatching { context.imageLoader.diskCache?.clear() }
    context.cacheDir.listFiles()?.forEach { file -> runCatching { file.deleteRecursively() } }
}

private fun formatCacheSize(bytes: Long): String = when {
    bytes >= 1024L * 1024L * 1024L -> String.format("%.1f GB", bytes / (1024.0 * 1024.0 * 1024.0))
    bytes >= 1024L * 1024L -> String.format("%.1f MB", bytes / (1024.0 * 1024.0))
    bytes >= 1024L -> String.format("%.0f KB", bytes / 1024.0)
    else -> "$bytes B"
}

private fun Context.findActivity(): Activity? {
    var current: Context = this
    while (current is ContextWrapper) {
        if (current is Activity) return current
        current = current.baseContext
    }
    return null
}
