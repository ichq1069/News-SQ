package com.shequn.quicksave

import android.app.Application
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.disk.DiskCache
import coil.memory.MemoryCache
import com.shequn.quicksave.data.AccountPreferences
import com.shequn.quicksave.data.AdminAppAnalytics
import com.shequn.quicksave.data.AppLogService
import com.shequn.quicksave.data.ApiFactory
import com.shequn.quicksave.data.ApiHost
import com.shequn.quicksave.data.ApiService
import com.shequn.quicksave.data.QuickSaveRepository
import com.shequn.quicksave.data.SessionManager
import com.shequn.quicksave.data.SessionState
import com.shequn.quicksave.data.StbPreferences
import com.shequn.quicksave.data.TidyPreferences
import com.shequn.quicksave.data.ThumbSettings
import com.shequn.quicksave.data.UiVersionStore
import java.util.concurrent.TimeUnit
import okhttp3.Dispatcher
import okhttp3.OkHttpClient

class AppContainer(application: Application) {
    init {
        ApiHost.init(application)
        ApiHost.probeAsync()
    }

    private val authApi = ApiFactory.authApi()
    val session = SessionManager(application, authApi)
    val api: ApiService = ApiFactory.api(session)
    val repository = QuickSaveRepository(api)
    val accountPreferences = AccountPreferences(application)
    val stbPreferences = StbPreferences(application)
    val tidyPreferences = TidyPreferences(application)
    val uiVersionStore = UiVersionStore(application)

    init {
        AppLogService.init(application, session)
        val version = runCatching {
            application.packageManager.getPackageInfo(application.packageName, 0).versionName ?: "1.0.0"
        }.getOrDefault("1.0.0")
        AdminAppAnalytics.init(application, version) {
            val user = (session.state.value as? SessionState.LoggedIn)?.user
            if (user != null) "admin:${user.id}" else ""
        }
        AdminAppAnalytics.track("app_launch")
    }

    suspend fun loadThumbSettings() {
        runCatching { api.thumbSettings() }
            .onSuccess(ThumbSettings::update)
    }
}

class QuickSaveApplication : Application(), ImageLoaderFactory {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        val defaultHandler = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
            AppLogService.captureCrash(throwable)
            defaultHandler?.uncaughtException(thread, throwable)
        }
    }

    override fun newImageLoader(): ImageLoader {
        // 图片全部走同一域名：提高每主机并发（默认 5 会把 60 张首屏缩略图排成长队）
        val dispatcher = Dispatcher().apply {
            maxRequests = 64
            maxRequestsPerHost = 16
        }
        val client = OkHttpClient.Builder()
            .dispatcher(dispatcher)
            .connectionPool(ApiFactory.connectionPool)
            .pingInterval(60, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
            .connectTimeout(6, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(20, TimeUnit.SECONDS)
            .addInterceptor(ApiFactory.hostFallback())
            .addInterceptor { chain ->
                var response = chain.proceed(chain.request())
                var attempt = 0
                while (attempt < 1 && (response.code == 429 || response.code >= 500)) {
                    response.close()
                    Thread.sleep(120L)
                    attempt += 1
                    response = chain.proceed(chain.request())
                }
                response
            }
            .addInterceptor { chain ->
                val request = chain.request()
                val host = request.url.host.lowercase()
                val referer = when {
                    host.endsWith("sinaimg.cn") || host.endsWith("weibo.cn") || host.endsWith("weibo.com") ->
                        "https://weibo.com/"
                    host.contains("douyin") -> "https://www.douyin.com/"
                    host.contains("xhscdn") || host.contains("xiaohongshu") -> "https://www.xiaohongshu.com/"
                    host.endsWith("twimg.com") || host == "x.com" -> "https://x.com/"
                    host.contains("cdninstagram") || host.contains("instagram") -> "https://www.instagram.com/"
                    host.endsWith("qpic.cn") || host.endsWith("wx.qq.com") || host.contains("weixin") ->
                        "https://mp.weixin.qq.com/"
                    else -> null
                }
                val builder = request.newBuilder()
                    .header(
                        "User-Agent",
                        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
                    )
                    .header("Accept", "image/avif,image/webp,image/apng,image/*,*/*;q=0.8")
                if (referer != null) {
                    builder.header("Referer", referer)
                }
                chain.proceed(builder.build())
            }
            .build()
        return ImageLoader.Builder(this)
            .okHttpClient(client)
            .crossfade(0)
            .respectCacheHeaders(false)
            .memoryCache {
                MemoryCache.Builder(this)
                    .maxSizePercent(0.5)
                    .build()
            }
            .diskCache {
                DiskCache.Builder()
                    .directory(cacheDir.resolve("image_cache"))
                    .maxSizeBytes(1024L * 1024 * 1024)
                    .build()
            }
            .build()
    }
}
