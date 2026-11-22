package com.shequn.quicksave.data

import android.content.Context

/** 本机界面版本偏好：经典旧版 / 方向 A 新版。默认经典。 */
enum class UiVersion {
    CLASSIC,
    NEXT,
    ;

    companion object {
        fun fromRaw(raw: String?): UiVersion =
            when (raw?.trim()?.lowercase()) {
                "next", "new", "a" -> NEXT
                else -> CLASSIC
            }
    }
}

class UiVersionStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun read(): UiVersion = UiVersion.fromRaw(prefs.getString(KEY, null))

    fun write(version: UiVersion) {
        prefs.edit().putString(KEY, version.name.lowercase()).apply()
    }

    companion object {
        private const val PREFS = "ui_version_prefs"
        private const val KEY = "ui_version"
    }
}
