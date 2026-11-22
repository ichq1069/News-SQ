package com.shequn.quicksave.ui.settings

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import coil.imageLoader
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.BuildConfig
import com.shequn.quicksave.FloatingIconService
import com.shequn.quicksave.data.ApiHost
import com.shequn.quicksave.data.AppUpdater
import com.shequn.quicksave.data.FeaturePermissionAuditor
import com.shequn.quicksave.data.StbAlbum
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.StbAlbumPickerDialog
import com.shequn.quicksave.ui.containerFactory
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun ConfigRoute(container: AppContainer, onBack: () -> Unit) {
    val viewModel: ConfigViewModel = viewModel(
        factory = containerFactory<ConfigViewModel>(container) {
            ConfigViewModel(it.repository, it.stbPreferences)
        },
    )
    val state by viewModel.state.collectAsStateWithLifecycle()
    ConfigScreen(
        state = state,
        onBack = onBack,
        onOpenAlbumPicker = viewModel::openAlbumPicker,
        onDismissAlbumPicker = viewModel::dismissAlbumPicker,
        onSelectDefaultAlbum = viewModel::setDefaultAlbum,
        onRetryAlbums = viewModel::loadAlbums,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ConfigScreen(
    state: ConfigUiState,
    onBack: () -> Unit,
    onOpenAlbumPicker: () -> Unit,
    onDismissAlbumPicker: () -> Unit,
    onSelectDefaultAlbum: (StbAlbum?) -> Unit,
    onRetryAlbums: () -> Unit,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var overlayGranted by remember { mutableStateOf(Settings.canDrawOverlays(context)) }
    var floatingEnabled by remember { mutableStateOf(FloatingIconService.isEnabled(context)) }
    var notifyGranted by remember {
        mutableStateOf(
            Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
                ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.POST_NOTIFICATIONS,
                ) == PackageManager.PERMISSION_GRANTED,
        )
    }
    var pendingEnable by remember { mutableStateOf(false) }
    var cacheBytes by remember { mutableStateOf(configCacheSize(context)) }
    var confirmClearCache by remember { mutableStateOf(false) }
    var activeHost by remember { mutableStateOf(ApiHost.activeHost()) }
    var autoLine by remember { mutableStateOf(ApiHost.isAuto()) }
    var probing by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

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
                notifyGranted = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
                    ContextCompat.checkSelfPermission(
                        context,
                        Manifest.permission.POST_NOTIFICATIONS,
                    ) == PackageManager.PERMISSION_GRANTED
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
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = { Text("配置", style = MaterialTheme.typography.titleMedium, color = TextPrimary) },
                navigationIcon = {
                    TextButton(onClick = onBack) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 32.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                item {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clipCard()
                            .padding(horizontal = 16.dp, vertical = 6.dp),
                    ) {
                        ConfigInfoRow("当前线路", activeHost)
                        ConfigInfoRow("App 版本", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})")
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 2.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("版本更新", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                            TextButton(
                                onClick = { AppUpdater.check(context, manual = true) },
                                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                            ) {
                                Text("检查更新", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                            }
                        }
                        androidx.compose.material3.HorizontalDivider(color = Line.copy(alpha = 0.45f))
                        ConfigInfoRow("内容同步", "与网页工作台共用内容库")
                        ConfigInfoRow("支持平台", "小红书 / 抖音 / 微博 / X / Instagram / 公众号", last = true)
                    }
                }

                item {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clipCard()
                            .padding(16.dp),
                    ) {
                        Text("服务线路", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                        Text(
                            text = if (autoLine) "自动选择：启动与重新测速时选择延迟最低的线路" else "已手动锁定，不再自动切换",
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 4.dp),
                        )
                        Row(
                            modifier = Modifier.padding(top = 12.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            OutlinedButton(
                                onClick = {
                                    ApiHost.setAuto()
                                    autoLine = true
                                    activeHost = ApiHost.activeHost()
                                    probing = true
                                    scope.launch {
                                        val best = withContext(Dispatchers.IO) { ApiHost.probeBlocking() }
                                        probing = false
                                        best?.let { activeHost = it }
                                    }
                                },
                                shape = RoundedCornerShape(12.dp),
                                border = androidx.compose.foundation.BorderStroke(
                                    1.dp,
                                    if (autoLine) AccentMint.copy(alpha = 0.6f) else Line,
                                ),
                                colors = ButtonDefaults.outlinedButtonColors(
                                    contentColor = if (autoLine) AccentMint else TextPrimary,
                                ),
                            ) {
                                Text(if (probing && autoLine) "测速中" else "自动", style = MaterialTheme.typography.labelLarge)
                            }
                            ApiHost.options.forEach { host ->
                                OutlinedButton(
                                    onClick = {
                                        ApiHost.setManual(host)
                                        autoLine = false
                                        activeHost = host
                                    },
                                    shape = RoundedCornerShape(12.dp),
                                    border = androidx.compose.foundation.BorderStroke(
                                        1.dp,
                                        if (!autoLine && activeHost == host) AccentMint.copy(alpha = 0.6f) else Line,
                                    ),
                                    colors = ButtonDefaults.outlinedButtonColors(
                                        contentColor = if (!autoLine && activeHost == host) AccentMint else TextPrimary,
                                    ),
                                ) {
                                    Text(
                                        text = if (host.contains("dhso")) "国内" else "国际",
                                        style = MaterialTheme.typography.labelLarge,
                                    )
                                }
                            }
                        }
                        Text(
                            text = activeHost,
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 8.dp),
                        )
                    }
                }

                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clipCard()
                            .padding(16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "浮窗快捷入口",
                                style = MaterialTheme.typography.titleMedium,
                                color = TextPrimary,
                            )
                            Text(
                                text = when {
                                    floatingEnabled && !overlayGranted ->
                                        "悬浮窗权限已丢失，小图标无法显示。点右侧重新授权"
                                    floatingEnabled && !notifyGranted ->
                                        "浮窗已开启，但通知权限被关闭，结果可能看不到"
                                    floatingEnabled ->
                                        "浮窗已开启，点击小图标可直接回到速存页"
                                    !overlayGranted ->
                                        "需要授予悬浮窗权限后开启"
                                    else ->
                                        "在任意应用上显示“存”小图标，一键回到速存页"
                                },
                                style = MaterialTheme.typography.labelSmall,
                                color = if (floatingEnabled && (!overlayGranted || !notifyGranted)) {
                                    Danger
                                } else {
                                    TextMuted
                                },
                                modifier = Modifier.padding(top = 4.dp),
                            )
                        }
                        OutlinedButton(
                            onClick = {
                                when {
                                    floatingEnabled && !overlayGranted -> {
                                        // 权限被收回：先去授权，开关保持开启，回前台后自动恢复
                                        pendingEnable = true
                                        overlayLauncher.launch(
                                            FloatingIconService.overlaySettingsIntent(context),
                                        )
                                    }
                                    floatingEnabled -> {
                                        FloatingIconService.stop(context)
                                        FloatingIconService.setEnabled(context, false)
                                        floatingEnabled = false
                                    }
                                    !Settings.canDrawOverlays(context) -> {
                                        pendingEnable = true
                                        overlayLauncher.launch(
                                            FloatingIconService.overlaySettingsIntent(context),
                                        )
                                    }
                                    else -> {
                                        if (
                                            Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                                            ContextCompat.checkSelfPermission(
                                                context,
                                                Manifest.permission.POST_NOTIFICATIONS,
                                            ) != PackageManager.PERMISSION_GRANTED
                                        ) {
                                            notificationLauncher.launch(
                                                Manifest.permission.POST_NOTIFICATIONS,
                                            )
                                        }
                                        FloatingIconService.setEnabled(context, true)
                                        FloatingIconService.startIfPermitted(context)
                                        floatingEnabled = true
                                    }
                                }
                            },
                            shape = RoundedCornerShape(12.dp),
                            border = androidx.compose.foundation.BorderStroke(
                                1.dp,
                                if (floatingEnabled && overlayGranted) {
                                    AccentMint.copy(alpha = 0.5f)
                                } else {
                                    Line
                                },
                            ),
                            colors = ButtonDefaults.outlinedButtonColors(
                                contentColor = when {
                                    floatingEnabled && !overlayGranted -> Danger
                                    floatingEnabled -> AccentMint
                                    else -> TextPrimary
                                },
                            ),
                        ) {
                            Text(
                                text = when {
                                    floatingEnabled && !overlayGranted -> "去授权"
                                    floatingEnabled -> "关闭"
                                    else -> "开启"
                                },
                                style = MaterialTheme.typography.labelLarge,
                            )
                        }
                    }
                }

                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clipCard()
                            .padding(16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "默认推送相册",
                                style = MaterialTheme.typography.titleMedium,
                                color = TextPrimary,
                            )
                            Text(
                                text = state.defaultAlbum?.name?.takeIf { it.isNotBlank() }
                                    ?: "未设置，推送时默认使用作者名作为相册",
                                style = MaterialTheme.typography.labelSmall,
                                color = if (state.defaultAlbum == null) TextMuted else AccentMint,
                                modifier = Modifier.padding(top = 4.dp),
                            )
                        }
                        OutlinedButton(
                            onClick = onOpenAlbumPicker,
                            shape = RoundedCornerShape(12.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, Line),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = TextPrimary),
                        ) {
                            Text("选择", style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }

                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clipCard()
                            .padding(16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "清除缓存",
                                style = MaterialTheme.typography.titleMedium,
                                color = TextPrimary,
                            )
                            Text(
                                text = "图片预览缓存 ${configFormatCacheSize(cacheBytes)}，清除后重新加载",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                                modifier = Modifier.padding(top = 4.dp),
                            )
                        }
                        OutlinedButton(
                            onClick = {
                                if (cacheBytes <= 0L) {
                                    Toast.makeText(context, "暂无缓存", Toast.LENGTH_SHORT).show()
                                } else {
                                    confirmClearCache = true
                                }
                            },
                            shape = RoundedCornerShape(12.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, Line),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = TextPrimary),
                        ) {
                            Text("清除", style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }
            }
        }
    }

    if (state.albumPickerOpen) {
        StbAlbumPickerDialog(
            title = "选择默认推送相册",
            albums = state.albums,
            loading = state.albumsLoading,
            error = state.albumsError,
            selectedId = state.defaultAlbum?.id,
            allowClear = true,
            onDismiss = onDismissAlbumPicker,
            onRetry = onRetryAlbums,
            onSelect = onSelectDefaultAlbum,
        )
    }

    if (confirmClearCache) {
        AlertDialog(
            onDismissRequest = { confirmClearCache = false },
            containerColor = Panel,
            titleContentColor = TextPrimary,
            textContentColor = TextMuted,
            title = { Text("清除图片缓存？") },
            text = { Text("已缓存的图片会被删除，下次浏览时重新加载。") },
            confirmButton = {
                TextButton(
                    onClick = {
                        configClearImageCache(context)
                        cacheBytes = configCacheSize(context)
                        confirmClearCache = false
                        Toast.makeText(context, "缓存已清除", Toast.LENGTH_SHORT).show()
                    },
                ) { Text("清除", color = AccentMint) }
            },
            dismissButton = {
                TextButton(onClick = { confirmClearCache = false }) { Text("取消", color = TextMuted) }
            },
        )
    }
}

private fun Modifier.clipCard(): Modifier = this
    .background(Panel, RoundedCornerShape(20.dp))
    .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(20.dp))

@Composable
private fun ConfigInfoRow(label: String, value: String, last: Boolean = false) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 9.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = TextMuted)
        Text(
            value,
            style = MaterialTheme.typography.bodySmall,
            color = TextPrimary,
            modifier = Modifier.padding(start = 16.dp),
        )
    }
    if (!last) {
        androidx.compose.material3.HorizontalDivider(color = Line.copy(alpha = 0.45f))
    }
}

private fun configCacheSize(context: android.content.Context): Long =
    runCatching { context.imageLoader.diskCache?.size ?: 0L }.getOrDefault(0L)

private fun configClearImageCache(context: android.content.Context) {
    runCatching { context.imageLoader.memoryCache?.clear() }
    runCatching { context.imageLoader.diskCache?.clear() }
    context.cacheDir.listFiles()?.forEach { file -> runCatching { file.deleteRecursively() } }
}

private fun configFormatCacheSize(bytes: Long): String = when {
    bytes >= 1024L * 1024L * 1024L -> String.format("%.1f GB", bytes / (1024.0 * 1024.0 * 1024.0))
    bytes >= 1024L * 1024L -> String.format("%.1f MB", bytes / (1024.0 * 1024.0))
    bytes >= 1024L -> String.format("%.0f KB", bytes / 1024.0)
    else -> "$bytes B"
}
