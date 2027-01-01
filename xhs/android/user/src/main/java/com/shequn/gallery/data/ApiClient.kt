package com.shequn.gallery.data

import android.content.Context
import com.shequn.gallery.UserApp
import com.google.gson.Gson
import com.google.gson.JsonObject
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.HttpException
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory

object ApiClient {
    /** 兼容旧引用；运行时以 GalleryApiHost.baseUrl() 为准。 */
    const val BASE_URL = "https://xhs-down.dhso.top/"

    fun baseUrl(): String = GalleryApiHost.baseUrl()

    private val hostFallback = GalleryHostFallbackInterceptor()

    private val gson = Gson()
    private var tokenProvider: suspend () -> String? = { null }
    private var refreshTokenProvider: suspend () -> String? = { null }
    private var onAccessRefreshed: suspend (String) -> Unit = {}
    private var onAuthExpired: suspend () -> Unit = {}

    private val refreshLock = Any()

    fun bindToken(provider: suspend () -> String?) {
        tokenProvider = provider
    }

    fun bindAuth(
        token: suspend () -> String?,
        refreshToken: suspend () -> String?,
        onAccess: suspend (String) -> Unit,
        onExpired: suspend () -> Unit,
    ) {
        tokenProvider = token
        refreshTokenProvider = refreshToken
        onAccessRefreshed = onAccess
        onAuthExpired = onExpired
    }

    private val plainClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .build()
    }

    // 弱网 / 跨境线路偶发断流：GET 与登录类 POST 自动重试一次，避免直接抛 timeout。
    private val retryInterceptor = Interceptor { chain: Interceptor.Chain ->
        val request = chain.request()
        try {
            chain.proceed(request)
        } catch (e: IOException) {
            val path = request.url.encodedPath
            val retryable = request.method == "GET" || path.contains("/api/app/login/")
            if (!retryable) throw e
            chain.proceed(request)
        }
    }

    private val authInterceptor = Interceptor { chain: Interceptor.Chain ->
        var request = chain.request()
        if (request.url.encodedPath.endsWith("/api/app/login") ||
            request.url.encodedPath.endsWith("/api/app/refresh") ||
            request.url.encodedPath.contains("/api/app/login/")
        ) {
            return@Interceptor chain.proceed(request)
        }
        val token = runBlocking { tokenProvider() }
        if (!token.isNullOrBlank()) {
            request = request.newBuilder()
                .header("Authorization", "Bearer $token")
                .build()
        }
        var response = chain.proceed(request)
        if (response.code == 401 && !token.isNullOrBlank()) {
            response.close()
            val newToken = runBlocking { tryRefreshAccessToken(previousAccess = token) }
            if (!newToken.isNullOrBlank()) {
                request = request.newBuilder()
                    .header("Authorization", "Bearer $newToken")
                    .build()
                response = chain.proceed(request)
            } else {
                runBlocking { onAuthExpired() }
                response = chain.proceed(request)
            }
        }
        response
    }

    private fun tryRefreshAccessToken(previousAccess: String?): String? {
        synchronized(refreshLock) {
            val current = runBlocking { tokenProvider() }
            if (!current.isNullOrBlank() && current != previousAccess) {
                return current
            }
            val refresh = runBlocking { refreshTokenProvider() }
            if (refresh.isNullOrBlank()) return null
            val body = gson.toJson(mapOf("refresh_token" to refresh))
            val req = Request.Builder()
                .url(baseUrl() + "api/app/refresh")
                .post(body.toRequestBody("application/json".toMediaType()))
                .build()
            try {
                plainClient.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) return null
                    val raw = resp.body?.string().orEmpty()
                    if (raw.isBlank()) return null
                    val obj = gson.fromJson(raw, JsonObject::class.java) ?: return null
                    val access = obj.get("access_token")?.asString?.takeIf { it.isNotBlank() } ?: return null
                    runBlocking { onAccessRefreshed(access) }
                    return access
                }
            } catch (_: IOException) {
                return null
            } catch (_: Exception) {
                return null
            }
        }
    }

    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .addInterceptor(retryInterceptor)
        .addInterceptor(hostFallback)
        .addInterceptor(authInterceptor)
        .build()

    private val retrofit: Retrofit = Retrofit.Builder()
        .baseUrl(BASE_URL)
        .client(client)
        .addConverterFactory(GsonConverterFactory.create())
        .build()

    val api: GalleryApi = retrofit.create(GalleryApi::class.java)
    val analyticsApi: AnalyticsApi = retrofit.create(AnalyticsApi::class.java)

    fun bindSession(context: Context) {
        val session = (context.applicationContext as UserApp).session
        bindAuth(
            token = { session.token.first() },
            refreshToken = { session.refreshToken.first() },
            onAccess = { access -> session.updateAccess(access) },
            onExpired = { session.clear() },
        )
    }

    fun httpMessage(e: Throwable): String {
        if (e is HttpException) {
            val raw = runCatching { e.response()?.errorBody()?.string() }.getOrNull()
            if (!raw.isNullOrBlank()) {
                val parsed = runCatching {
                    val obj = gson.fromJson(raw, JsonObject::class.java) ?: return@runCatching null
                    val detail = obj.get("detail")
                    when {
                        detail == null || detail.isJsonNull -> null
                        detail.isJsonObject -> {
                            detail.asJsonObject.get("message")?.asString?.takeIf { it.isNotBlank() }
                                ?: detail.asJsonObject.get("detail")?.asString?.takeIf { it.isNotBlank() }
                        }
                        else -> detail.asString?.takeIf { it.isNotBlank() }
                    }
                }.getOrNull()
                if (!parsed.isNullOrBlank()) return parsed
            }
            return e.message() ?: "请求失败"
        }
        if (e is java.net.SocketTimeoutException) return "网络超时，请检查网络后重试"
        if (e is IOException) return "网络连接失败，请检查网络后重试"
        return e.message ?: "请求失败"
    }

    fun isAuthExpired(e: Throwable): Boolean = e is HttpException && e.code() == 401
}
