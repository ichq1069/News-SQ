package com.shequn.quicksave.data

import android.content.Context

class TidyPreferences(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun skippedIds(): Set<Long> =
        prefs.getString(KEY_SKIPPED, null)
            .orEmpty()
            .split(',')
            .mapNotNull { it.toLongOrNull() }
            .toSet()

    fun markSkipped(id: Long) {
        if (id <= 0) return
        val current = prefs.getString(KEY_SKIPPED, null)
            .orEmpty()
            .split(',')
            .mapNotNull { it.toLongOrNull() }
            .toMutableList()
        if (id in current) return
        current.add(id)
        val trimmed = if (current.size > MAX_IDS) current.takeLast(MAX_IDS) else current
        prefs.edit().putString(KEY_SKIPPED, trimmed.joinToString(",")).apply()
    }

    fun clearSkipped() {
        prefs.edit().remove(KEY_SKIPPED).apply()
    }

    companion object {
        private const val PREFS = "quick_save_tidy"
        private const val KEY_SKIPPED = "skipped_assets"
        private const val MAX_IDS = 3000
    }
}
