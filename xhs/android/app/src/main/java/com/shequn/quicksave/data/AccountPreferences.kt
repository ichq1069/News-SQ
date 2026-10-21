package com.shequn.quicksave.data

import android.content.Context

class AccountPreferences(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun selected(): Map<String, Long> {
        val result = mutableMapOf<String, Long>()
        for (platform in PLATFORMS) {
            val id = prefs.getLong(platform, 0L)
            if (id > 0) result[platform] = id
        }
        return result
    }

    fun set(platform: String, accountId: Long) {
        prefs.edit().putLong(platform, accountId).apply()
    }

    fun clear(platform: String) {
        prefs.edit().remove(platform).apply()
    }

    companion object {
        private const val PREFS = "quick_save_accounts"
        val PLATFORMS = listOf("xhs", "douyin", "weibo", "x", "ins")
    }
}
