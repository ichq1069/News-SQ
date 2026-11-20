package com.shequn.quicksave.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import com.google.gson.Gson
import com.shequn.quicksave.BuildConfig
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request

data class AppVersionInfo(
    val versionCode: Int = 0,
    val versionName: String = "",
    val url: String = "",
    val notes: String = "",
)

object AppUpdater {
    data class UiState(
        val visible: Boolean = false,
        val checking: Boolean = false,
        val downloading: Boolean = false,
        val progress: Float = 0f,
        val versionName: String = "",
        val notes: String = "",
        val url: String = "",
        val ready: File? = null,
        val error: String? = null,
        val toast: String? = null,
    )

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val gson = Gson()
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    // APK 体积大，单线读超时放宽；断流由外层换 host 重试
    private val downloadClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .build()

    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()
    private var autoChecked = false

    fun check(context: Context, manual: Boolean = false) {
        val current = _state.value
        if (current.checking || current.downloading) return
        if (!manual && autoChecked) return
        if (!manual) autoChecked = true
        _state.value = current.copy(checking = true, error = null)
        scope.launch {
            val info = runCatching { fetchVersion() }.getOrNull()
            if (info == null) {
                _state.value = _state.value.copy(
                    checking = false,
                    toast = if (manual) "检查更新失败，请稍后重试" else null,
                )
                return@launch
            }
            val newer = info.versionCode > BuildConfig.VERSION_CODE
            if (newer) {
                _state.value = UiState(
                    visible = true,
                    versionName = info.versionName,
                    notes = info.notes,
                    url = info.url,
                )
            } else {
                _state.value = _state.value.copy(
                    checking = false,
                    toast = if (manual) "已是最新版本 ${BuildConfig.VERSION_NAME}" else null,
                )
            }
        }
    }

    private fun fetchVersion(): AppVersionInfo {
        var lastError: Throwable? = null
        for (host in ApiHost.candidates()) {
            try {
                val request = Request.Builder()
                    .url("https://$host/dl/version.json?t=${System.currentTimeMillis()}")
                    .header("Cache-Control", "no-cache")
                    .build()
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) throw IOException("HTTP ${response.code}")
                    val body = response.body?.string().orEmpty()
                    if (body.isBlank()) throw IOException("empty response")
                    return gson.fromJson(body, AppVersionInfo::class.java)
                }
            } catch (error: Throwable) {
                lastError = error
            }
        }
        throw lastError ?: IOException("版本服务不可用")
    }

    fun download(context: Context) {
        val current = _state.value
        if (current.downloading || current.url.isBlank()) return
        _state.value = current.copy(downloading = true, progress = 0f, error = null)
        val appContext = context.applicationContext
        scope.launch {
            val dir = File(appContext.cacheDir, "update").apply { mkdirs() }
            val name = current.url.substringAfterLast('/')
                .ifBlank { "quicksave-${current.versionName}.apk" }
            val target = File(dir, name)
            var lastError: Throwable? = null
            for (host in downloadHosts(current.url)) {
                try {
                    val resolved = rewriteHost(current.url, host)
                    downloadTo(resolved, target)
                    if (target.length() <= 0L) throw IOException("下载文件为空")
                    ApiHost.select(host)
                    _state.value = _state.value.copy(
                        downloading = false,
                        progress = 1f,
                        ready = target,
                    )
                    return@launch
                } catch (error: Throwable) {
                    lastError = error
                    runCatching { target.delete() }
                    _state.value = _state.value.copy(progress = 0f)
                }
            }
            _state.value = _state.value.copy(
                downloading = false,
                error = "下载失败：${lastError?.message ?: "网络异常"}",
            )
        }
    }

    private fun downloadHosts(url: String): List<String> {
        val hosts = linkedSetOf<String>()
        ApiHost.candidates().forEach(hosts::add)
        runCatching { url.toHttpUrlOrNull()?.host }.getOrNull()?.let(hosts::add)
        return hosts.toList()
    }

    private fun rewriteHost(url: String, host: String): String {
        val parsed = url.toHttpUrlOrNull() ?: return url
        return parsed.newBuilder().host(host).build().toString()
    }

    private fun downloadTo(url: String, target: File) {
        val request = Request.Builder().url(url).header("Cache-Control", "no-cache").build()
        downloadClient.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw IOException("HTTP ${response.code}")
            val body = response.body ?: throw IOException("响应为空")
            val total = body.contentLength()
            body.byteStream().use { input ->
                target.outputStream().use { output ->
                    val buffer = ByteArray(64 * 1024)
                    var read = 0L
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        output.write(buffer, 0, count)
                        read += count
                        if (total > 0) {
                            _state.value = _state.value.copy(
                                progress = (read.toFloat() / total).coerceIn(0f, 1f),
                            )
                        }
                    }
                }
            }
        }
    }

    fun install(context: Context) {
        val file = _state.value.ready ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            !context.packageManager.canRequestPackageInstalls()
        ) {
            runCatching {
                context.startActivity(
                    Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:${context.packageName}"),
                    ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            }
            _state.value = _state.value.copy(toast = "请允许安装未知来源应用后，再点安装")
            return
        }
        runCatching {
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                file,
            )
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, "application/vnd.android.package-archive")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
        }.onFailure { error ->
            _state.value = _state.value.copy(
                toast = "无法启动安装：${error.message ?: "未知错误"}",
            )
        }
    }

    fun dismiss() {
        val current = _state.value
        if (current.downloading) return
        _state.value = current.copy(visible = false, error = null, ready = null)
    }

    fun consumeToast() {
        _state.value = _state.value.copy(toast = null)
    }
}
