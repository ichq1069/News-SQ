package com.shequn.quicksave

import android.app.Activity
import android.content.ClipboardManager
import android.content.Context
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import com.shequn.quicksave.data.AppLogService

/**
 * Android 10+ 禁止后台 Service 读剪贴板。浮窗单击短暂拉起本透明页获焦后读取，随即 finish，
 * 结果交给 FloatingIconService 后台入库，用户无感。
 *
 * 必须等 onWindowFocusChanged 再读：onCreate 阶段通常尚无输入焦点，剪贴板会读成空
 * （卓易通 / 部分 OEM 上尤其明显）。
 */
class ClipboardReadActivity : Activity() {
    private val handler = Handler(Looper.getMainLooper())
    private var delivered = false
    private var readAttempts = 0

    private val retryRunnable = Runnable { tryDeliver(from = "retry") }
    private val giveUpRunnable = Runnable { giveUp() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 焦点到达前先试一次；随后靠 focus + 定时重试兜底
        handler.post { tryDeliver(from = "create") }
        handler.postDelayed(retryRunnable, 120)
        handler.postDelayed(retryRunnable, 360)
        handler.postDelayed(giveUpRunnable, GIVE_UP_MS)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && !delivered) {
            handler.post { tryDeliver(from = "focus") }
            handler.postDelayed({ tryDeliver(from = "focus+80") }, 80)
        }
    }

    override fun onResume() {
        super.onResume()
        if (!delivered) {
            handler.post { tryDeliver(from = "resume") }
        }
    }

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    private fun tryDeliver(from: String) {
        if (delivered || isFinishing) return
        readAttempts += 1
        val clip = readClipboardText()
        AppLogService.collectOperation(
            "operation",
            "ClipboardRead#$readAttempts from=$from focus=${hasWindowFocus()} len=${clip.length}",
        )
        if (clip.isNotEmpty()) {
            delivered = true
            FloatingIconService.deliverClipboard(clip)
            finish()
        }
    }

    private fun giveUp() {
        if (delivered) return
        delivered = true
        AppLogService.collectOperation(
            "operation",
            "ClipboardRead give up attempts=$readAttempts focus=${hasWindowFocus()}",
        )
        if (!hasWindowFocus()) {
            // 卓易通等环境可能始终不给透明页焦点：明确失败，避免误报「剪贴板为空」
            FloatingIconService.deliverClipboardUnavailable()
        } else {
            FloatingIconService.deliverClipboard("")
        }
        finish()
    }

    @Suppress("DEPRECATION")
    private fun readClipboardText(): String {
        return try {
            val manager = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            manager.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString()?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }
    }

    companion object {
        private const val GIVE_UP_MS = 900L
    }
}
