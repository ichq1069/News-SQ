package com.shequn.gallery.ui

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
import com.shequn.gallery.BuildConfig
import com.shequn.gallery.data.AppUpdater
import androidx.compose.ui.graphics.Color

@Composable
fun GalleryUpdateDialog() {
    val context = LocalContext.current
    val state by AppUpdater.state.collectAsStateWithLifecycle()

    LaunchedEffect(state.toast) {
        state.toast?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            AppUpdater.consumeToast()
        }
    }

    LaunchedEffect(state.ready) {
        if (state.ready != null) {
            AppUpdater.install(context)
        }
    }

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
        onDismissRequest = {
            if (!state.force) AppUpdater.dismiss()
        },
        title = {
            Text(if (state.ready != null) "下载完成" else "发现新版本 ${state.versionName}")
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
                    )
                } else if (state.ready != null) {
                    Text("安装包已下载完成，正在打开系统安装页…")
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
                    )
                    if (state.force) {
                        Text(
                            text = "本次为强制更新，请先升级后继续使用",
                            color = Color(0xFFFF6B6B),
                            style = MaterialTheme.typography.labelSmall,
                        )
                    }
                }
                state.error?.let {
                    Text(it, color = Color(0xFFFF6B6B), style = MaterialTheme.typography.labelSmall)
                }
            }
        },
        confirmButton = {
            when {
                state.downloading -> TextButton(onClick = {}, enabled = false) {
                    Text("下载中")
                }
                state.ready != null -> TextButton(onClick = { AppUpdater.install(context) }) {
                    Text("打开安装页")
                }
                else -> TextButton(onClick = { AppUpdater.download(context) }) {
                    Text("立即更新")
                }
            }
        },
        dismissButton = {
            if (state.ready != null) {
                TextButton(onClick = { AppUpdater.dismiss() }) { Text("稍后") }
            } else if (!state.downloading && !state.force) {
                TextButton(onClick = { AppUpdater.dismiss() }) { Text("稍后") }
            }
        },
    )
}
