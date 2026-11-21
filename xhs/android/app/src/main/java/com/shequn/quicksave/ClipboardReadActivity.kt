package com.shequn.quicksave

import android.app.Activity
import android.content.ClipboardManager
import android.content.Context
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import com.shequn.quicksave.data.AppLogService

/**
 * Android 10+ 禁止后台 Service 读剪贴板。浮窗单击短暂拉起本透明页获焦后读取，
 * 结果交给 FloatingIconService 后台入库，随后把本任务退到后台，回到刚才的社交应用。
 *
 * 必须等 onWindowFocusChanged 再读：onCreate 阶段通常尚无输入焦点，剪贴板会读成空
 * （卓易通 / 部分 OEM 上尤其明显）。
 *
 * 读完禁止直接 finish()：本页常在独立任务（taskAffinity 为空）里，finish 后任务被拆掉，
 * 系统会落到桌面而不是返回微博/抖音。用 moveTaskToBack 保住栈。
 */
class ClipboardReadActivity : Activity() {
    private val handler = Handler(Looper.getMainLooper())
    private var delivered = false
    private var left = false
    private var readAttempts = 0

    private val retryRunnable = Runnable { tryDeliver(from = "retry") }
    private val giveUpRunnable = Runnable { giveUp() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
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
            leaveToPreviousApp()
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
            FloatingIconService.deliverClipboardUnavailable()
        } else {
            FloatingIconService.deliverClipboard("")
        }
        leaveToPreviousApp()
    }

    /** 退回打开浮窗前的应用（微博/抖音等），避免落到桌面。 */
    private fun leaveToPreviousApp() {
        if (left) return
        left = true
        runCatching {
            overridePendingTransition(0, 0)
            val moved = moveTaskToBack(true)
            AppLogService.collectOperation("operation", "ClipboardRead moveTaskToBack=$moved")
            if (!moved) {
                finish()
                return
            }
            // 已在后台；稍后销毁本页，避免残留
            handler.postDelayed({ runCatching { finish() } }, 80)
        }.onFailure {
            AppLogService.collectOperation("operation", "ClipboardRead leave failed: $it")
            runCatching { finish() }
        }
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
