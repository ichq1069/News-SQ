package com.shequn.gallery

import android.app.Application
import com.shequn.gallery.data.SessionStore

class UserApp : Application() {
    lateinit var session: SessionStore
        private set

    override fun onCreate() {
        super.onCreate()
        session = SessionStore(this)
    }
}
