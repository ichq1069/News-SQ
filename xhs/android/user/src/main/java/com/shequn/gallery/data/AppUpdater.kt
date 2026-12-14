package com.shequn.gallery.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import com.google.gson.Gson
import com.shequn.gallery.BuildConfig
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request

data class GalleryVersionInfo(
    val versionCode: Int = 0,
    val versionName: String = "",
    val url: String = "",
    val notes: String = "",
    val md5: String = "",
    val size: Long = 0,
    val force: Boolean = false,
)

object AppUpdater {
    data class UiState(
        val visible: Boolean = false,
        val checking: Boolean = false,
        val downloading: Boolean = false,
        val progress: Float = 0f,
        val versionName: String = "",
        val versionCode: Int = 0,
        val notes: String = "",
        val url: String = "",
        val force: Boolean = false,
        val ready: File? = null,
        val error: String? = null,
        val toast: String? = null,
    )

    private const val APP_PACKAGE = "com.shequn.gallery"
    private const val MIN_APK_BYTES = 1_000_000L

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val gson = Gson()
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    private val downloadClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .build()

    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()
    private var autoChecked = false

    @Volatile
    private var pendingInstall = false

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
                    versionCode = info.versionCode,
                    notes = info.notes,
                    url = info.url,
                    force = info.force,
                )
            } else {
                _state.value = _state.value.copy(
                    checking = false,
                    toast = if (manual) "已是最新版本 ${BuildConfig.VERSION_NAME}" else null,
                )
            }
        }
    }

    private fun versionHosts(): List<String> {
        val hosts = linkedSetOf<String>()
        hosts.add("xhs-down.wo58.cn")
        hosts.add("sqzh.wo58.cn")
        return hosts.toList()
    }

    private fun fetchVersion(): GalleryVersionInfo {
        var lastError: Throwable? = null
        for (host in versionHosts()) {
            try {
                val request = Request.Builder()
                    .url("https://$host/dl/gallery-version.json?t=${System.currentTimeMillis()}")
                    .header("Cache-Control", "no-cache")
                    .build()
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) throw IOException("HTTP ${response.code}")
                    val body = response.body?.string().orEmpty()
                    if (body.isBlank()) throw IOException("empty response")
                    return gson.fromJson(body, GalleryVersionInfo::class.java)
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
        val expectedCode = current.versionCode
        if (expectedCode <= 0) {
            _state.value = current.copy(error = "更新信息异常，请重新检查更新")
            return
        }
        _state.value = current.copy(downloading = true, progress = 0f, error = null)
        val appContext = context.applicationContext
        scope.launch {
            val dir = File(appContext.cacheDir, "update").apply { mkdirs() }
            val name = current.url.substringAfterLast('/')
                .ifBlank { "gallery-${current.versionName}.apk" }
            val target = File(dir, name)
            var lastError: Throwable? = null
            for (host in downloadHosts(current.url)) {
                try {
                    val resolved = rewriteHost(current.url, host)
                    downloadTo(resolved, target)
                    validateApk(appContext, target, expectedCode)
                    if (signatureMismatch(appContext, target)) {
                        runCatching { target.delete() }
                        _state.value = _state.value.copy(
                            downloading = false,
                            progress = 0f,
                            error = "新版本与本机已安装版本签名不一致，系统会拒绝覆盖安装：请先卸载旧版 App，再安装 " + current.versionName,
                        )
                        return@launch
                    }
                    _state.value = _state.value.copy(
                        downloading = false,
                        progress = 1f,
                        ready = target,
                        error = null,
                    )
                    pendingInstall = true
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
        versionHosts().forEach(hosts::add)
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
            var read = 0L
            body.byteStream().use { input ->
                target.outputStream().use { output ->
                    val buffer = ByteArray(64 * 1024)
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
            if (total > 0 && read != total) {
                throw IOException("安装包不完整 ($read/$total)")
            }
            if (total <= 0 && read < MIN_APK_BYTES) {
                throw IOException("安装包过小，疑似下载异常")
            }
        }
    }

    private fun validateApk(context: Context, file: File, expectedCode: Int) {
        if (!file.exists() || file.length() < MIN_APK_BYTES) {
            throw IOException("安装包过小或已丢失")
        }
        val magic = RandomAccessFile(file, "r").use { r ->
            val bytes = ByteArray(4)
            val n = r.read(bytes)
            if (n < 4) throw IOException("安装包损坏")
            bytes.copyOf(n)
        }
        if (magic.size < 2 || magic[0] != 'P'.code.toByte() || magic[1] != 'K'.code.toByte()) {
            throw IOException("不是有效的 APK 文件")
        }
        val archive = context.packageManager.getPackageArchiveInfo(file.absolutePath, 0)
            ?: throw IOException("无法解析安装包")
        if (archive.packageName != APP_PACKAGE) {
            throw IOException("安装包包名不匹配")
        }
        val archiveCode = packageLongCode(archive)
        if (archiveCode != expectedCode.toLong()) {
            throw IOException("安装包版本不符 ($archiveCode，期望 $expectedCode)")
        }
    }

    private fun signingBytes(info: android.content.pm.PackageInfo?): ByteArray? {
        if (info == null) return null
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            info.signingInfo?.apkContentsSigners?.firstOrNull()?.toByteArray()
        } else {
            @Suppress("DEPRECATION")
            info.signatures?.firstOrNull()?.toByteArray()
        }
    }

    /** 旧包与新包证书不同（换签名）时，系统会拒绝安装，提前给出可执行提示。 */
    private fun signatureMismatch(context: Context, file: File): Boolean {
        return try {
            val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES
            } else {
                @Suppress("DEPRECATION")
                android.content.pm.PackageManager.GET_SIGNATURES
            }
            val pm = context.packageManager
            val installed = pm.getPackageInfo(context.packageName, flags)
            val archive = pm.getPackageArchiveInfo(file.absolutePath, flags)
            val current = signingBytes(installed)
            val incoming = signingBytes(archive)
            current != null && incoming != null && !current.contentEquals(incoming)
        } catch (_: Throwable) {
            false
        }
    }

    private fun packageLongCode(info: android.content.pm.PackageInfo): Long {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            info.longVersionCode
        } else {
            @Suppress("DEPRECATION")
            info.versionCode.toLong()
        }
    }

    fun install(context: Context) {
        pendingInstall = true
        openInstaller(context)
    }

    fun resumePendingInstall(context: Context) {
        if (!pendingInstall || _state.value.ready == null) return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            !context.packageManager.canRequestPackageInstalls()
        ) {
            return
        }
        openInstaller(context)
    }

    private fun openInstaller(context: Context) {
        val file = _state.value.ready ?: return
        val expectedCode = _state.value.versionCode
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            !context.packageManager.canRequestPackageInstalls()
        ) {
            runCatching {
                context.startActivity(
                    Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:${context.packageName}"),
                    ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                )
            }
            _state.value = _state.value.copy(
                toast = "请允许安装未知应用，返回后将自动打开安装页",
            )
            return
        }
        runCatching {
            validateApk(context, file, expectedCode)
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
            pendingInstall = false
            if (expectedCode > 0) {
                watchInstallResult(context.applicationContext, expectedCode)
            }
        }.onFailure { error ->
            pendingInstall = false
            _state.value = _state.value.copy(
                toast = "无法安装：${error.message ?: "未知错误"}",
                error = error.message ?: "无法启动安装",
            )
        }
    }

    private fun watchInstallResult(context: Context, expectedCode: Int) {
        scope.launch {
            val pm = context.packageManager
            val before = runCatching {
                packageLongCode(pm.getPackageInfo(context.packageName, 0))
            }.getOrNull() ?: return@launch
            if (before == expectedCode.toLong()) {
                _state.value = _state.value.copy(
                    visible = false,
                    ready = null,
                    toast = "已是最新版本",
                )
                return@launch
            }
            repeat(60) {
                delay(500)
                val now = runCatching {
                    packageLongCode(pm.getPackageInfo(context.packageName, 0))
                }.getOrNull() ?: return@repeat
                if (now == expectedCode.toLong()) {
                    _state.value = _state.value.copy(
                        visible = false,
                        ready = null,
                        error = null,
                        toast = "更新成功",
                    )
                    return@launch
                }
            }
            if (_state.value.ready != null && _state.value.versionCode == expectedCode) {
                _state.value = _state.value.copy(
                    error = "安装未完成或未生效。请重新点安装并在系统页确认；若提示失败，请检查存储空间",
                )
            }
        }
    }

    fun dismiss() {
        val current = _state.value
        if (current.downloading) return
        if (current.force && current.ready == null) return
        pendingInstall = false
        _state.value = current.copy(visible = false, error = null, ready = null)
    }

    fun consumeToast() {
        _state.value = _state.value.copy(toast = null)
    }
}
