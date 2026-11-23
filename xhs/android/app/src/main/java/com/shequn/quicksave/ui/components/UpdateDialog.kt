package com.shequn.quicksave.ui.components

import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shequn.quicksave.BuildConfig
import com.shequn.quicksave.data.AppUpdater
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary

@Composable
fun UpdateDialog() {
    val context = LocalContext.current
    val state by AppUpdater.state.collectAsStateWithLifecycle()

    LaunchedEffect(state.toast) {
        state.toast?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            AppUpdater.consumeToast()
        }
    }

    // 下载完成：直接拉起系统安装页，无需再点弹窗「安装」
    LaunchedEffect(state.ready) {
        if (state.ready != null) {
            AppUpdater.install(context)
        }
    }

    // 从「安装未知应用」设置页授权返回后自动续装
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner, state.ready) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME && state.ready != null) {
                AppUpdater.resumePendingInstall(context)
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    if (!state.visible) return

    AlertDialog(
        onDismissRequest = { AppUpdater.dismiss() },
        containerColor = Panel,
        titleContentColor = TextPrimary,
        textContentColor = TextSecondary,
        title = {
            Text(
                text = if (state.ready != null) "下载完成" else "发现新版本 ${state.versionName}",
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (state.downloading) {
                    Text("正在下载，请保持网络连接…")
                    LinearProgressIndicator(
                        progress = { state.progress },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text(
                        text = "${(state.progress * 100).toInt()}%",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                } else if (state.ready != null) {
                    Text(
                        text = if (state.error != null) {
                            "安装包已就绪。"
                        } else {
                            "安装包已下载完成，正在打开系统安装页…"
                        },
                    )
                } else {
                    Text(
                        text = if (state.notes.isBlank()) {
                            "当前版本 ${BuildConfig.VERSION_NAME}，建议更新后使用。"
                        } else {
                            state.notes
                        },
                    )
                    Text(
                        text = "当前版本 ${BuildConfig.VERSION_NAME}",
                        style = MaterialTheme.typography.labelSmall,
                        color = TextMuted,
                    )
                }
                state.error?.let {
                    Text(it, color = Danger, style = MaterialTheme.typography.labelSmall)
                }
            }
        },
        confirmButton = {
            when {
                state.downloading -> TextButton(onClick = {}, enabled = false) {
                    Text("下载中", color = TextMuted)
                }
                state.ready != null -> TextButton(onClick = { AppUpdater.install(context) }) {
                    Text("打开安装页", color = PrimaryBlue)
                }
                else -> TextButton(onClick = { AppUpdater.download(context) }) {
                    Text("立即更新", color = PrimaryBlue)
                }
            }
        },
        dismissButton = {
            if (state.ready != null) {
                TextButton(onClick = { AppUpdater.dismiss() }) {
                    Text("稍后", color = TextMuted)
                }
            } else if (!state.downloading) {
                TextButton(onClick = { AppUpdater.dismiss() }) {
                    Text("稍后", color = TextMuted)
                }
            }
        },
    )
}
