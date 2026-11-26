package com.shequn.quicksave.data

import com.shequn.quicksave.BuildConfig
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import okhttp3.Authenticator
import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory

const val API_BASE_URL = "https://xhs-down.wo58.cn/"

/**
 * 国内走 dhso，国际走 wo58；启动时并发探活选最快，运行中请求失败自动切换。
 * 用户可在配置页手动锁定线路，选择结果持久化到 SharedPreferences。
 */
object ApiHost {
    private const val PREFS_NAME = "api_host"
    private const val KEY_ACTIVE = "active"
    private const val KEY_MANUAL = "manual"

    val options = listOf("xhs-down.dhso.top", "xhs-down.wo58.cn")

    @Volatile
    private var active: String = options.first()

    @Volatile
    private var manual: String? = null

    private var prefs: android.content.SharedPreferences? = null

    fun init(context: android.content.Context) {
        val store = context.applicationContext.getSharedPreferences(PREFS_NAME, android.content.Context.MODE_PRIVATE)
        prefs = store
        store.getString(KEY_MANUAL, null)?.takeIf { it in options }?.let { manual = it }
        store.getString(KEY_ACTIVE, null)?.takeIf { it in options }?.let { active = it }
        manual?.let { active = it }
    }

    fun baseUrl(): String = "https://$active/"

    fun activeHost(): String = active

    fun isAuto(): Boolean = manual == null

    fun manualHost(): String? = manual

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
        }, "api-host-probe").apply { isDaemon = true }.start()
    }
}

private fun Request.withHost(host: String): Request =
    newBuilder().url(url.newBuilder().host(host).build()).build()

private class HostFallbackInterceptor : okhttp3.Interceptor {
    override fun intercept(chain: okhttp3.Interceptor.Chain): Response {
        val original = chain.request()
        var lastError: IOException? = null
        val hosts = if (original.method == "GET" || original.method == "HEAD") {
            ApiHost.candidates()
        } else {
            listOf(ApiHost.candidates().first())
        }
        for (host in hosts) {
            try {
                val response = chain.proceed(original.withHost(host))
                ApiHost.select(host)
                return response
            } catch (error: IOException) {
                lastError = error
            }
        }
        if (original.method != "GET" && original.method != "HEAD") {
            ApiHost.candidates().getOrNull(1)?.let(ApiHost::select)
        }
        throw lastError ?: IOException("网络不可用")
    }
}

object ApiFactory {
    // API、鉴权与图片加载共用同一连接池，避免每个模块重复做 TLS 握手
    val connectionPool = ConnectionPool(8, 10, TimeUnit.MINUTES)

    fun hostFallback(): okhttp3.Interceptor = HostFallbackInterceptor()

    private fun baseClient(): OkHttpClient.Builder = OkHttpClient.Builder()
        .connectionPool(connectionPool)
        .pingInterval(60, TimeUnit.SECONDS)
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .addInterceptor(HostFallbackInterceptor())

    fun authApi(): AuthApi {
        val client = baseClient().apply {
            if (BuildConfig.DEBUG) {
                addInterceptor(HttpLoggingInterceptor().setLevel(HttpLoggingInterceptor.Level.BASIC))
            }
        }.build()
        return retrofit(client).create(AuthApi::class.java)
    }

    fun api(session: SessionManager): ApiService {
        val client = baseClient()
            .addInterceptor { chain ->
                val token = session.accessToken()
                val request = if (token.isNullOrBlank()) {
                    chain.request()
                } else {
                    chain.request().newBuilder()
                        .header("Authorization", "Bearer $token")
                        .build()
                }
                chain.proceed(request)
            }
            .authenticator(TokenAuthenticator(session))
            .build()
        return retrofit(client).create(ApiService::class.java)
    }

    private fun retrofit(client: OkHttpClient): Retrofit = Retrofit.Builder()
        .baseUrl(API_BASE_URL)
        .client(client)
        .addConverterFactory(GsonConverterFactory.create())
        .build()
}

private class TokenAuthenticator(
    private val session: SessionManager,
) : Authenticator {
    override fun authenticate(route: Route?, response: Response): Request? {
        if (responseCount(response) >= 2) return null
        val token = runBlocking { session.refreshAccessToken() } ?: return null
        if (response.request.header("Authorization") == "Bearer $token") return null
        return response.request.newBuilder()
            .header("Authorization", "Bearer $token")
            .build()
    }

    private fun responseCount(response: Response): Int {
        var count = 1
        var prior = response.priorResponse
        while (prior != null) {
            count += 1
            prior = prior.priorResponse
        }
        return count
    }
}
