package com.shequn.quicksave.data

import android.content.Context

class StbPreferences(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun defaultAlbum(): StbAlbum? {
        val id = prefs.getString(KEY_ID, "").orEmpty()
        val name = prefs.getString(KEY_NAME, "").orEmpty()
        if (id.isBlank() && name.isBlank()) return null
        return StbAlbum(id = id, name = name)
    }

    fun setDefaultAlbum(album: StbAlbum?) {
        if (album == null || (album.id.isBlank() && album.name.isBlank())) {
            prefs.edit().remove(KEY_ID).remove(KEY_NAME).apply()
            return
        }
        prefs.edit().putString(KEY_ID, album.id).putString(KEY_NAME, album.name).apply()
    }

    companion object {
        private const val PREFS = "quick_save_stb"
        private const val KEY_ID = "default_album_id"
        private const val KEY_NAME = "default_album_name"
    }
}
