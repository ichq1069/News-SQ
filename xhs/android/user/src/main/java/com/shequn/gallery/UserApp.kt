package com.shequn.gallery

import android.app.Application
import com.shequn.gallery.data.AppAnalytics
import com.shequn.gallery.data.SessionStore

class UserApp : Application() {
    lateinit var session: SessionStore
        private set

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
