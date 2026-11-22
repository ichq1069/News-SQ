package com.shequn.quicksave

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.shequn.quicksave.data.AppLogService
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import retrofit2.HttpException
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * 浮窗服务：单击 = 后台静默识别剪贴板并入库（不进 Activity）；
 * 长按 = 打开 App；结果用通知 + 球标状态反馈。
 */
class FloatingIconService : Service() {
    private lateinit var windowManager: WindowManager
    private lateinit var params: WindowManager.LayoutParams
    private var iconView: View? = null
    private var badgeView: TextView? = null
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val mainHandler = Handler(Looper.getMainLooper())

    private var startX = 0
    private var startY = 0
    private var downX = 0f
    private var downY = 0f
    private var moved = false
    private var longPressHandled = false
    private var busy = false
    private var badgeResetAt = 0L
    private val badgeResetRunnable = Runnable {
        if (SystemClock.elapsedRealtime() >= badgeResetAt) {
            setBadge("存", "#07111E")
        }
    }

    private val longPressRunnable = Runnable {
        if (!moved && !longPressHandled) {
            longPressHandled = true
            openApp()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        createChannel()
        createResultChannel()
        startForeground(NOTIFICATION_ID, buildNotification())
        if (Settings.canDrawOverlays(this)) {
            addIcon()
        } else {
            stopSelf()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!Settings.canDrawOverlays(this)) {
            // 权限被收回：关掉服务，开关状态仍保留，核实逻辑会在恢复后拉起
            stopSelf()
            return START_NOT_STICKY
        }
        if (iconView == null) {
            addIcon()
        } else if (iconView?.isAttachedToWindow != true) {
            // 权限曾丢失导致窗口被系统摘除，恢复后重建
            runCatching { windowManager.removeView(iconView) }
            iconView = null
            badgeView = null
            addIcon()
        }
        return START_STICKY
    }

    override fun onDestroy() {
        mainHandler.removeCallbacks(longPressRunnable)
        mainHandler.removeCallbacks(badgeResetRunnable)
        serviceScope.cancel()
        iconView?.let { view ->
            runCatching { windowManager.removeView(view) }
        }
        iconView = null
        badgeView = null
        if (instance === this) instance = null
        super.onDestroy()
    }

    private fun addIcon() {
        if (iconView != null) return
        val size = dp(58)
        val container = FrameLayout(this)
        val badge = TextView(this).apply {
            text = BADGE_IDLE
            setTextColor(Color.parseColor(BADGE_IDLE_FG))
            textSize = 20f
            gravity = Gravity.CENTER
            background = GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                intArrayOf(Color.parseColor("#72B6FF"), Color.parseColor("#5FE3C0")),
            ).apply {
                shape = GradientDrawable.OVAL
                setStroke(dp(2), Color.parseColor("#66FFFFFF"))
            }
            elevation = dp(8).toFloat()
        }
        container.addView(badge, FrameLayout.LayoutParams(size, size))
        badgeView = badge

        params = WindowManager.LayoutParams(
            size,
            size,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dp(12)
            y = dp(220)
        }

        val longPressTimeout = ViewConfiguration.getLongPressTimeout().toLong()
        container.setOnTouchListener { view, event ->
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    startX = params.x
                    startY = params.y
                    downX = event.rawX
                    downY = event.rawY
                    moved = false
                    longPressHandled = false
                    mainHandler.removeCallbacks(longPressRunnable)
                    mainHandler.postDelayed(longPressRunnable, longPressTimeout)
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = event.rawX - downX
                    val dy = event.rawY - downY
                    if (abs(dx) > dp(6) || abs(dy) > dp(6)) moved = true
                    if (moved) {
                        mainHandler.removeCallbacks(longPressRunnable)
                        val metrics = resources.displayMetrics
                        params.x = min(max(0, startX + dx.toInt()), metrics.widthPixels - size)
                        params.y = min(max(0, startY + dy.toInt()), metrics.heightPixels - size)
                        runCatching { windowManager.updateViewLayout(container, params) }
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    mainHandler.removeCallbacks(longPressRunnable)
                    view.performClick()
                    if (!longPressHandled && !moved) {
                        submitClipboard()
                    }
                    true
                }
                MotionEvent.ACTION_CANCEL -> {
                    mainHandler.removeCallbacks(longPressRunnable)
                    true
                }
                else -> false
            }
        }
        container.visibility = if (appVisible) View.GONE else View.VISIBLE
        iconView = container
        runCatching { windowManager.addView(container, params) }
    }

    @Suppress("DEPRECATION")
    private fun readClipboard(): String {
        val manager = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        return manager.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString()?.trim().orEmpty()
    }

    /**
     * 单击：Android 10+ 经透明 ClipboardReadActivity 获焦读剪贴板（后台 Service 读不到）；
     * 更低版本直接读。随后 handleClipboard 后台 quick-save，全程不进主界面。
     */
    private fun submitClipboard() {
        if (busy) {
            notifyResult("正在处理上一次速存，请稍候")
            return
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            runCatching {
                startActivity(
                    Intent(this, ClipboardReadActivity::class.java).apply {
                        // 仅 NEW_TASK：CLEAR_TOP 可能搅动当前社交应用的任务栈
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    },
                )
            }.onFailure {
                AppLogService.collectOperation("operation", "浮窗启动 ClipboardReadActivity 失败: $it")
                notifyResult("无法读取剪贴板，请长按浮窗打开应用后重试")
                flashBadge("!", BADGE_WARN_FG)
            }
            return
        }
        handleClipboard(readClipboard())
    }

    private fun handleClipboard(clip: String) {
        if (busy) {
            notifyResult("正在处理上一次速存，请稍候")
            return
        }
        if (clip.isBlank()) {
            notifyResult("剪贴板为空，未执行速存")
            flashBadge("空", BADGE_WARN_FG)
            return
        }
        if (!looksLikeShareContent(clip)) {
            notifyResult("剪贴板没有可识别的链接或分享文本")
            flashBadge("无", BADGE_WARN_FG)
            return
        }
        val app = application as? QuickSaveApplication
        val container = app?.container
        val repository = container?.repository
        if (container == null || repository == null) {
            notifyResult("应用尚未初始化，无法速存")
            flashBadge("!", BADGE_WARN_FG)
            return
        }

        busy = true
        setBadge("…", BADGE_BUSY_FG)
        notifyResult("正在识别剪贴板并入库…", ongoing = true)

        serviceScope.launch {
            try {
                container.session.bootstrapIfNeeded()
                AppLogService.collectOperation("operation", "浮窗速存：${clip.take(20)}")
                val response = repository.quickSave(clip)
                val message = when {
                    response.total == 0 ->
                        response.message.ifBlank { "没有识别到支持平台的链接" }
                    response.failed > 0 && response.saved == 0 && response.skipped == 0 ->
                        "保存失败，请打开应用查看"
                    response.skipped > 0 && response.saved == 0 && response.failed == 0 ->
                        "内容库已有该作品，未重复提交"
                    response.saved > 0 && response.skipped > 0 ->
                        "已保存 ${response.saved} 条，${response.skipped} 条已存在"
                    response.saved > 0 ->
                        "已保存到内容库${if (response.results.any { it.status == "queued" }) "，下载任务已排队" else ""}"
                    else ->
                        response.message.ifBlank { "未识别到可保存的内容" }
                }
                busy = false
                if (response.total == 0) {
                    flashBadge("无", BADGE_WARN_FG)
                } else if (response.saved > 0 || response.skipped > 0) {
                    flashBadge("✓", BADGE_OK_FG)
                } else {
                    flashBadge("!", BADGE_WARN_FG)
                }
                notifyResult(message)
            } catch (error: HttpException) {
                busy = false
                if (error.code() == 401) {
                    flashBadge("!", BADGE_WARN_FG)
                    notifyResult("登录已过期，长按浮窗打开应用后重新登录", openAppOnClick = true)
                } else {
                    val detail = runCatching {
                        error.response()?.errorBody()?.string()?.let { body ->
                            com.google.gson.JsonParser.parseString(body).asJsonObject
                                .get("detail")?.asString
                        }
                    }.getOrNull()
                    flashBadge("!", BADGE_WARN_FG)
                    notifyResult(
                        detail?.takeIf { it.isNotBlank() } ?: "保存失败，请稍后重试",
                    )
                }
            } catch (_: Exception) {
                busy = false
                flashBadge("!", BADGE_WARN_FG)
                notifyResult("网络连接失败，请检查网络后重试")
            }
        }
    }

    /** 整段分享文本可能混有非链接内容；含 http 或常见短链域名即可交给后端清洗。 */
    private fun looksLikeShareContent(text: String): Boolean {
        if (text.contains("http://", ignoreCase = true) ||
            text.contains("https://", ignoreCase = true)
        ) {
            return true
        }
        return SHARE_LIKE_PATTERN.containsMatchIn(text)
    }

    private fun setBadge(text: String, fg: String) {
        mainHandler.post {
            badgeView?.let { badge ->
                badge.text = text
                badge.setTextColor(Color.parseColor(fg))
            }
        }
    }

    private fun flashBadge(text: String, fg: String) {
        setBadge(text, fg)
        badgeResetAt = SystemClock.elapsedRealtime() + 2200L
        mainHandler.removeCallbacks(badgeResetRunnable)
        mainHandler.postDelayed(badgeResetRunnable, 2300L)
    }

    /** 后台任务结果：通知反馈，不拉起 Activity。 */
    private fun notifyResult(message: String, ongoing: Boolean = false, openAppOnClick: Boolean = false) {
        mainHandler.post {
            if (!ongoing) {
                Toast.makeText(this, message, Toast.LENGTH_LONG).show()
            }
            val intent = if (openAppOnClick) {
                Intent(this, MainActivity::class.java).apply {
                    addFlags(
                        Intent.FLAG_ACTIVITY_NEW_TASK or
                            Intent.FLAG_ACTIVITY_CLEAR_TOP or
                            Intent.FLAG_ACTIVITY_SINGLE_TOP,
                    )
                }
            } else {
                null
            }
            val pending = intent?.let {
                val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
                } else {
                    PendingIntent.FLAG_UPDATE_CURRENT
                }
                PendingIntent.getActivity(this, RESULT_REQUEST_CODE, it, flags)
            }
            val builder = NotificationCompat.Builder(this, RESULT_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(if (ongoing) "速存进行中" else "浮窗速存")
                .setContentText(message)
                .setStyle(NotificationCompat.BigTextStyle().bigText(message))
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setAutoCancel(!ongoing)
                .setOngoing(ongoing)
            if (pending != null) builder.setContentIntent(pending)
            val manager = getSystemService(NotificationManager::class.java)
            manager.notify(RESULT_NOTIFICATION_ID, builder.build())
        }
    }

    private fun openApp() {
        val intent = Intent(this, MainActivity::class.java).apply {
            addFlags(
                Intent.FLAG_ACTIVITY_NEW_TASK or
                    Intent.FLAG_ACTIVITY_CLEAR_TOP or
                    Intent.FLAG_ACTIVITY_SINGLE_TOP,
            )
            putExtra(EXTRA_FROM_FLOATING, true)
        }
        startActivity(intent)
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            CHANNEL_ID,
            "浮窗快捷入口",
            NotificationManager.IMPORTANCE_MIN,
        ).apply {
            description = "保持链接速存浮窗图标运行"
            setShowBadge(false)
        }
        manager.createNotificationChannel(channel)
    }

    private fun createResultChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            RESULT_CHANNEL_ID,
            "浮窗速存结果",
            NotificationManager.IMPORTANCE_DEFAULT,
        ).apply {
            description = "浮窗点击后台识别下载的结果反馈"
            setShowBadge(true)
        }
        manager.createNotificationChannel(channel)
    }

    private fun buildNotification() = NotificationCompat.Builder(this, CHANNEL_ID)
        .setSmallIcon(R.drawable.ic_notification)
        .setContentTitle("社群速存浮窗已开启")
        .setContentText("单击速存剪贴板，长按打开应用")
        .setOngoing(true)
        .setPriority(NotificationCompat.PRIORITY_MIN)
        .build()

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    companion object {
        @Volatile
        private var instance: FloatingIconService? = null
        @Volatile
        private var appVisible = false
        const val EXTRA_FROM_FLOATING = "from_floating"
        private const val CHANNEL_ID = "quicksave_floating"
        private const val RESULT_CHANNEL_ID = "quicksave_floating_result"
        private const val NOTIFICATION_ID = 4101
        private const val RESULT_NOTIFICATION_ID = 4102
        private const val RESULT_REQUEST_CODE = 4102
        private const val PREFS = "floating_prefs"
        private const val KEY_ENABLED = "enabled"
        private const val BADGE_IDLE = "存"
        private const val BADGE_IDLE_FG = "#07111E"
        private const val BADGE_BUSY_FG = "#07111E"
        private const val BADGE_OK_FG = "#0B3D2E"
        private const val BADGE_WARN_FG = "#5A1010"

        private val SHARE_LIKE_PATTERN = Regex(
            """(?i)(?:xhslink\.(?:cn|com)|v\.douyin\.com|t\.cn|t\.co|(?:www\.)?(?:xiaohongshu|douyin|weibo)\.com|(?:www\.)?(?:x|twitter|instagram)\.com|mp\.weixin\.qq\.com)/""",
        )

        /** ClipboardReadActivity 读到剪贴板后回调；服务已销毁则忽略。 */
        fun deliverClipboard(clip: String) {
            instance?.handleClipboard(clip)
        }

        /** 透明页始终未获焦（卓易通等）：明确提示失败。 */
        fun deliverClipboardUnavailable() {
            val inst = instance ?: return
            AppLogService.collectOperation("operation", "浮窗剪贴板读取未获焦，放弃")
            inst.flashBadge("!", BADGE_WARN_FG)
            inst.notifyResult("无法读取剪贴板，请长按浮窗打开应用后重试")
        }

        fun isEnabled(context: Context): Boolean =
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, false)

        fun isRunning(): Boolean = instance != null

        fun setEnabled(context: Context, enabled: Boolean) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_ENABLED, enabled)
                .apply()
        }

        fun startIfPermitted(context: Context) {
            if (!Settings.canDrawOverlays(context)) return
            val intent = Intent(context, FloatingIconService::class.java)
            ContextCompat.startForegroundService(context, intent)
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, FloatingIconService::class.java))
        }

        fun setAppVisible(visible: Boolean) {
            appVisible = visible
            instance?.iconView?.visibility = if (visible) View.GONE else View.VISIBLE
        }

        fun overlaySettingsIntent(context: Context): Intent =
            Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:${context.packageName}"),
            )
    }
}
