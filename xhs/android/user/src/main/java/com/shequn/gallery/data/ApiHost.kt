package com.shequn.gallery.data

import android.content.Context
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

/**
 * 国内走 dhso，国际走 wo58；启动时并发探活选最快，运行中请求失败自动切换。
 * 与管理端 ApiHost 同一套规则，用户可暂不暴露手动入口（预留 manual API）。
 */
object GalleryApiHost {
    private const val PREFS_NAME = "gallery_api_host"
    private const val KEY_ACTIVE = "active"
    private const val KEY_MANUAL = "manual"

    val options = listOf("xhs-down.dhso.top", "xhs-down.wo58.cn")

    @Volatile
    private var active: String = options.first()

    @Volatile
    private var manual: String? = null

    private var prefs: android.content.SharedPreferences? = null

    fun init(context: Context) {
        val store = context.applicationContext.getSharedPreferences(PREFS_NAME, android.content.Context.MODE_PRIVATE)
        prefs = store
        store.getString(KEY_MANUAL, null)?.takeIf { it in options }?.let { manual = it }
        store.getString(KEY_ACTIVE, null)?.takeIf { it in options }?.let { active = it }
        manual?.let { active = it }
    }

    fun baseUrl(): String = "https://$active/"

    fun activeHost(): String = active

    fun isAuto(): Boolean = manual == null

    fun candidates(): List<String> {
        manual?.let { return listOf(it) }
        return listOf(active) + options.filter { it != active }
    }

    fun select(host: String) {
        if (host !in options) return
        active = host
        prefs?.edit()?.putString(KEY_ACTIVE, host)?.apply()
    }

    fun setManual(host: String) {
        if (host !in options) return
        manual = host
        active = host
        prefs?.edit()?.putString(KEY_MANUAL, host)?.putString(KEY_ACTIVE, host)?.apply()
    }

    fun setAuto() {
        manual = null
        prefs?.edit()?.remove(KEY_MANUAL)?.apply()
        probeAsync()
    }

    fun probeBlocking(): String? {
        val client = OkHttpClient.Builder()
            .connectTimeout(2, TimeUnit.SECONDS)
            .readTimeout(3, TimeUnit.SECONDS)
            .build()
        val scored = options.mapNotNull { host ->
            runCatching {
                val started = System.nanoTime()
                client.newCall(
                    Request.Builder().url("https://$host/api/health").build(),
                ).execute().use { response ->
                    if (response.isSuccessful) host to (System.nanoTime() - started) else null
                }
            }.getOrNull()
        }
        val best = scored.minByOrNull { it.second }?.first
        if (best != null && manual == null) select(best)
        return best
    }

    fun probeAsync(onSelected: (String?) -> Unit = {}) {
        if (manual != null) {
            onSelected(active)
            return
        }
        Thread({
            val best = runCatching { probeBlocking() }.getOrNull()
            onSelected(best)
        }, "gallery-host-probe").apply { isDaemon = true }.start()
    }
}

private fun Request.withHost(host: String): Request =
    newBuilder().url(url.newBuilder().host(host).build()).build()

/** GET/HEAD 失败自动换下一候选线路；写操作只走当前线路，防重复提交。 */
internal class GalleryHostFallbackInterceptor : okhttp3.Interceptor {
    override fun intercept(chain: okhttp3.Interceptor.Chain): Response {
        val original = chain.request()
        var lastError: IOException? = null
        val hosts = if (original.method == "GET" || original.method == "HEAD") {
            GalleryApiHost.candidates()
        } else {
            listOf(GalleryApiHost.candidates().first())
        }
        for (host in hosts) {
            try {
                val response = chain.proceed(original.withHost(host))
                GalleryApiHost.select(host)
                return response
            } catch (error: IOException) {
                lastError = error
            }
        }
        if (original.method != "GET" && original.method != "HEAD") {
            // 连接都没建立的写失败，切到备线但本次仍报错，避免重复提交
            GalleryApiHost.candidates().getOrNull(1)?.let(GalleryApiHost::select)
        }
        throw lastError ?: IOException("网络不可用")
    }
}
