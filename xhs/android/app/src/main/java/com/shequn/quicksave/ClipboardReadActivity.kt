package com.shequn.quicksave

import android.app.Activity
import android.content.ClipboardManager
import android.content.Context
import android.os.Bundle

/**
 * Android 10+ 禁止后台 Service 读剪贴板。浮窗单击短暂拉起本透明页获得焦点后读取，随即 finish，
 * 结果交给 FloatingIconService 后台入库，用户无感。
 */
class ClipboardReadActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val clip = readClipboardText()
        FloatingIconService.deliverClipboard(clip)
        finish()
    }

    @Suppress("DEPRECATION")
    private fun readClipboardText(): String {
        val manager = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        return manager.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString()?.trim().orEmpty()
    }
}
