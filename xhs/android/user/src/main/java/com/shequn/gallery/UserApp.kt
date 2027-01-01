package com.shequn.gallery

import android.app.Application
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.disk.DiskCache
import coil.memory.MemoryCache
import com.shequn.gallery.data.AppAnalytics
import com.shequn.gallery.data.SessionStore
import java.util.concurrent.TimeUnit
import okhttp3.Dispatcher
import okhttp3.OkHttpClient

class UserApp : Application(), ImageLoaderFactory {
    lateinit var session: SessionStore
        private set

    /** 图片加载与小程序的缩略图策略对齐：磁盘/内存缓存 + 提高同域并发，列表更顺畅。 */
    override fun newImageLoader(): ImageLoader {
        val dispatcher = Dispatcher().apply {
            maxRequests = 64
            maxRequestsPerHost = 12
        }
        val client = OkHttpClient.Builder()
            .dispatcher(dispatcher)
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .build()
        return ImageLoader.Builder(this)
            .okHttpClient { client }
            .memoryCache { MemoryCache.Builder(this).maxSizePercent(0.25).build() }
            .diskCache {
                DiskCache.Builder()
                    .directory(cacheDir.resolve("image_cache"))
                    .maxSizeBytes(256L * 1024 * 1024)
                    .build()
            }
            .build()
    }

    override fun onCreate() {
        super.onCreate()
        com.shequn.gallery.data.GalleryApiHost.init(this)
        session = SessionStore(this)
        val version = runCatching {
            packageManager.getPackageInfo(packageName, 0).versionName ?: "1.0.0"
        }.getOrDefault("1.0.0")
        AppAnalytics.init(this, version) { session.personKey() }
        AppAnalytics.track("app_launch")
        com.shequn.gallery.data.AppUpdater.check(this)
    }
}
